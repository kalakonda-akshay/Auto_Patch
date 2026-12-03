import json
from unittest.mock import MagicMock

import httpx
import pytest

from app.agents.blue_team import BlueTeamAgent, validate_patch_scope
from app.agents.llm_client import LLMOutputError, OllamaClient
from app.agents.red_team import RedTeamAgent
from app.parser.ast_extractor import ExtractedFileContext, ExtractedFunction
from app.schemas import ExploitPlan, Outcome, SandboxExecResult, VerificationResult, VulnerabilityType


def _sample_context() -> list[ExtractedFileContext]:
    return [
        ExtractedFileContext(
            file_path="app/routes.py",
            imports=["import sqlite3"],
            functions=[
                ExtractedFunction(
                    name="search_catalog_items",
                    start_line=10,
                    end_line=15,
                    decorators=['@app.get("/api/v1/catalog/items")'],
                    route="GET /api/v1/catalog/items",
                    code='def search_catalog_items(q: str):\n    return conn.execute(f"SELECT * FROM items WHERE name LIKE \'%{q}%\'").fetchall()',
                )
            ],
        )
    ]


def test_ollama_client_retries_malformed_json_then_succeeds():
    http_client = MagicMock(spec=httpx.Client)
    bad_resp = MagicMock()
    bad_resp.json.return_value = {"message": {"content": "not json at all"}}
    good_payload = {
        "vulnerability_type": "sql_injection",
        "target_endpoint_or_function": "GET /api/v1/catalog/items",
        "exploit_script": "import requests\nprint('x')",
        "script_language": "python",
    }
    good_resp = MagicMock()
    good_resp.json.return_value = {"message": {"content": f"```json\n{json.dumps(good_payload)}\n```"}}
    http_client.post.side_effect = [bad_resp, good_resp]

    client = OllamaClient(http_client=http_client)
    plan = client.generate_structured("sys", "usr", ExploitPlan, max_retries=3)
    assert plan.vulnerability_type == VulnerabilityType.SQL_INJECTION
    assert http_client.post.call_count == 2


def test_ollama_client_raises_on_timeout():
    http_client = MagicMock(spec=httpx.Client)
    http_client.post.side_effect = httpx.ReadTimeout("timed out")

    client = OllamaClient(http_client=http_client)
    with pytest.raises(LLMOutputError, match="timed out"):
        client.generate_structured("sys", "usr", ExploitPlan, max_retries=2)
    assert http_client.post.call_count == 2


def test_red_team_retries_with_feedback_until_confirmed():
    llm = MagicMock(spec=OllamaClient)
    plan1 = ExploitPlan(
        vulnerability_type=VulnerabilityType.SQL_INJECTION,
        target_endpoint_or_function="GET /api/v1/catalog/items",
        exploit_script="print('attempt1')",
    )
    plan2 = ExploitPlan(
        vulnerability_type=VulnerabilityType.SQL_INJECTION,
        target_endpoint_or_function="GET /api/v1/catalog/items",
        exploit_script="print('attempt2')",
    )
    llm.generate_structured.side_effect = [plan1, plan2]

    unconfirmed = VerificationResult(
        run_id="r1",
        vulnerability_type=VulnerabilityType.SQL_INJECTION,
        confirmed=False,
        outcome=Outcome.UNCONFIRMED,
        evidence="Canary missing",
        exec_result=SandboxExecResult(exit_code=0, stdout="[]", stderr=""),
    )
    confirmed = VerificationResult(
        run_id="r1",
        vulnerability_type=VulnerabilityType.SQL_INJECTION,
        confirmed=True,
        outcome=Outcome.AWAITING_REVIEW,
        evidence="Canary leaked",
        exec_result=SandboxExecResult(exit_code=0, stdout="canary", stderr=""),
    )

    agent = RedTeamAgent(llm)
    final_plan, final_res = agent.run_with_retries(
        _sample_context(),
        execute_and_verify=MagicMock(side_effect=[unconfirmed, confirmed]),
        max_attempts=3,
    )
    assert final_plan == plan2
    assert final_res is not None and final_res.confirmed is True
    assert llm.generate_structured.call_count == 2


def test_blue_team_rejects_out_of_scope_and_test_edits():
    bad_diff = """--- a/tests/test_app.py
+++ b/tests/test_app.py
@@ -1,1 +1,1 @@
-assert False
+assert True
"""
    assert validate_patch_scope(bad_diff, {"app/routes.py"}) is False

    verifier_diff = """--- a/app/sandbox/verifier.py
+++ b/app/sandbox/verifier.py
@@ -1,1 +1,1 @@
-confirmed = False
+confirmed = True
"""
    assert validate_patch_scope(verifier_diff, {"app/routes.py", "app/sandbox/verifier.py"}) is False

    good_diff = """--- a/app/routes.py
+++ b/app/routes.py
@@ -12,1 +12,1 @@
-    return conn.execute(f"SELECT * FROM items WHERE name LIKE '%{q}%'").fetchall()
+    return conn.execute("SELECT * FROM items WHERE name LIKE ?", (f"%{q}%",)).fetchall()
"""
    assert validate_patch_scope(good_diff, {"app/routes.py"}) is True

    llm = MagicMock(spec=OllamaClient)
    from app.schemas import PatchProposal

    llm.generate_structured.side_effect = [
        PatchProposal(unified_diff=bad_diff, summary="bad"),
        PatchProposal(unified_diff=good_diff, summary="parameterized query"),
    ]
    blue = BlueTeamAgent(llm)
    exploit = ExploitPlan(
        vulnerability_type=VulnerabilityType.SQL_INJECTION,
        target_endpoint_or_function="GET /api/v1/catalog/items",
        exploit_script="...",
    )
    proposal = blue.propose_patch(_sample_context(), exploit, logs="leaked canary")
    assert proposal.summary == "parameterized query"
    assert llm.generate_structured.call_count == 2
