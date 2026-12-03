# AutoPatch AI: dashboard frontend

Next.js (App Router), React, TypeScript, Tailwind CSS v4, Framer Motion, Lucide.

## Run

Needs Node 20.9 or newer.

```bash
npm install
npm run dev      # http://localhost:3000
```

Production: `npm run build && npm start`.

## Structure

| Path | Contents |
| --- | --- |
| `app/globals.css` | Design tokens (colours, fonts) |
| `components/` | Dashboard, TopNav, PrSidebar, Stepper, KpiCards, Terminal, DiffViewer |
| `lib/data.ts` | The 4 PR scenarios, logs and diffs |
| `lib/usePipeline.ts` | Simulation engine; stepper, status and logs derive from it |
| `lib/types.ts` | Data shapes a backend would need to return |

## What is simulated

This is a frontend only. There is no webhook, LLM, Docker sandbox or GitHub call.
Logs, KPI numbers, authors, commit hashes and merge actions are sample data.
"Copy GitHub Suggestion" does copy to your clipboard. State resets on reload.

## Connecting a backend

1. Replace `PULL_REQUESTS` in `lib/data.ts` with your API response.
2. Replace the timer in `lib/usePipeline.ts` with a WebSocket or SSE stream.
   Send an explicit status field per event; the demo infers it from log text.
3. Point `merge()` in `components/Dashboard.tsx` at your commit endpoint.

## Design notes

- Colour has one meaning each: red = attack, green = verified, cyan = running, amber = analysis or needs review.
- PR #131 is held for review. Approving it runs the verification stage first and commits only if that passes.
- The merge toast appears immediately for already-verified patches. With a real backend, show it only after the commit succeeds.
