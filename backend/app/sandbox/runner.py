import base64
import shlex
import time
from typing import Any

import docker
from docker.errors import DockerException

from app.schemas import CanaryBundle, ExploitPlan, SandboxExecResult

HARDENED_CONTAINER_KWARGS: dict[str, Any] = {
    "user": "65532:65532",
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges:true"],
    "mem_limit": "256m",
    "nano_cpus": 500_000_000,
    "pids_limit": 64,
    "read_only": True,
    "tmpfs": {"/tmp": "rw,noexec,nosuid,size=32m"},
    "privileged": False,
    "detach": True,
}


class SandboxRunner:
    """Manages isolated per-run Docker networks and hardened containers."""

    def __init__(
        self,
        client: docker.DockerClient | None = None,
        target_image: str = "autopatch-target:latest",
        attacker_image: str = "autopatch-attacker:latest",
        mock_internal_image: str = "autopatch-mock-internal:latest",
        timeout_seconds: int = 15,
    ) -> None:
        self.client = client
        self.target_image = target_image
        self.attacker_image = attacker_image
        self.mock_internal_image = mock_internal_image
        self.timeout_seconds = timeout_seconds

    def _get_client(self) -> docker.DockerClient:
        if self.client is None:
            self.client = docker.from_env()
        return self.client

    def run_exploit(
        self,
        canaries: CanaryBundle,
        exploit: ExploitPlan,
        include_mock_internal: bool = False,
        target_port: int = 8000,
    ) -> SandboxExecResult:
        client = self._get_client()
        network = None
        containers: list[Any] = []
        run_id = canaries.run_id
        network_name = f"autopatch-net-{run_id}"

        try:
            network = client.networks.create(
                name=network_name,
                driver="bridge",
                internal=True,
                labels={"autopatch.run_id": run_id},
            )

            target_env = {
                "AUTOPATCH_DATA_DIR": "/tmp/data",
                "AUTOPATCH_DOCS_DIR": "/tmp/data/docs",
                "AUTOPATCH_PRIVATE_DIR": "/tmp/data/private",
                "AUTOPATCH_DB_PATH": "/tmp/data/app.db",
                "AUTOPATCH_SQLI_CANARY": canaries.sqli_canary,
                "AUTOPATCH_PATH_CANARY": canaries.path_canary,
                "AUTOPATCH_AUTH_CANARY": canaries.auth_canary,
                "AUTOPATCH_ADMIN_TOKEN": canaries.admin_token,
            }

            target_container = client.containers.run(
                self.target_image,
                name=f"autopatch-target-{run_id}",
                hostname="target",
                network=network.name,
                environment=target_env,
                labels={"autopatch.run_id": run_id, "autopatch.role": "target"},
                **HARDENED_CONTAINER_KWARGS,
            )
            containers.append(target_container)

            mock_container = None
            if include_mock_internal:
                mock_container = client.containers.run(
                    self.mock_internal_image,
                    name=f"autopatch-internal-{run_id}",
                    hostname="internal-service",
                    network=network.name,
                    environment={"AUTOPATCH_SSRF_NONCE": canaries.ssrf_nonce},
                    labels={"autopatch.run_id": run_id, "autopatch.role": "internal"},
                    **HARDENED_CONTAINER_KWARGS,
                )
                containers.append(mock_container)

            self._wait_for_target_ready(target_container, target_port)

            encoded_script = base64.b64encode(exploit.exploit_script.encode("utf-8")).decode("ascii")
            if exploit.script_language == "python":
                script_path = "/tmp/exploit.py"
                exec_cmd = f"echo {shlex.quote(encoded_script)} | base64 -d > {script_path} && python3 {script_path}"
            else:
                script_path = "/tmp/exploit.sh"
                exec_cmd = f"echo {shlex.quote(encoded_script)} | base64 -d > {script_path} && sh {script_path}"

            attacker_env = {
                "TARGET_URL": f"http://target:{target_port}",
                "INTERNAL_URL": "http://internal-service:9000" if include_mock_internal else "",
                "MARKER_PATH": canaries.cmd_marker_path,
                "CMD_NONCE": canaries.cmd_nonce,
                "SSRF_NONCE": canaries.ssrf_nonce,
            }

            attacker_container = client.containers.run(
                self.attacker_image,
                command=["sh", "-c", exec_cmd],
                name=f"autopatch-attacker-{run_id}",
                hostname="attacker",
                network=network.name,
                environment=attacker_env,
                labels={"autopatch.run_id": run_id, "autopatch.role": "attacker"},
                **HARDENED_CONTAINER_KWARGS,
            )
            containers.append(attacker_container)

            timed_out = False
            try:
                wait_res = attacker_container.wait(timeout=self.timeout_seconds)
                exit_code = int(wait_res.get("StatusCode", 1))
            except Exception as exc:
                timed_out = True
                exit_code = 124
                try:
                    attacker_container.kill()
                except DockerException:
                    pass
                stderr_extra = f"Execution timed out after {self.timeout_seconds}s: {exc}"
            else:
                stderr_extra = ""

            stdout = attacker_container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            stderr = attacker_container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
            if stderr_extra:
                stderr = f"{stderr}\n{stderr_extra}".strip()

            marker_exists, marker_content = self._read_target_marker(
                target_container, canaries.cmd_marker_path
            )
            ssrf_hits = self._read_ssrf_hits(mock_container) if mock_container is not None else []

            return SandboxExecResult(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                timed_out=timed_out,
                target_marker_exists=marker_exists,
                target_marker_content=marker_content,
                ssrf_hits=ssrf_hits,
            )

        except Exception as exc:
            return SandboxExecResult(
                exit_code=1,
                stdout="",
                stderr="",
                timed_out=False,
                error=str(exc),
            )
        finally:
            for container in reversed(containers):
                try:
                    container.remove(force=True)
                except Exception:
                    pass
            if network is not None:
                try:
                    network.remove()
                except Exception:
                    pass

    def _wait_for_target_ready(self, target_container: Any, port: int) -> None:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            res = target_container.exec_run(
                ["python3", "-c", f"import urllib.request; urllib.request.urlopen('http://127.0.0.1:{port}/health', timeout=1)"]
            )
            if getattr(res, "exit_code", 1) == 0:
                return
            time.sleep(0.2)

    def _read_target_marker(self, target_container: Any, marker_path: str) -> tuple[bool, str]:
        try:
            res = target_container.exec_run(["cat", marker_path])
            if getattr(res, "exit_code", 1) == 0:
                output = res.output.decode("utf-8", errors="replace") if isinstance(res.output, bytes) else str(res.output)
                return True, output
        except Exception:
            pass
        return False, ""

    def _read_ssrf_hits(self, mock_container: Any) -> list[str]:
        try:
            res = mock_container.exec_run(["cat", "/tmp/ssrf_hits.log"])
            if getattr(res, "exit_code", 1) == 0:
                raw = res.output.decode("utf-8", errors="replace") if isinstance(res.output, bytes) else str(res.output)
                return [line.strip() for line in raw.splitlines() if line.strip()]
        except Exception:
            pass
        return []
