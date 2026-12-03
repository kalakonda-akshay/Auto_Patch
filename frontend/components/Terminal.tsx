"use client";

import { motion } from "framer-motion";
import { Check, Copy, RotateCcw, Terminal as TerminalIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { TEXT } from "@/lib/tones";
import type { LogLine, LogTab } from "@/lib/types";

const TABS: { id: LogTab; label: string; active: string; badge: string }[] = [
  {
    id: "red",
    label: "Red-Team Attack Logs",
    active: "border-red text-red bg-red/5",
    badge: "bg-red/15 text-red",
  },
  {
    id: "blue",
    label: "Blue-Team Verification Logs",
    active: "border-green text-green bg-green/5",
    badge: "bg-green/15 text-green",
  },
];

interface Props {
  logs: LogLine[];
  running: boolean;
  onReplay: () => void;
}

export default function Terminal({ logs, running, onReplay }: Props) {
  const [tab, setTab] = useState<LogTab>("red");
  const [copied, setCopied] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const latest = logs.at(-1)?.tab ?? "red";
  const lines = logs.filter((l) => l.tab === tab);

  useEffect(() => {
    if (running) setTab(latest);
  }, [running, latest]);

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = running ? el.scrollHeight : 0;
  }, [logs.length, tab, running]);

  async function copyLogs() {
    const text = lines.map((l) => `[${l.time.slice(0, 8)}] ${l.text}`).join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard failures
    }
  }

  return (
    <section
      aria-label="Ephemeral Docker sandbox terminal"
      className="flex h-[32rem] min-w-0 flex-col overflow-hidden rounded-xl border border-line bg-[#050608] shadow-sm"
    >
      <div className="flex items-center justify-between gap-3 border-b border-line bg-panel px-3.5 py-2.5">
        <div className="flex items-center gap-2.5">
          <div className="flex items-center gap-1.5" aria-hidden="true">
            <span className="size-2.5 rounded-full bg-red/70" />
            <span className="size-2.5 rounded-full bg-amber/70" />
            <span className="size-2.5 rounded-full bg-green/70" />
          </div>
          <span className="flex items-center gap-1.5 font-mono text-xs font-medium text-muted">
            <TerminalIcon className="size-3.5 text-cyan" />
            autopatch-sandbox // internal=True
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={copyLogs}
            disabled={lines.length === 0}
            className="flex items-center gap-1.5 rounded-md border border-line bg-ink/70 px-2.5 py-1 text-xs text-muted transition hover:text-fg disabled:opacity-40"
          >
            {copied ? <Check className="size-3.5 text-green" /> : <Copy className="size-3.5" />}
            {copied ? "Copied" : "Copy"}
          </button>
          <button
            onClick={onReplay}
            disabled={running}
            className="flex items-center gap-1.5 rounded-md border border-line bg-ink/70 px-2.5 py-1 text-xs text-muted transition hover:border-cyan/50 hover:text-fg disabled:opacity-50"
          >
            <RotateCcw className={`size-3.5 ${running ? "animate-spin text-cyan" : ""}`} />
            Replay
          </button>
        </div>
      </div>

      <div role="tablist" className="flex border-b border-line bg-panel/70">
        {TABS.map((t) => {
          const count = logs.filter((l) => l.tab === t.id).length;
          return (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`flex flex-1 items-center justify-center gap-2 border-b-2 px-3 py-2.5 text-xs font-medium transition ${
                tab === t.id ? t.active : "border-transparent text-faint hover:text-fg"
              }`}
            >
              {t.label}
              <span className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] ${t.badge}`}>
                {count}
              </span>
            </button>
          );
        })}
      </div>

      <div ref={scroller} role="log" className="flex-1 overflow-y-auto p-3.5 font-mono text-xs leading-relaxed">
        {lines.map((l, idx) => (
          <motion.div
            key={`${idx}-${l.time}-${l.text}`}
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.16 }}
            className={`mb-1.5 flex gap-3 rounded px-2 py-1 ${
              l.text.startsWith("[!]")
                ? "border-l-2 border-red bg-red/10"
                : l.text.startsWith("[+]")
                  ? "border-l-2 border-green bg-green/10"
                  : ""
            }`}
          >
            <time className="shrink-0 text-faint select-none">{l.time.slice(0, 8)}</time>
            <span className={`min-w-0 break-words ${l.tone === "muted" ? "text-fg/80" : TEXT[l.tone]}`}>
              {l.text}
            </span>
          </motion.div>
        ))}
        {lines.length === 0 && (
          <p className="py-4 text-center text-faint">
            {tab === "blue"
              ? running
                ? "Waiting for a proven exploit..."
                : "No patch run. The attack did not succeed."
              : "Waiting for pipeline events..."}
          </p>
        )}
        {running && <span className="ml-2 inline-block h-3.5 w-2 animate-pulse bg-cyan" />}
      </div>
    </section>
  );
}
