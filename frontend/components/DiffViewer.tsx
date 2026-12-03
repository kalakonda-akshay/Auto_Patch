"use client";

import { Check, Copy, FileCode2, GitMerge, Loader2 } from "lucide-react";
import { useState } from "react";
import type { DiffRow, PullRequest } from "@/lib/types";

type Numbered = DiffRow & { old?: number; new?: number };

function numberRows(rows: DiffRow[], start: number): Numbered[] {
  let o = start;
  let n = start;
  return rows.map((r) => ({
    ...r,
    old: r.type === "add" ? undefined : o++,
    new: r.type === "del" ? undefined : n++,
  }));
}

function pairRows(rows: Numbered[]) {
  const out: [Numbered?, Numbered?][] = [];
  let dels: Numbered[] = [];
  let adds: Numbered[] = [];
  const flush = () => {
    for (let i = 0; i < Math.max(dels.length, adds.length); i++) out.push([dels[i], adds[i]]);
    dels = [];
    adds = [];
  };
  for (const r of rows) {
    if (r.type === "del") dels.push(r);
    else if (r.type === "add") adds.push(r);
    else {
      flush();
      out.push([r, r]);
    }
  }
  flush();
  return out;
}

const BG = { del: "bg-red/12", add: "bg-green/12", ctx: "" };
const SIGN = { del: "-", add: "+", ctx: " " };
const NUM = "w-9 shrink-0 pr-2 text-right text-faint select-none";

function Code({ row, wrap = false }: { row: Numbered; wrap?: boolean }) {
  return (
    <>
      <span className={`w-5 shrink-0 text-center select-none ${row.type === "del" ? "text-red" : "text-green"}`}>
        {SIGN[row.type]}
      </span>
      <span className={`pr-4 ${wrap ? "min-w-0 flex-1 break-words whitespace-pre-wrap" : "whitespace-pre"}`}>
        {row.text}
      </span>
    </>
  );
}

interface Props {
  pr: PullRequest;
  ready: boolean;
  held: boolean;
  verified: boolean;
  merged: boolean;
  onMerge: () => void;
  onToast: (message: string) => void;
}

export default function DiffViewer({ pr, ready, held, verified, merged, onMerge, onToast }: Props) {
  const [mode, setMode] = useState<"unified" | "split">("unified");
  const [copied, setCopied] = useState(false);
  const dropped =
    pr.outcome === "dropped" ||
    pr.outcome === "unconfirmed" ||
    pr.outcome === "failed" ||
    pr.outcome === "error";
  const rows = numberRows(pr.diff, pr.startLine);
  const canMerge = ready && !dropped && !merged && (verified || held);

  async function copy() {
    const body = pr.diff
      .filter((r) => r.type !== "del")
      .map((r) => r.text)
      .join("\n");
    try {
      await navigator.clipboard.writeText("```suggestion\n" + body + "\n```");
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
      onToast("GitHub suggestion copied to clipboard");
    } catch {
      onToast("Copy failed. Allow clipboard access and try again.");
    }
  }

  return (
    <section
      aria-label="Code diff"
      className="flex h-[32rem] min-w-0 flex-col overflow-hidden rounded-xl border border-line bg-panel shadow-sm"
    >
      <div className="flex items-center justify-between gap-3 border-b border-line px-3.5 py-2.5">
        <h2 className="flex min-w-0 items-center gap-2 truncate font-mono text-xs font-medium text-fg" title={pr.file}>
          <FileCode2 className="size-3.5 shrink-0 text-cyan" />
          <span className="truncate">{pr.file}</span>
        </h2>
        <div className="flex shrink-0 rounded-lg border border-line bg-ink p-0.5">
          {(["unified", "split"] as const).map((m) => (
            <button
              key={m}
              aria-pressed={mode === m}
              onClick={() => setMode(m)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium capitalize transition ${
                mode === m ? "bg-raised text-fg shadow-sm" : "text-faint hover:text-fg"
              }`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      <p className="border-b border-line bg-ink/40 px-3.5 py-2 text-xs leading-relaxed text-muted">
        {dropped ? "Diff shows the author's own change. " : ""}
        {pr.note}
      </p>

      <div className="flex-1 overflow-auto bg-[#050608] py-2 font-mono text-xs leading-6">
        {!ready ? (
          <div className="flex h-full items-center justify-center gap-2 text-cyan">
            <Loader2 className="size-4 animate-spin" /> Patch not synthesized yet
          </div>
        ) : mode === "unified" ? (
          <div>
            {rows.map((r, i) => (
              <div key={i} className={`flex ${BG[r.type]}`}>
                <span className={NUM}>{r.old}</span>
                <span className={NUM}>{r.new}</span>
                <Code row={r} wrap />
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-2">
            {[0, 1].map((side) => (
              <div key={side} className={`overflow-x-auto ${side ? "border-l border-line" : ""}`}>
                <div className="w-max min-w-full">
                  {pairRows(rows).map((pair, i) => {
                    const r = pair[side];
                    return (
                      <div key={i} className={`flex ${r ? BG[r.type] : ""}`}>
                        <span className={NUM}>{r ? (side ? r.new : r.old) : ""}</span>
                        {r ? <Code row={r} /> : <span className="px-2">&nbsp;</span>}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line bg-panel px-3.5 py-2.5">
        <button
          onClick={copy}
          disabled={!ready || dropped}
          className="flex items-center gap-1.5 rounded-lg border border-line bg-ink/70 px-3 py-1.5 text-xs font-medium text-muted transition hover:text-fg disabled:opacity-40"
        >
          {copied ? <Check className="size-3.5 text-green" /> : <Copy className="size-3.5" />}
          {copied ? "Copied Suggestion" : "Copy GitHub Suggestion"}
        </button>
        <button
          onClick={onMerge}
          disabled={!canMerge}
          className="flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-green to-[#059669] px-3.5 py-1.5 text-xs font-semibold text-[#04120c] shadow-[0_0_20px_rgba(16,185,129,0.22)] transition hover:brightness-110 disabled:opacity-40 disabled:shadow-none"
        >
          <GitMerge className="size-3.5" />
          {merged ? "Patch committed" : held ? "Approve & Merge Patch" : "Commit Auto-Patch"}
        </button>
      </div>
    </section>
  );
}
