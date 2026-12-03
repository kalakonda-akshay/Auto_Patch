"use client";

import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { CheckCircle2, GitCommitHorizontal, GitPullRequest, User } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  approveBackendRun,
  backendRunToPullRequest,
  fetchBackendRuns,
  triggerBackendDemoRun,
} from "@/lib/api";
import { PULL_REQUESTS, REPOS } from "@/lib/data";
import { CHIP } from "@/lib/tones";
import type { BackendRun, PullRequest } from "@/lib/types";
import { usePipeline } from "@/lib/usePipeline";
import DiffViewer from "./DiffViewer";
import KpiCards from "./KpiCards";
import PrSidebar from "./PrSidebar";
import Stepper from "./Stepper";
import Terminal from "./Terminal";
import TopNav from "./TopNav";

export default function Dashboard() {
  const [demoMode, setDemoMode] = useState(true);
  const [repo, setRepo] = useState(REPOS[0]);
  const [selectedId, setSelectedId] = useState(142);
  const [merged, setMerged] = useState<number[]>([]);
  const [toast, setToast] = useState<string | null>(null);
  const [committing, setCommitting] = useState<number | null>(null);

  const [liveRuns, setLiveRuns] = useState<BackendRun[]>([]);
  const [liveKpis, setLiveKpis] = useState({
    total_runs: 0,
    verified_patches: 0,
    awaiting_review: 0,
    failed_patches: 0,
    unconfirmed: 0,
    errors: 0,
  });

  const refreshLive = useCallback(async (preferPrNumber?: number) => {
    try {
      const data = await fetchBackendRuns();
      setLiveRuns(data.runs);
      setLiveKpis(data.kpis);
      if (data.runs.length > 0) {
        if (preferPrNumber !== undefined) {
          const target = data.runs.find((r) => r.pr_number === preferPrNumber);
          if (target) {
            setRepo(target.repo);
            setSelectedId(target.pr_number);
            return;
          }
        }
        setSelectedId((prev) =>
          data.runs.some((r) => r.pr_number === prev)
            ? prev
            : data.runs[data.runs.length - 1].pr_number,
        );
        setRepo((prev) =>
          data.runs.some((r) => r.repo === prev) ? prev : data.runs[0].repo,
        );
      }
    } catch {
      setToast("Backend API unreachable — staying in Demo Mode");
      setDemoMode(true);
    }
  }, []);

  useEffect(() => {
    if (!demoMode) {
      refreshLive();
    }
  }, [demoMode, refreshLive]);

  const livePrs: PullRequest[] = liveRuns.map(backendRunToPullRequest);
  const activePrList = demoMode ? PULL_REQUESTS : livePrs;
  const activeRepos = demoMode
    ? REPOS
    : Array.from(new Set(livePrs.map((p) => p.repo))).length > 0
      ? Array.from(new Set(livePrs.map((p) => p.repo)))
      : ["acme/workspace-service"];

  const pr =
    activePrList.find((p) => p.id === selectedId) ?? activePrList[0] ?? PULL_REQUESTS[0];
  const liveRun = !demoMode ? liveRuns.find((r) => r.pr_number === pr.id) ?? null : null;

  const pipeline = usePipeline(pr, {
    demoMode,
    liveRunId: liveRun?.run_id ?? null,
    onLiveDone: refreshLive,
  });

  const repoPrs = activePrList
    .filter((p) => p.repo === repo)
    .map((p) =>
      demoMode && pipeline.approved.includes(p.id) && pipeline.runningPrId !== p.id
        ? { ...p, outcome: "patched" as const }
        : p,
    );

  useEffect(() => {
    if (!demoMode || committing !== pr.id || pipeline.running || !pipeline.verified) return;
    setCommitting(null);
    setMerged((m) => [...m, pr.id]);
    setToast(`Patch committed to branch ${pr.fixBranch}`);
  }, [demoMode, committing, pipeline.running, pipeline.verified, pr]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3500);
    return () => clearTimeout(t);
  }, [toast]);

  function select(id: number) {
    pipeline.stop();
    setCommitting(null);
    setSelectedId(id);
  }

  function replay(id: number) {
    if (!demoMode) {
      triggerLiveRun();
      return;
    }
    const target = PULL_REQUESTS.find((p) => p.id === id)!;
    setCommitting(null);
    setMerged((m) => m.filter((x) => x !== id));
    setSelectedId(id);
    pipeline.start(target);
  }

  async function triggerLiveRun() {
    try {
      await triggerBackendDemoRun();
      await refreshLive();
    } catch {
      setToast("Failed to trigger live backend run");
    }
  }

  function simulate() {
    if (!demoMode) {
      triggerLiveRun();
      return;
    }
    setRepo(REPOS[0]);
    replay(142);
  }

  async function merge() {
    if (!demoMode && liveRun) {
      try {
        const res = await approveBackendRun(liveRun.run_id);
        if (res.committed) {
          setMerged((m) => [...m, pr.id]);
          setToast(`Patch committed to branch ${res.remediation_branch}`);
          await refreshLive(pr.id);
        }
      } catch {
        setToast("Commit failed: backend did not confirm approval");
      }
      return;
    }

    if (pipeline.held) {
      pipeline.approve();
      setCommitting(pr.id);
      return;
    }
    setMerged((m) => [...m, pr.id]);
    setToast(`Patch committed to branch ${pr.fixBranch}`);
  }

  function toggleDemoMode() {
    pipeline.stop();
    setDemoMode((prev) => {
      const next = !prev;
      if (next) {
        setRepo(REPOS[0]);
        setSelectedId(142);
      }
      return next;
    });
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="flex min-h-dvh flex-col lg:h-dvh">
        <TopNav
          repo={repo}
          repos={activeRepos}
          onRepo={setRepo}
          onSimulate={simulate}
          busy={pipeline.running}
          demoMode={demoMode}
          onToggleDemo={toggleDemoMode}
        />

        <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
          <PrSidebar prs={repoPrs} selectedId={pr.id} onSelect={select} />

          <main className="min-w-0 flex-1 space-y-4 p-4 lg:overflow-y-auto lg:p-6">
            {repoPrs.length === 0 ? (
              <div className="rounded-xl border border-dashed border-line bg-panel/60 p-12 text-center">
                <h1 className="text-lg font-semibold text-fg">
                  No pull requests scanned in this repository
                </h1>
                <p className="mt-2 text-sm text-muted">
                  New pull requests appear here once the webhook delivers them, or click Trigger Live Run above.
                </p>
                {demoMode && (
                  <button
                    onClick={() => setRepo(REPOS[0])}
                    className="mt-5 rounded-lg border border-line bg-raised px-4 py-2 text-sm font-medium hover:border-cyan/50"
                  >
                    View ecommerce-api
                  </button>
                )}
              </div>
            ) : (
              <>
                <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-panel/90 px-5 py-4 shadow-sm">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <GitPullRequest className="size-4.5 shrink-0 text-cyan" />
                      <h1 className="text-lg font-semibold tracking-tight text-fg sm:text-xl">
                        {pr.title}
                      </h1>
                      <span className="rounded-md border border-line bg-ink px-2 py-0.5 font-mono text-xs text-muted">
                        #{pr.id}
                      </span>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-xs text-muted">
                      <span>{pr.branch}</span>
                      <span className="flex items-center gap-1 text-faint">
                        <GitCommitHorizontal className="size-3.5" />
                        {pr.commit}
                      </span>
                      <span className="flex items-center gap-1 text-faint">
                        <User className="size-3.5" />
                        {pr.author}
                      </span>
                    </div>
                  </div>
                  <span
                    role="status"
                    className={`rounded-lg border px-3.5 py-1.5 font-mono text-xs font-semibold tracking-wide ${CHIP[pipeline.verdict.tone]}`}
                  >
                    {pipeline.verdict.label}
                  </span>
                </header>

                <Stepper
                  states={pipeline.stages}
                  dropped={pr.outcome === "dropped" || pr.outcome === "unconfirmed"}
                  held={pipeline.held}
                />
                <KpiCards
                  demoMode={demoMode}
                  confirmedExploits={
                    liveKpis.verified_patches + liveKpis.awaiting_review + liveKpis.failed_patches
                  }
                  unconfirmedOrDropped={liveKpis.unconfirmed}
                  verifiedPatches={liveKpis.verified_patches}
                  totalRuns={liveKpis.total_runs}
                />

                <div className="grid gap-4 min-[1360px]:grid-cols-2">
                  <Terminal
                    key={`${demoMode}-${pr.id}`}
                    logs={pipeline.logs}
                    running={pipeline.running}
                    onReplay={() => replay(pr.id)}
                  />
                  <DiffViewer
                    key={`diff-${demoMode}-${pr.id}`}
                    pr={pr}
                    ready={pipeline.patchReady}
                    held={pipeline.held}
                    verified={pipeline.verified}
                    merged={merged.includes(pr.id) || Boolean(liveRun?.committed)}
                    onMerge={merge}
                    onToast={setToast}
                  />
                </div>
              </>
            )}
          </main>
        </div>

        <div
          aria-live="polite"
          className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex justify-end"
        >
          <AnimatePresence>
            {toast && (
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 8 }}
                className="flex items-center gap-2.5 rounded-xl border border-green/40 bg-raised px-4 py-3 text-sm font-medium text-fg shadow-2xl shadow-black/70"
              >
                <CheckCircle2 className="size-4 shrink-0 text-green" />
                {toast}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </MotionConfig>
  );
}
