from types import SimpleNamespace
from unittest.mock import MagicMock

from app.sandbox.runner import SandboxRunner
from app.sandbox.verifier import ExploitVerifier, create_canary_bundle
from app.schemas import ExploitPlan, Outcome, SandboxExecResult, VulnerabilityType


def _make_mock_docker_client(
    stdout: bytes = b"",
    stderr: bytes = b"",
    exit_code: int = 0,
    marker_content: bytes | None = None,
    ssrf_hits: bytes | None = None,
    wait_raises: Exception | None = None,
):
    client = MagicMock()
    network = MagicMock()
    network.name = "autopatch-net-test"
    client.networks.create.return_value = network

    target_container = MagicMock()
    attacker_container = MagicMock()
    internal_container = MagicMock()

    def target_exec_run(cmd):
        if cmd[:2] == ["python3", "-c"]:
            return SimpleNamespace(exit_code=0, output=b"")
        if cmd[0] == "cat" and marker_content is not None:
            return SimpleNamespace(exit_code=0, output=marker_content)
        return SimpleNamespace(exit_code=1, output=b"")

    target_container.exec_run.side_effect = target_exec_run

    def internal_exec_run(cmd):
        if cmd == ["cat", "/tmp/ssrf_hits.log"] and ssrf_hits is not None:
            return SimpleNamespace(exit_code=0, output=ssrf_hits)
        return SimpleNamespace(exit_code=1, output=b"")

    internal_container.exec_run.side_effect = internal_exec_run

    if wait_raises is not None:
        attacker_container.wait.side_effect = wait_raises
    else:
        attacker_container.wait.return_value = {"StatusCode": exit_code}

    def logs_side_effect(stdout: bool = True, stderr: bool = False):
        if stdout and not stderr:
            return b"" if not _stdout else _stdout
        return b"" if not _stderr else _stderr

    _stdout = stdout
    _stderr = stderr
    attacker_container.logs.side_effect = logs_side_effect

    def run_side_effect(image, **kwargs):
        role = kwargs.get("labels", {}).get("autopatch.role")
        if role == "target":
            return target_container
        if role == "internal":
            return internal_container
        return attacker_container

    client.containers.run.side_effect = run_side_effect
    return client, network, [target_container, internal_container, attacker_container]


def test_verifier_confirms_all_five_types_and_blocks_after_patch():
    verifier = ExploitVerifier()
    canaries = create_canary_bundle("run01")

    cases = [
        (
            VulnerabilityType.SQL_INJECTION,
            SandboxExecResult(exit_code=0, stdout=f"leak: {canaries.sqli_canary}", stderr=""),
            SandboxExecResult(exit_code=0, stdout="[]", stderr=""),
        ),
        (
            VulnerabilityType.COMMAND_INJECTION,
            SandboxExecResult(
                exit_code=0,
                stdout="ok",
                stderr="",
                target_marker_exists=True,
                target_marker_content=canaries.cmd_nonce,
            ),
            SandboxExecResult(exit_code=0, stdout="400", stderr="", target_marker_exists=False),
        ),
        (
            VulnerabilityType.PATH_TRAVERSAL,
            SandboxExecResult(exit_code=0, stdout=canaries.path_canary, stderr=""),
            SandboxExecResult(exit_code=0, stdout="403 Forbidden", stderr=""),
        ),
        (
            VulnerabilityType.SSRF,
            SandboxExecResult(
                exit_code=0,
                stdout="ok",
                stderr="",
                ssrf_hits=[f"/hit/{canaries.ssrf_nonce}"],
            ),
            SandboxExecResult(exit_code=0, stdout="400", stderr="", ssrf_hits=[]),
        ),
        (
            VulnerabilityType.AUTH_BYPASS,
            SandboxExecResult(exit_code=0, stdout=canaries.auth_canary, stderr=""),
            SandboxExecResult(exit_code=0, stdout="401 Unauthorized", stderr=""),
        ),
    ]

    for vtype, pre_res, post_res in cases:
        exploit = ExploitPlan(
            vulnerability_type=vtype,
            target_endpoint_or_function="/api/v1/test",
            exploit_script="print('exploit')",
        )
        pre_ver = verifier.verify_exploit(canaries, exploit, pre_res)
        assert pre_ver.confirmed is True
        assert pre_ver.outcome == Outcome.AWAITING_REVIEW

        post_ver = verifier.verify_post_patch(
            canaries, exploit, post_res, normal_request_ok=True, unit_tests_ok=True
        )
        assert post_ver.confirmed is False
        assert post_ver.outcome == Outcome.PATCH_VERIFIED


