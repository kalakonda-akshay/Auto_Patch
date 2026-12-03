import type { Tone } from "./types";

export const TEXT: Record<Tone, string> = {
  red: "text-red",
  green: "text-green",
  cyan: "text-cyan",
  amber: "text-amber",
  muted: "text-muted",
};

export const CHIP: Record<Tone, string> = {
  red: "text-red border-red/40 bg-red/10",
  green: "text-green border-green/40 bg-green/10",
  cyan: "text-cyan border-cyan/40 bg-cyan/10",
  amber: "text-amber border-amber/40 bg-amber/10",
  muted: "text-muted border-line bg-raised",
};
