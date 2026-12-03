from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class VulnerabilityType(str, Enum):
    SQL_INJECTION = "sql_injection"
    COMMAND_INJECTION = "command_injection"
    PATH_TRAVERSAL = "path_traversal"
    SSRF = "ssrf"
    AUTH_BYPASS = "auth_bypass"


class Outcome(str, Enum):
    PATCH_VERIFIED = "PATCH_VERIFIED"
    AWAITING_REVIEW = "AWAITING_REVIEW"
    PATCH_FAILED = "PATCH_FAILED"
    UNCONFIRMED = "UNCONFIRMED"
    ERROR = "ERROR"


class PipelineEvent(BaseModel):
    run_id: str
    seq: int
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    stage: int = Field(ge=1, le=5)
    stage_status: Literal["running", "completed", "failed", "skipped", "pending"]
    team: Literal["red", "blue", "system"]
    level: Literal["info", "warning", "success", "danger"]
    message: str
    outcome: Outcome | None = None


class ExploitPlan(BaseModel):
    vulnerability_type: VulnerabilityType
    target_endpoint_or_function: str
    exploit_script: str
    script_language: Literal["python", "shell"] = "python"


class PatchProposal(BaseModel):
    unified_diff: str
    summary: str = ""


class CanaryBundle(BaseModel):
    run_id: str
    sqli_canary: str
    cmd_nonce: str
    cmd_marker_path: str
    path_canary: str
    ssrf_nonce: str
    auth_canary: str
    admin_token: str


class SandboxExecResult(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str | None = None
    target_marker_exists: bool = False
    target_marker_content: str = ""
    ssrf_hits: list[str] = Field(default_factory=list)


class VerificationResult(BaseModel):
    run_id: str
    vulnerability_type: VulnerabilityType
    confirmed: bool
    outcome: Outcome
    evidence: str
    exec_result: SandboxExecResult | None = None
