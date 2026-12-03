import { motion } from "framer-motion";
import { Check, Circle, Loader2, Minus, X } from "lucide-react";
import { STAGES } from "@/lib/data";
import type { StageState } from "@/lib/types";

const STYLE: Record<StageState, { icon: typeof Check; node: string; text: string; label: string }> = {
  completed: {
    icon: Check,
    node: "border-green/70 bg-green/15 text-green shadow-[0_0_14px_rgba(16,185,129,0.2)]",
    text: "text-green",
    label: "Completed",
  },
  running: {
    icon: Loader2,
    node: "border-cyan bg-cyan/15 text-cyan shadow-[0_0_18px_rgba(6,182,212,0.45)]",
    text: "text-cyan",
    label: "Running",
  },
  failed: {
    icon: X,
    node: "border-red/70 bg-red/15 text-red shadow-[0_0_14px_rgba(239,68,68,0.25)]",
    text: "text-red",
    label: "Failed",
  },
  pending: {
    icon: Circle,
    node: "border-line bg-ink text-faint",
    text: "text-faint",
    label: "Pending",
  },
  skipped: {
    icon: Minus,
    node: "border-line bg-ink text-faint/60",
    text: "text-faint/70",
    label: "Skipped",
  },
};

interface Props {
  states: StageState[];
  dropped: boolean;
  held: boolean;
}

export default function Stepper({ states, dropped, held }: Props) {
  return (
    <ol
      aria-label="Pipeline stages"
      className="grid rounded-xl border border-line bg-panel/90 p-4 shadow-sm md:grid-cols-5 md:gap-2"
    >
      {STAGES.map((stage, i) => {
        const state = states[i];
        const s = STYLE[state];
        const Icon = s.icon;
        let label = s.label;
        if (state === "failed" && dropped) label = "Failed: not exploitable";
        if (state === "pending" && held && i === 4) label = "Pending review";
        return (
          <li
            key={stage.name}
            className="relative flex gap-3 pb-4 last:pb-0 md:block md:rounded-lg md:p-2 md:pb-2"
          >
            {i < STAGES.length - 1 && (
              <span className="absolute top-9 bottom-1 left-[13px] w-px overflow-hidden bg-line md:top-[22px] md:right-[-8px] md:bottom-auto md:left-11 md:h-[2px] md:w-auto">
                <motion.span
                  className="block size-full origin-top-left bg-gradient-to-r from-green to-cyan"
                  initial={false}
                  animate={{ opacity: state === "completed" ? 1 : 0 }}
                  transition={{ duration: 0.25 }}
                />
              </span>
            )}
            <div className="flex items-center gap-2">
              <span className={`relative grid size-7 shrink-0 place-items-center rounded-full border ${s.node}`}>
                <Icon className={`size-3.5 ${state === "running" ? "animate-spin" : ""}`} />
              </span>
              <span className="hidden font-mono text-[10px] text-faint md:inline">0{i + 1}</span>
            </div>
            <div className="md:mt-2.5">
              <div className="text-[13px] leading-tight font-semibold text-fg">{stage.name}</div>
              <div className="mt-0.5 text-xs text-faint">{stage.detail}</div>
              <div className={`mt-1.5 font-mono text-[11px] font-medium ${s.text}`}>{label}</div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
