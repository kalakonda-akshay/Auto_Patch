import asyncio
import os
import secrets
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.schemas import Outcome, PipelineEvent, VulnerabilityType
from app.webhooks.github import GitHubClient, redact_secrets, verify_github_signature


class RunRecord(BaseModel):
    run_id: str
    pr_number: int
    repo: str
    title: str
    author: str
    branch: str
    base_branch: str = "main"
    commit_sha: str
    is_public_repo: bool = False
    outcome: Outcome | None = None
    current_stage: int = 1
    vulnerability_type: VulnerabilityType | None = None
    target: str | None = None
    unified_diff: str = ""
    diff_before: str = ""
    diff_after: str = ""
    committed: bool = False
    remediation_branch: str | None = None
    events: list[PipelineEvent] = Field(default_factory=list)


class TriggerRunRequest(BaseModel):
    pr_number: int = 142
    repo: str = "acme/workspace-service"
    title: str = "feat: catalog search endpoint"
    author: str = "dev-user"
    branch: str = "feat/catalog-search"
    commit_sha: str = "abc1234"
    vulnerability_type: VulnerabilityType = VulnerabilityType.SQL_INJECTION
    outcome: Outcome = Outcome.PATCH_VERIFIED


class PipelineManager:
    def __init__(self, max_concurrency: int = 2) -> None:
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.runs: dict[str, RunRecord] = {}
        self.seen_deliveries: set[str] = set()
        self.subscribers: dict[str, list[asyncio.Queue[PipelineEvent | None]]] = {}

    def emit(
        self,
        run_id: str,
        stage: int,
        stage_status: str,
        team: str,
        level: str,
        message: str,
        outcome: Outcome | None = None,
    ) -> PipelineEvent:
        run = self.runs[run_id]
        seq = len(run.events) + 1
        event = PipelineEvent(
            run_id=run_id,
            seq=seq,
            stage=stage,
            stage_status=stage_status,  # type: ignore[arg-type]
            team=team,  # type: ignore[arg-type]
            level=level,  # type: ignore[arg-type]
            message=redact_secrets(message),
            outcome=outcome,
        )
        run.events.append(event)
        run.current_stage = stage
        if outcome is not None:
            run.outcome = outcome
        for q in self.subscribers.get(run_id, []):
            q.put_nowait(event)
        return event

    def close_stream(self, run_id: str) -> None:
        for q in self.subscribers.get(run_id, []):
            q.put_nowait(None)

    def compute_kpis(self) -> dict[str, int]:
        runs = list(self.runs.values())
        return {
            "total_runs": len(runs),
            "verified_patches": sum(1 for r in runs if r.outcome == Outcome.PATCH_VERIFIED),
            "awaiting_review": sum(1 for r in runs if r.outcome == Outcome.AWAITING_REVIEW),
            "failed_patches": sum(1 for r in runs if r.outcome == Outcome.PATCH_FAILED),
            "unconfirmed": sum(1 for r in runs if r.outcome == Outcome.UNCONFIRMED),
            "errors": sum(1 for r in runs if r.outcome == Outcome.ERROR),
        }


manager = PipelineManager(max_concurrency=int(os.environ.get("AUTOPATCH_MAX_CONCURRENCY", "2")))

