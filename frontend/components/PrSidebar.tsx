"use client";

import { Search } from "lucide-react";
import { useState } from "react";
import { CHIP, TEXT } from "@/lib/tones";
import type { PullRequest, Tone } from "@/lib/types";

const FILTERS: { label: string; match: (p: PullRequest) => boolean }[] = [
  { label: "All PRs", match: () => true },
  {
    label: "Confirmed Exploits",
    match: (p) => p.outcome === "patched" || p.outcome === "review" || p.outcome === "failed",
  },
  { label: "Auto-Patched", match: (p) => p.outcome === "patched" },
  {
    label: "Unconfirmed / Dropped",
    match: (p) => p.outcome === "dropped" || p.outcome === "unconfirmed" || p.outcome === "error",
  },
];

const STATUS: Record<PullRequest["outcome"], { text: string; tone: Tone; dot: string }> = {
  patched: { text: "Confirmed & patched", tone: "green", dot: "bg-green" },
  dropped: { text: "Dropped by sandbox", tone: "muted", dot: "bg-faint" },
  review: { text: "Exploit confirmed, awaiting review", tone: "amber", dot: "bg-amber" },
  unconfirmed: { text: "Unconfirmed (not proven safe)", tone: "amber", dot: "bg-amber" },
  failed: { text: "Patch failed verification", tone: "red", dot: "bg-red" },
  error: { text: "Sandbox / pipeline error", tone: "red", dot: "bg-red" },
};

const SEVERITY: Record<PullRequest["severity"], Tone> = {
  CRITICAL: "red",
  HIGH: "amber",
  DROPPED: "muted",
};

interface Props {
  prs: PullRequest[];
  selectedId: number;
  onSelect: (id: number) => void;
}

export default function PrSidebar({ prs, selectedId, onSelect }: Props) {
  const [filter, setFilter] = useState(0);
  const [query, setQuery] = useState("");

  const q = query.trim().toLowerCase();
  const visible = prs
    .filter(FILTERS[filter].match)
    .filter(
      (p) =>
        !q ||
        p.title.toLowerCase().includes(q) ||
        p.branch.toLowerCase().includes(q) ||
        p.vuln.toLowerCase().includes(q) ||
        p.author.toLowerCase().includes(q) ||
        String(p.id).includes(q),
    );

  return (
    <aside className="flex shrink-0 flex-col border-b border-line bg-panel/95 lg:w-84 lg:border-r lg:border-b-0">
      <div className="space-y-3 border-b border-line p-3.5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold tracking-tight text-fg">Pull request queue</h2>
          <span className="rounded-md border border-line bg-ink px-2 py-0.5 font-mono text-[11px] text-muted">
            {prs.length} total
          </span>
        </div>

        <label className="flex items-center gap-2 rounded-lg border border-line bg-ink/90 px-2.5 py-1.5 transition focus-within:border-cyan/60">
          <Search className="size-3.5 shrink-0 text-faint" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search PR #, title, branch, vuln..."
            className="w-full bg-transparent text-xs text-fg placeholder:text-faint focus:outline-none"
          />
        </label>

        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f, i) => (
            <button
              key={f.label}
              aria-pressed={filter === i}
              onClick={() => setFilter(i)}
              className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                filter === i
                  ? "border-cyan/50 bg-cyan/10 text-fg"
                  : "border-line bg-ink/50 text-muted hover:border-line/80 hover:text-fg"
              }`}
            >
              {f.label}{" "}
              <span className="ml-0.5 font-mono text-faint">{prs.filter(f.match).length}</span>
            </button>
          ))}
        </div>
      </div>

      <ul className="max-h-80 overflow-y-auto lg:max-h-none lg:flex-1">
        {visible.map((p) => {
          const selected = p.id === selectedId;
          const st = STATUS[p.outcome];
          return (
            <li key={p.id} className="border-b border-line/70">
              <button
                onClick={() => onSelect(p.id)}
                aria-current={selected}
                className={`w-full border-l-2 px-3.5 py-3 text-left transition ${
                  selected
                    ? "border-l-cyan bg-raised/90"
                    : "border-l-transparent hover:bg-raised/45"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-medium text-muted">#{p.id}</span>
                  <span
                    className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${CHIP[SEVERITY[p.severity]]}`}
                  >
                    {p.severity}: {p.vuln}
                  </span>
                </div>
                <div className="mt-1.5 text-sm font-medium text-fg">{p.title}</div>
                <div className="mt-1 truncate font-mono text-[11px] text-faint">
                  {p.branch} · {p.author}
                </div>
                <div className={`mt-2 flex items-center gap-1.5 text-xs font-medium ${TEXT[st.tone]}`}>
                  <span className={`size-1.5 rounded-full ${st.dot}`} />
                  {st.text}
                </div>
              </button>
            </li>
          );
        })}
        {visible.length === 0 && (
          <li className="p-5 text-center text-xs text-muted">
            No pull requests match this filter.
          </li>
        )}
      </ul>
    </aside>
  );
}
