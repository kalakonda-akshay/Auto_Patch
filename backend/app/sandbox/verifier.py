import secrets

from app.schemas import (
    CanaryBundle,
    ExploitPlan,
    Outcome,
    SandboxExecResult,
    VerificationResult,
    VulnerabilityType,
)


def create_canary_bundle(run_id: str | None = None) -> CanaryBundle:
    rid = run_id or secrets.token_hex(6)
    return CanaryBundle(
        run_id=rid,
        sqli_canary=f"sqli-{secrets.token_hex(8)}",
        cmd_nonce=f"cmd-{secrets.token_hex(8)}",
        cmd_marker_path=f"/tmp/autopatch_marker_{rid}.txt",
        path_canary=f"path-{secrets.token_hex(8)}",
        ssrf_nonce=f"ssrf-{secrets.token_hex(8)}",
        auth_canary=f"auth-{secrets.token_hex(8)}",
        admin_token=f"tok-{secrets.token_hex(12)}",
    )


class ExploitVerifier:
    """Evaluates independent canary evidence without trusting exploit script claims."""

    def verify_exploit(
        self,
        canaries: CanaryBundle,
        exploit: ExploitPlan,
        exec_result: SandboxExecResult,
    ) -> VerificationResult:
        if exec_result.error or exec_result.timed_out or exec_result.exit_code != 0:
            reason = exec_result.error or (
                "Exploit execution timed out" if exec_result.timed_out else f"Exploit exited with code {exec_result.exit_code}"
            )
            return VerificationResult(
                run_id=canaries.run_id,
                vulnerability_type=exploit.vulnerability_type,
                confirmed=False,
                outcome=Outcome.ERROR,
                evidence=reason,
                exec_result=exec_result,
            )

        vtype = exploit.vulnerability_type
        if vtype == VulnerabilityType.SQL_INJECTION:
            confirmed = canaries.sqli_canary in exec_result.stdout
            evidence = (
                "SQLi canary observed in HTTP response."
                if confirmed
                else "SQLi canary not observed in response."
            )
        elif vtype == VulnerabilityType.COMMAND_INJECTION:
            confirmed = (
                exec_result.target_marker_exists
                and canaries.cmd_nonce in exec_result.target_marker_content
            )
            evidence = (
                "Command injection marker file with run nonce verified on target."
                if confirmed
                else "Target marker file with run nonce not found."
            )
        elif vtype == VulnerabilityType.PATH_TRAVERSAL:
            confirmed = canaries.path_canary in exec_result.stdout
            evidence = (
                "Path traversal canary observed in response."
                if confirmed
                else "Path traversal canary not observed."
            )
        elif vtype == VulnerabilityType.SSRF:
            confirmed = any(canaries.ssrf_nonce in hit for hit in exec_result.ssrf_hits)
            evidence = (
                "Mock internal service recorded SSRF hit with run nonce."
                if confirmed
                else "No SSRF hit with run nonce recorded by internal service."
            )
        elif vtype == VulnerabilityType.AUTH_BYPASS:
            confirmed = canaries.auth_canary in exec_result.stdout
            evidence = (
                "Protected auth canary returned without valid credentials."
                if confirmed
                else "Protected auth canary not returned."
            )
        else:
            confirmed = False
            evidence = f"Unsupported vulnerability type: {vtype}"

        return VerificationResult(
            run_id=canaries.run_id,
            vulnerability_type=vtype,
            confirmed=confirmed,
            outcome=Outcome.AWAITING_REVIEW if confirmed else Outcome.UNCONFIRMED,
            evidence=evidence,
            exec_result=exec_result,
        )

    def verify_post_patch(
        self,
        canaries: CanaryBundle,
        exploit: ExploitPlan,
        exec_result: SandboxExecResult,
        normal_request_ok: bool,
        unit_tests_ok: bool,
    ) -> VerificationResult:
        if exec_result.error or exec_result.timed_out:
            return VerificationResult(
                run_id=canaries.run_id,
                vulnerability_type=exploit.vulnerability_type,
                confirmed=False,
                outcome=Outcome.ERROR,
                evidence=exec_result.error or "Post-patch sandbox execution timed out.",
                exec_result=exec_result,
            )

        re_exploit = self.verify_exploit(canaries, exploit, exec_result)
        if re_exploit.confirmed:
            return VerificationResult(
                run_id=canaries.run_id,
                vulnerability_type=exploit.vulnerability_type,
                confirmed=True,
                outcome=Outcome.PATCH_FAILED,
                evidence=f"Exploit still succeeded after patch: {re_exploit.evidence}",
                exec_result=exec_result,
            )

        if not normal_request_ok or not unit_tests_ok:
            return VerificationResult(
                run_id=canaries.run_id,
                vulnerability_type=exploit.vulnerability_type,
                confirmed=False,
                outcome=Outcome.PATCH_FAILED,
                evidence="Regression check failed: normal request or unit tests failed after patch.",
                exec_result=exec_result,
            )

        return VerificationResult(
            run_id=canaries.run_id,
            vulnerability_type=exploit.vulnerability_type,
            confirmed=False,
            outcome=Outcome.PATCH_VERIFIED,
            evidence="Exploit blocked after patch; normal request and unit tests passed.",
            exec_result=exec_result,
        )
