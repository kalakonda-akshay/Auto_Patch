"use client";

import { useCallback, useEffect, useState } from "react";
import { API_BASE, eventToLogLine } from "./api";
import { APPROVAL_LOGS, STAGES } from "./data";
import type { BackendOutcome, BackendPipelineEvent, LogLine, PullRequest, StageState, Tone } from "./types";

const RUN_MS = 6000;

interface Run {
  prId: number;
  from: number;
  shown: number;
  total: number;
  interval: number;
}

export interface Verdict {
  label: string;
  tone: Tone;
}

function verdictFromOutcome(outcome: PullRequest["outcome"] | BackendOutcome, running: boolean): Verdict {
  if (outcome === "patched" || outcome === "PATCH_VERIFIED") return { label: "PATCH VERIFIED", tone: "green" };
  if (outcome === "dropped") return { label: "FALSE POSITIVE", tone: "muted" };
  if (outcome === "unconfirmed" || outcome === "UNCONFIRMED") return { label: "UNCONFIRMED", tone: "amber" };
  if (outcome === "failed" || outcome === "PATCH_FAILED") return { label: "PATCH FAILED", tone: "red" };
  if (outcome === "error" || outcome === "ERROR") return { label: "ERROR", tone: "red" };
  if (!running && (outcome === "review" || outcome === "AWAITING_REVIEW")) return { label: "AWAITING REVIEW", tone: "amber" };
  return { label: "ANALYZING", tone: "cyan" };
}

/**
 * Drives either the Demo Mode simulation or a live backend SSE subscription.
 */
export function usePipeline(
  pr: PullRequest,
  options?: { demoMode?: boolean; liveRunId?: string | null; onLiveDone?: () => void },
) {
  const demoMode = options?.demoMode ?? true;
  const liveRunId = options?.liveRunId ?? null;
  const onLiveDone = options?.onLiveDone;

  const [run, setRun] = useState<Run | null>(null);
  const [approved, setApproved] = useState<number[]>([]);
  const [liveEvents, setLiveEvents] = useState<BackendPipelineEvent[]>([]);
  const [liveStreaming, setLiveStreaming] = useState(false);

  useEffect(() => {
    if (demoMode || !liveRunId) {
      setLiveEvents([]);
      setLiveStreaming(false);
      return;
    }
    setLiveEvents([]);
    setLiveStreaming(true);
    const es = new EventSource(`${API_BASE}/api/runs/${encodeURIComponent(liveRunId)}/events`);
    es.onmessage = (msg) => {
      try {
        const evt = JSON.parse(msg.data) as BackendPipelineEvent;
        setLiveEvents((prev) => (prev.some((e) => e.seq === evt.seq) ? prev : [...prev, evt]));
        if (evt.outcome !== null) {
          setLiveStreaming(false);
          es.close();
          onLiveDone?.();
        }
      } catch {
        // Ignore malformed frames
      }
    };
    es.onerror = () => {
      setLiveStreaming(false);
      es.close();
    };
    return () => {
      es.close();
    };
  }, [demoMode, liveRunId, onLiveDone]);

  const active = demoMode && run?.prId === pr.id ? run : null;
  const isApproved = approved.includes(pr.id);
  const allDemoLogs: LogLine[] = isApproved ? [...pr.logs, ...APPROVAL_LOGS] : pr.logs;
  const logs: LogLine[] = demoMode
    ? active
      ? allDemoLogs.slice(0, active.shown)
      : allDemoLogs
    : liveEvents.length >= pr.logs.length && liveEvents.length > 0
      ? liveEvents.map(eventToLogLine)
      : pr.logs;

  const running = demoMode ? active !== null : liveStreaming;

  useEffect(() => {
    if (!demoMode || !run) return;
    const t = setTimeout(() => {
      setRun(run.shown >= run.total ? null : { ...run, shown: run.shown + 1 });
    }, run.interval);
    return () => clearTimeout(t);
  }, [demoMode, run]);

  const start = useCallback((target: PullRequest) => {
    setApproved((a) => a.filter((id) => id !== target.id));
    const total = target.logs.length;
    setRun({ prId: target.id, from: 0, shown: 0, total, interval: RUN_MS / (total + 1) });
  }, []);

  const stop = useCallback(() => setRun(null), []);

  const approve = useCallback(() => {
    setApproved((a) => [...a, pr.id]);
    const from = pr.logs.length;
    setRun({ prId: pr.id, from, shown: from, total: from + APPROVAL_LOGS.length, interval: 600 });
  }, [pr]);

  const lastEvt = liveEvents.length > 0 ? liveEvents[liveEvents.length - 1] : null;
  const backendPatched = !demoMode && !running && pr.outcome === "patched";
  const held = demoMode
    ? pr.outcome === "review" && !isApproved
    : !backendPatched && ((lastEvt?.outcome ?? null) === "AWAITING_REVIEW" || (lastEvt === null && pr.outcome === "review"));

  const current = logs.length ? logs[logs.length - 1].stage : 0;

  const stages: StageState[] = STAGES.map((_, i) => {
    if (!demoMode && backendPatched) {
      return "completed";
    }
    if (!demoMode && lastEvt) {
      const stageNum = i + 1;
      if (stageNum < lastEvt.stage) return "completed";
      if (stageNum === lastEvt.stage) return lastEvt.stage_status;
      if (lastEvt.outcome === "UNCONFIRMED" || lastEvt.outcome === "ERROR") return "skipped";
      return "pending";
    }
    if (running) return i < current ? "completed" : i === current ? "running" : "pending";
    if (pr.outcome === "dropped" || pr.outcome === "unconfirmed" || pr.outcome === "error") {
      return i < 2 ? "completed" : i === 2 ? "failed" : "skipped";
    }
    if (pr.outcome === "failed") {
      return i < 4 ? "completed" : "failed";
    }
    if (held && i === 4) return "pending";
    return "completed";
  });

  const verified = demoMode
    ? logs.some((l) => l.text.includes("PATCH VERIFIED"))
    : backendPatched || lastEvt?.outcome === "PATCH_VERIFIED";

  const verdict: Verdict = demoMode
    ? verified
      ? { label: "PATCH VERIFIED", tone: "green" }
      : !running && pr.outcome === "dropped"
        ? { label: "FALSE POSITIVE", tone: "muted" }
        : !running && held
          ? { label: "AWAITING REVIEW", tone: "amber" }
          : logs.some((l) => l.text.includes("EXPLOIT SUCCEEDED"))
            ? { label: "EXPLOIT PROVEN", tone: "red" }
            : { label: "ANALYZING", tone: "cyan" }
    : backendPatched
      ? { label: "PATCH VERIFIED", tone: "green" }
      : lastEvt?.outcome
        ? verdictFromOutcome(lastEvt.outcome, running)
        : running
          ? { label: "ANALYZING", tone: "cyan" }
          : verdictFromOutcome(pr.outcome, false);

  const patchReady = demoMode
    ? pr.outcome === "dropped" || !running || logs.some((l) => l.stage >= 4 || l.text.startsWith("Patch synthesized"))
    : !running || (lastEvt?.stage ?? 0) >= 4;

  return { approved, logs, stages, verdict, running, held, verified, patchReady, runningPrId: run?.prId, start, stop, approve };
}
