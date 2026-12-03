import { GitBranch, Loader2, ShieldCheck, Sparkles, Zap } from "lucide-react";
import { REPOS } from "@/lib/data";

interface Props {
  repo: string;
  repos?: string[];
  onRepo: (repo: string) => void;
  onSimulate: () => void;
  busy: boolean;
  demoMode: boolean;
  onToggleDemo: () => void;
}

export default function TopNav({
  repo,
  repos = REPOS,
  onRepo,
  onSimulate,
  busy,
  demoMode,
  onToggleDemo,
}: Props) {
  return (
    <header className="sticky top-0 z-30 border-b border-line/80 bg-panel/85 backdrop-blur-xl">
      <nav className="flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3 lg:px-6">
        <div className="flex items-center gap-3">
          <span className="relative grid size-9 place-items-center rounded-xl border border-green/40 bg-gradient-to-br from-green/20 to-cyan/10 shadow-[0_0_24px_rgba(16,185,129,0.22)]">
            <ShieldCheck className="size-5 text-green" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold tracking-tight text-fg">AutoPatch AI</span>
              <span className="hidden rounded border border-line bg-raised px-1.5 py-0.5 font-mono text-[10px] text-muted sm:inline-block">
                v1.0
              </span>
            </div>
            <p className="hidden text-[11px] text-faint sm:block">
              Adversarial Sandbox &amp; Autonomous Patch Verification
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className="flex items-center gap-2 rounded-full border border-green/30 bg-green/10 px-2.5 py-1 font-mono text-[11px] font-medium text-green">
            <span className="relative flex size-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-green opacity-60" />
              <span className="relative inline-flex size-2 rounded-full bg-green" />
            </span>
            SANDBOX ENGINE: ONLINE
          </span>

          <div
            role="group"
            aria-label="Data source mode"
            className="flex items-center rounded-full border border-line bg-ink p-0.5 font-mono text-[11px]"
          >
            <button
              type="button"
              onClick={() => demoMode && onToggleDemo()}
              className={`rounded-full px-2.5 py-1 transition ${
                !demoMode ? "bg-cyan/15 text-cyan shadow-sm" : "text-faint hover:text-fg"
              }`}
            >
              LIVE API
            </button>
            <button
              type="button"
              onClick={() => !demoMode && onToggleDemo()}
              className={`flex items-center gap-1 rounded-full px-2.5 py-1 transition ${
                demoMode ? "bg-amber/15 text-amber shadow-sm" : "text-faint hover:text-fg"
              }`}
            >
              <Sparkles className="size-3" />
              DEMO MODE
            </button>
          </div>
        </div>

        <div className="flex w-full flex-wrap items-center gap-2.5 sm:ml-auto sm:w-auto">
          <label className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-line bg-ink/80 px-3 transition focus-within:border-cyan/60 sm:flex-none">
            <GitBranch className="size-3.5 shrink-0 text-faint" />
            <span className="sr-only">Repository</span>
            <select
              value={repo}
              onChange={(e) => onRepo(e.target.value)}
              className="w-full min-w-0 bg-transparent py-2 font-mono text-xs text-fg focus:outline-none"
            >
              {repos.map((r) => (
                <option key={r} value={r} className="bg-panel text-fg">
                  {r}
                </option>
              ))}
            </select>
          </label>

          <button
            onClick={onSimulate}
            disabled={busy}
            className="flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-red to-[#dc2626] px-4 py-2 text-sm font-semibold text-white shadow-[0_0_24px_rgba(239,68,68,0.28)] transition hover:brightness-110 active:scale-[0.99] disabled:opacity-60"
          >
            {busy ? <Loader2 className="size-4 animate-spin" /> : <Zap className="size-4" />}
            {busy ? "Pipeline Running..." : demoMode ? "Simulate Live PR Attack" : "Trigger Live Run"}
          </button>
        </div>
      </nav>
    </header>
  );
}
