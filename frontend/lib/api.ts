import type {
  BackendOutcome,
  BackendPipelineEvent,
  BackendRun,
  DiffRow,
  LogLine,
  Outcome,
  PullRequest,
  Tone,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8080";

export function mapOutcome(outcome: BackendOutcome | null): Outcome {
  switch (outcome) {
    case "PATCH_VERIFIED":
      return "patched";
    case "AWAITING_REVIEW":
      return "review";
    case "PATCH_FAILED":
      return "failed";
    case "UNCONFIRMED":
      return "unconfirmed";
    case "ERROR":
      return "error";
    default:
      return "review";
  }
}

export function mapEventTone(level: BackendPipelineEvent["level"]): Tone {
  switch (level) {
    case "danger":
      return "red";
    case "success":
      return "green";
    case "warning":
      return "amber";
    default:
      return "cyan";
  }
}

export function eventToLogLine(evt: BackendPipelineEvent): LogLine {
  const dt = new Date(evt.timestamp);
  const time = Number.isNaN(dt.getTime())
    ? evt.timestamp.slice(11, 19)
    : dt.toISOString().slice(11, 19);
  return {
    stage: Math.max(0, Math.min(4, evt.stage - 1)),
    tab: evt.team === "blue" ? "blue" : "red",
    time,
    tone: mapEventTone(evt.level),
    text: evt.message,
  };
}

function parseUnifiedDiff(diffText: string): DiffRow[] {
  if (!diffText.trim()) {
    return [{ type: "ctx", text: "// No patch diff generated yet." }];
  }
  return diffText.split("\n").map((line) => {
    if (line.startsWith("+") && !line.startsWith("+++")) {
      return { type: "add", text: line.slice(1) };
    }
    if (line.startsWith("-") && !line.startsWith("---")) {
      return { type: "del", text: line.slice(1) };
    }
    return { type: "ctx", text: line };
  });
}

export function backendRunToPullRequest(run: BackendRun): PullRequest {
  const outcome = mapOutcome(run.outcome);
  const severity: PullRequest["severity"] =
    outcome === "unconfirmed" || outcome === "error"
      ? "DROPPED"
      : run.vulnerability_type === "sql_injection" || run.vulnerability_type === "command_injection"
        ? "CRITICAL"
        : "HIGH";

  return {
    id: run.pr_number,
    repo: run.repo,
    title: run.title || `PR #${run.pr_number}`,
    branch: run.branch,
    fixBranch: run.remediation_branch || `autopatch/fix-pr-${run.pr_number}`,
    author: run.author,
    commit: run.commit_sha.slice(0, 7),
    severity,
    vuln: run.vulnerability_type || "security_scan",
    outcome,
    file: run.target || "app/routes.py",
    startLine: 1,
    diff: parseUnifiedDiff(run.unified_diff),
    note: `Run ${run.run_id} (${run.outcome ?? "RUNNING"})`,
    logs: run.events.map(eventToLogLine),
  };
}

export async function fetchBackendRuns(): Promise<{
  runs: BackendRun[];
  kpis: {
    total_runs: number;
    verified_patches: number;
    awaiting_review: number;
    failed_patches: number;
    unconfirmed: number;
    errors: number;
  };
}> {
  const resp = await fetch(`${API_BASE}/api/runs`, { cache: "no-store" });
  if (!resp.ok) throw new Error(`Failed to fetch runs: ${resp.status}`);
  return resp.json();
}

export async function triggerBackendDemoRun(): Promise<{ run_id: string }> {
  const resp = await fetch(`${API_BASE}/api/runs/demo-trigger`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!resp.ok) throw new Error(`Failed to trigger run: ${resp.status}`);
  return resp.json();
}

export async function approveBackendRun(runId: string): Promise<{
  run_id: string;
  outcome: BackendOutcome;
  committed: boolean;
  remediation_branch: string;
}> {
  const resp = await fetch(`${API_BASE}/api/runs/${encodeURIComponent(runId)}/approve`, {
    method: "POST",
  });
  if (!resp.ok) throw new Error(`Failed to approve run: ${resp.status}`);
  return resp.json();
}