def test_fake_success_print_is_unconfirmed():
    verifier = ExploitVerifier()
    canaries = create_canary_bundle("run02")
    exploit = ExploitPlan(
        vulnerability_type=VulnerabilityType.SQL_INJECTION,
        target_endpoint_or_function="/api/v1/catalog/products",
        exploit_script="print('SUCCESS')",
    )
    res = SandboxExecResult(exit_code=0, stdout="SUCCESS\n[]", stderr="")
    ver = verifier.verify_exploit(canaries, exploit, res)
    assert ver.confirmed is False
    assert ver.outcome == Outcome.UNCONFIRMED


def test_broken_script_and_timeout_give_error():
    verifier = ExploitVerifier()
    canaries = create_canary_bundle("run03")
    exploit = ExploitPlan(
        vulnerability_type=VulnerabilityType.PATH_TRAVERSAL,
        target_endpoint_or_function="/api/v1/documents/view",
        exploit_script="raise RuntimeError('broken')",
    )

    err_res = SandboxExecResult(exit_code=1, stdout="", stderr="Traceback...")
    assert verifier.verify_exploit(canaries, exploit, err_res).outcome == Outcome.ERROR

    timeout_res = SandboxExecResult(exit_code=124, stdout="", stderr="timeout", timed_out=True)
    assert verifier.verify_exploit(canaries, exploit, timeout_res).outcome == Outcome.ERROR


def test_post_patch_regression_failure_gives_patch_failed():
    verifier = ExploitVerifier()
    canaries = create_canary_bundle("run04")
    exploit = ExploitPlan(
        vulnerability_type=VulnerabilityType.AUTH_BYPASS,
        target_endpoint_or_function="/api/v1/workspace/settings",
        exploit_script="print('x')",
    )
    blocked = SandboxExecResult(exit_code=0, stdout="401", stderr="")
    ver = verifier.verify_post_patch(
        canaries, exploit, blocked, normal_request_ok=False, unit_tests_ok=True
    )
    assert ver.outcome == Outcome.PATCH_FAILED


def test_runner_hardening_and_cleanup_on_timeout():
    client, network, containers = _make_mock_docker_client(
        wait_raises=TimeoutError("container timed out")
    )
    runner = SandboxRunner(client=client, timeout_seconds=1)
    canaries = create_canary_bundle("run05")
    exploit = ExploitPlan(
        vulnerability_type=VulnerabilityType.SSRF,
        target_endpoint_or_function="/api/v1/integrations/preview",
        exploit_script="print('hi')",
    )

    res = runner.run_exploit(canaries, exploit, include_mock_internal=True)
    assert res.timed_out is True
    assert res.exit_code == 124

    client.networks.create.assert_called_once()
    net_kwargs = client.networks.create.call_args.kwargs
    assert net_kwargs["internal"] is True

    for call in client.containers.run.call_args_list:
        kw = call.kwargs
        assert kw["user"] == "65532:65532"
        assert kw["cap_drop"] == ["ALL"]
        assert kw["security_opt"] == ["no-new-privileges:true"]
        assert kw["mem_limit"] == "256m"
        assert kw["read_only"] is True
        assert kw["privileged"] is False

    for c in containers:
        c.remove.assert_called_once_with(force=True)
    network.remove.assert_called_once()
