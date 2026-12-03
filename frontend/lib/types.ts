export type Tone = "red" | "green" | "cyan" | "amber" | "muted";

export type Outcome = "patched" | "dropped" | "review" | "unconfirmed" | "failed" | "error";

export type BackendOutcome =
  | "PATCH_VERIFIED"
  | "AWAITING_REVIEW"
  | "PATCH_FAILED"
  | "UNCONFIRMED"
  | "ERROR";

export interface BackendPipelineEvent {
  run_id: string;
  seq: number;
  timestamp: string;
  stage: number;
  stage_status: StageState;
  team: "red" | "blue" | "system";
  level: "info" | "warning" | "success" | "danger";
  message: string;
  outcome: BackendOutcome | null;
}

export interface BackendRun {
  run_id: string;
  pr_number: number;
  repo: string;
  title: string;
  author: string;
  branch: string;
  base_branch: string;
  commit_sha: string;
  outcome: BackendOutcome | null;
  current_stage: number;
  vulnerability_type: string | null;
  target: string | null;
  unified_diff: string;
  committed: boolean;
  remediation_branch: string | null;
  events: BackendPipelineEvent[];
}

export type StageState = "completed" | "running" | "failed" | "pending" | "skipped";

export type LogTab = "red" | "blue";

export interface LogLine {
  /** Pipeline stage (0-4) that emits this line. */
  stage: number;
  tab: LogTab;
  time: string;
  tone: Tone;
  text: string;
}

export interface DiffRow {
  type: "ctx" | "del" | "add";
  text: string;
}

export interface PullRequest {
  id: number;
  repo: string;
  title: string;
  branch: string;
  fixBranch: string;
  author: string;
  commit: string;
  severity: "CRITICAL" | "HIGH" | "DROPPED";
  vuln: string;
  outcome: Outcome;
  file: string;
  startLine: number;
  diff: DiffRow[];
  note: string;
  logs: LogLine[];
}