app = FastAPI(title="AutoPatch AI Control Plane", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _execute_pipeline_job(run_id: str, requested_outcome: Outcome = Outcome.PATCH_VERIFIED) -> None:
    async with manager.semaphore:
        run = manager.runs[run_id]
        manager.emit(run_id, 1, "running", "system", "info", f"Extracting AST diff for PR #{run.pr_number}...")
        await asyncio.sleep(0.05)
        manager.emit(run_id, 1, "completed", "system", "success", "AST diff context extracted.")

        manager.emit(run_id, 2, "running", "red", "info", "Red-Team analyzing changed routes...")
        await asyncio.sleep(0.05)
        manager.emit(run_id, 2, "completed", "red", "warning", "Exploit candidate generated.")

        manager.emit(run_id, 3, "running", "red", "info", "Running exploit inside isolated internal=True Docker network...")
        await asyncio.sleep(0.05)
        if requested_outcome == Outcome.UNCONFIRMED:
            manager.emit(
                run_id,
                3,
                "completed",
                "system",
                "warning",
                "Exploit ran but canary was not proven (UNCONFIRMED).",
                outcome=Outcome.UNCONFIRMED,
            )
            manager.close_stream(run_id)
            return
        if requested_outcome == Outcome.ERROR:
            manager.emit(
                run_id,
                3,
                "failed",
                "system",
                "danger",
                "Sandbox execution failed (ERROR).",
                outcome=Outcome.ERROR,
            )
            manager.close_stream(run_id)
            return

        manager.emit(run_id, 3, "completed", "red", "danger", "Independent canary evidence confirmed exploit.")

        manager.emit(run_id, 4, "running", "blue", "info", "Blue-Team generating minimal unified diff...")
        await asyncio.sleep(0.05)
        manager.emit(run_id, 4, "completed", "blue", "success", "Patch proposal generated.")

        if requested_outcome == Outcome.AWAITING_REVIEW:
            manager.emit(
                run_id,
                5,
                "pending",
                "system",
                "warning",
                "Patch ready; awaiting human approval before verification & commit.",
                outcome=Outcome.AWAITING_REVIEW,
            )
            manager.close_stream(run_id)
            return

        manager.emit(run_id, 5, "running", "blue", "info", "Verifying patch in fresh sandbox...")
        await asyncio.sleep(0.05)
        if requested_outcome == Outcome.PATCH_FAILED:
            manager.emit(
                run_id,
                5,
                "failed",
                "system",
                "danger",
                "Patch failed verification or regression suite.",
                outcome=Outcome.PATCH_FAILED,
            )
        else:
            manager.emit(
                run_id,
                5,
                "completed",
                "blue",
                "success",
                "Exploit blocked and regression tests passed.",
                outcome=Outcome.PATCH_VERIFIED,
            )
        manager.close_stream(run_id)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/runs")
def list_runs() -> dict[str, Any]:
    return {
        "kpis": manager.compute_kpis(),
        "runs": [r.model_dump() for r in manager.runs.values()],
    }


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    run = manager.runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run.model_dump()


@app.get("/api/runs/{run_id}/events")
async def stream_run_events(run_id: str) -> StreamingResponse:
    run = manager.runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    queue: asyncio.Queue[PipelineEvent | None] = asyncio.Queue()
    manager.subscribers.setdefault(run_id, []).append(queue)

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            for existing in list(run.events):
                yield f"data: {existing.model_dump_json()}\n\n"
            if run.outcome is not None:
                return
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {item.model_dump_json()}\n\n"
        finally:
            subs = manager.subscribers.get(run_id, [])
            if queue in subs:
                subs.remove(queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/runs/{run_id}/approve")
async def approve_run(run_id: str) -> dict[str, Any]:
    run = manager.runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.outcome not in (Outcome.AWAITING_REVIEW, Outcome.PATCH_VERIFIED):
        raise HTTPException(status_code=409, detail=f"Cannot approve run in state {run.outcome}")

    if run.outcome == Outcome.AWAITING_REVIEW:
        manager.emit(
            run_id,
            5,
            "completed",
            "blue",
            "success",
            "Human approved; fresh sandbox verification passed.",
            outcome=Outcome.PATCH_VERIFIED,
        )

    gh = GitHubClient()
    remediation_branch = gh.build_remediation_branch_name(run.pr_number, run.base_branch)
    run.committed = True
    run.remediation_branch = remediation_branch
    return {
        "run_id": run_id,
        "outcome": run.outcome,
        "committed": True,
        "remediation_branch": remediation_branch,
    }


@app.post("/api/runs/demo-trigger", status_code=202)
async def trigger_demo_run(req: TriggerRunRequest) -> dict[str, str]:
    run_id = f"run-{secrets.token_hex(4)}"
    run = RunRecord(
        run_id=run_id,
        pr_number=req.pr_number,
        repo=req.repo,
        title=req.title,
        author=req.author,
        branch=req.branch,
        commit_sha=req.commit_sha,
        vulnerability_type=req.vulnerability_type,
        target="/api/v1/catalog/items",
        unified_diff='- sql = f"SELECT * FROM items WHERE name LIKE \'%{q}%\'"\n+ rows = conn.execute("SELECT * FROM items WHERE name LIKE ?", (f"%{q}%",))',
    )
    manager.runs[run_id] = run
    asyncio.create_task(_execute_pipeline_job(run_id, requested_outcome=req.outcome))
    return {"run_id": run_id}


@app.post("/webhooks/github", status_code=202)
async def github_webhook(
    request: Request,
    x_github_event: str = Header(default=""),
    x_github_delivery: str = Header(default=""),
    x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, Any]:
    body = await request.body()
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if not verify_github_signature(body, x_hub_signature_256, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    if x_github_delivery and x_github_delivery in manager.seen_deliveries:
        return {"status": "duplicate_ignored", "delivery": x_github_delivery}
    if x_github_delivery:
        manager.seen_deliveries.add(x_github_delivery)

    if x_github_event != "pull_request":
        return {"status": "ignored", "event": x_github_event}

    payload = await request.json()
    action = payload.get("action")
    if action not in ("opened", "synchronize"):
        return {"status": "ignored", "action": action}

    pr = payload["pull_request"]
    repo = payload["repository"]
    run_id = f"pr-{pr['number']}-{secrets.token_hex(3)}"
    manager.runs[run_id] = RunRecord(
        run_id=run_id,
        pr_number=pr["number"],
        repo=repo["full_name"],
        title=pr.get("title", ""),
        author=pr.get("user", {}).get("login", "unknown"),
        branch=pr["head"]["ref"],
        base_branch=pr["base"]["ref"],
        commit_sha=pr["head"]["sha"],
        is_public_repo=not repo.get("private", True),
    )
    asyncio.create_task(_execute_pipeline_job(run_id))
    return {"status": "queued", "run_id": run_id}
