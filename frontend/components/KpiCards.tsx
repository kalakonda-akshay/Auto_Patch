import { Box, Bug, FilterX, Timer } from "lucide-react";

interface Props {
  confirmedExploits?: number;
  unconfirmedOrDropped?: number;
  verifiedPatches?: number;
  totalRuns?: number;
  demoMode?: boolean;
}

export default function KpiCards({
  confirmedExploits,
  unconfirmedOrDropped,
  verifiedPatches,
  totalRuns,
  demoMode = true,
}: Props) {
  const kpis = demoMode
    ? [
        {
          label: "Confirmed Exploits",
          value: "18",
          note: "100% PoC Verified (Demo)",
          icon: Bug,
          color: "text-red",
          ring: "border-red/25 bg-red/10",
          accent: "from-red/50",
        },
        {
          label: "False Positives Eliminated",
          value: "43",
          note: "Zero Noise Guarantee (Demo)",
          icon: FilterX,
          color: "text-green",
          ring: "border-green/25 bg-green/10",
          accent: "from-green/50",
        },
        {
          label: "Mean Time to Patch (MTTP)",
          value: "14.2s",
          note: "Docker Ephemeral Spin-up",
          icon: Timer,
          color: "text-cyan",
          ring: "border-cyan/25 bg-cyan/10",
          accent: "from-cyan/50",
        },
        {
          label: "Sandbox Isolation Health",
          value: "Active",
          note: "Network: internal=True | RAM: 256MB",
          icon: Box,
          color: "text-green",
          ring: "border-green/25 bg-green/10",
          accent: "from-green/50",
        },
      ]
    : [
        {
          label: "Confirmed Exploits",
          value: String(confirmedExploits ?? 0),
          note: `${verifiedPatches ?? 0} verified patches`,
          icon: Bug,
          color: "text-red",
          ring: "border-red/25 bg-red/10",
          accent: "from-red/50",
        },
        {
          label: "Unconfirmed Runs",
          value: String(unconfirmedOrDropped ?? 0),
          note: "Not proven safe",
          icon: FilterX,
          color: "text-amber",
          ring: "border-amber/25 bg-amber/10",
          accent: "from-amber/50",
        },
        {
          label: "Total Sandbox Runs",
          value: String(totalRuns ?? 0),
          note: "Live backend telemetry",
          icon: Timer,
          color: "text-cyan",
          ring: "border-cyan/25 bg-cyan/10",
          accent: "from-cyan/50",
        },
        {
          label: "Sandbox Isolation Health",
          value: "Active",
          note: "Network: internal=True | RAM: 256MB",
          icon: Box,
          color: "text-green",
          ring: "border-green/25 bg-green/10",
          accent: "from-green/50",
        },
      ];

  return (
    <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {kpis.map(({ label, value, note, icon: Icon, color, ring, accent }) => (
        <div
          key={label}
          className="relative overflow-hidden rounded-xl border border-line bg-panel/90 px-4 py-3.5 shadow-sm transition hover:border-line/90 hover:bg-raised/60"
        >
          <span
            aria-hidden="true"
            className={`pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r ${accent} via-transparent to-transparent`}
          />
          <dt className="flex items-center justify-between gap-2 text-xs font-medium text-muted">
            {label}
            <span className={`grid size-7 place-items-center rounded-lg border ${ring}`}>
              <Icon className={`size-3.5 shrink-0 ${color}`} />
            </span>
          </dt>
          <dd className="mt-2 text-2xl font-semibold tracking-tight text-fg tabular-nums">{value}</dd>
          <dd className="mt-1 font-mono text-[11px] text-faint">{note}</dd>
        </div>
      ))}
    </dl>
  );
}
