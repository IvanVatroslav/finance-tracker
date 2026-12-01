# Viewer UI reference

What the interactive viewer (`code-graph-view.sh`) actually shows. The commands, contract paths,
and trust rules live in [`../SKILL.md`](../SKILL.md); this file is the UI detail.

## Levels: overview → drill-in → flat

To stay legible on large repos the viewer **opens on a file overview**: one node per source file,
edges = aggregated cross-file calls, and **clicking a file drills into just that file's symbols**,
so layout never runs over the whole graph. **"flat"** shows every symbol at once (best on small
graphs); **"overview"** returns.

## Clicking around

- **Click a symbol** to isolate it and see its real code plus the call line behind each edge
  (exact where the engine provides it).
- **Click a file** to open a **side panel**: its symbols, no-caller count, and the files it
  calls / is called from.
- An **"AI notes" toggle** hides every AI-written word, leaving the pure deterministic graph.
- Each node/edge has an **"open ↗"** link that jumps to that `file:line` in your editor. Which
  editor is baked in at render time by **`CODE_GRAPH_EDITOR`**: `vscode` (default), `cursor`, or
  `jetbrains`; no in-viewer control (ADR 0033/0041). `vscode`/`cursor` use the `vscode://` /
  `cursor://` scheme; `jetbrains` fires a loopback GET to the IDE's built-in web server
  (`localhost:63342`, no plugin). In the VSCode/Cursor extension the webview host opens files and
  takes precedence. An unknown value fails the render loud.

## Uncalled symbols (dead-code candidates)

Symbols nothing calls/references get a **dashed amber border** + a sidebar "⚠ no caller" note:
candidates to *verify*, not a verdict. Each gets a **grounded heuristic reason** (a dispatch-table
entry, callback arg, export, trap, case branch, citing the line), splitting them into **explained**
vs **to-verify**; the overview flags amber only files that hold *to-verify* symbols. The
**"⚠ unused" button** is level-aware: on the overview it lists the hotspot files and the
explained/verify split; in a drilled file it isolates that file's no-caller symbols with each reason.

If the enrichment supplies dynamic-call **leads** for an uncalled symbol, its panel also lists them
under **"possible dynamic callers · not verified"**: each with `file:line` and the AI's reason.
Only leads whose cited line resolves are shown (grounded at build; hallucinated ones dropped, ADR
0020); they're AI content, so the **AI-notes toggle** hides them, and they never change the
deterministic no-caller verdict.

## Default view and toggles

The graph defaults to a clean dependency view:

- **Files render as labelled slate slabs**: a file is unmistakable.
- Ownership edges (file/class *contains* a symbol) hide behind a **"containment"** toggle.
- Disconnected nodes (docs/config/orphans with no code relationship) hide behind an
  **"isolated"** toggle.

## Edge trust made visible

Edges are **deterministic structural relations only**: fuzzy/embedding edges (similarity,
co-change) are dropped so nothing fuzzy masquerades as a fact. Each edge records **which engine(s)
found it**: one both engines find is **corroborated** (rendered stronger, a "✓ both engines" note
on click, and a ✓✓ in a symbol's relation list); a single-engine edge is still a fact, just less
reinforced: the union's trust signal made visible. Every node carries a **kind**.

## Viewing inside Cursor/VSCode

Two ways:

1. **Bundled extension**: install once with `good-vibes/bin/install-extension.sh`, then
   **"Code Graph: Show Viewer"**; clicking a node opens its **real file in an editor pane** beside
   the graph (one reused tab).
2. **No-extension fallback**: `good-vibes/tools/code-graph/code-graph-serve.sh PATH` builds + serves on
   `127.0.0.1`; paste the printed URL into the built-in **Simple Browser**
   (`Simple Browser: Show`) and a clicked node shows its code **inline**. Use the `127.0.0.1` URL
   it prints, not `localhost`: Simple Browser may resolve `localhost` to IPv6 and refuse.

The HTML **embeds source**, so treat it as a **local-only** artifact.
