---
name: visual-recap
description: >-
  Render a grounded, reviewer-ready presentation of a branch or PR as one
  self-contained HTML you can send for review: verdict, a short walkthrough,
  severity-tagged findings, and per-file collapsible real diffs (important
  expanded, noise collapsed). The presentation stage of the PR-review flow:
  code-audit produces the findings, visual-recap grounds them against the real
  diff and renders. A no-LLM Markdown floor works in any tool. Local only, no
  network or telemetry; safe on private/company code.
---
# Visual recap

Visual-recap is the **presentation stage of the PR-review flow**
([ADR 0010](../../decisions/0010-visual-recap-presentation.md)):
[`code-audit`](../code-audit/SKILL.md) does the *reviewing*; visual-recap takes that
review, grounds it against the real `git diff`, and renders one self-contained HTML (verdict,
walkthrough, findings, and per-file collapsible diffs) that you send for review. Reviewing and
presenting are separate jobs.

It also keeps a **Markdown floor**: a no-dependency, no-LLM "what changed" summary (status, per-file
table, Mermaid map) for any tool or CI. Composed from local FOSS, no egress
([ADR 0008](../../decisions/0008-visual-recap.md)); cross-tool delivery per
[ADR 0004](../../decisions/0004-tool-agnostic-delivery.md).

## Skill vs script

This **skill** is instructions; the work is done by a **script** it drives:
`good-vibes/tools/visual-recap/visual-recap.sh` (plus the Node HTML tier in `tools/visual-recap/visual-recap-tier/`). The split is
deliberate (ADR 0004): the deterministic work (diff, graph, render) is testable, offline, no-LLM
**code**; this `SKILL.md` is the thin contract that tells the agent *when* and *how* to run it, plus
the AI judgment (review findings, the "why") layered on top. You run the script; the skill is what
makes the agent reach for it. Every capability here follows this pattern: e.g.
[`code-graph`](../code-graph/SKILL.md) is one `SKILL.md` over a dozen `tools/code-graph/code-graph-*` scripts.

## When to use

- Presenting a branch/PR for review and you want comprehension up front, not a raw diff.
- End of a session, to see the day's work as one grounded shape.
- *Not* for a small or obvious change: it's overhead there.

## Floor (Markdown, no LLM, any tool)

Paths below assume the skills repo is mounted at `good-vibes/`: the recommended submodule path;
substitute your checkout path otherwise.

Needs no dependencies; defaults to the working branch vs its fork point, prints to stdout:

```sh
good-vibes/tools/visual-recap/visual-recap.sh                                  # floor to stdout
good-vibes/tools/visual-recap/visual-recap.sh --session --summary "Add X"      # recap this work session
good-vibes/tools/visual-recap/visual-recap.sh --base main --out recap.md
```

`--session` picks the base automatically: the newest commit before an 8-hour window (override with
`VISUAL_RECAP_SESSION_HOURS`); it can't be combined with `--base`.

If a code-graph has been built for the repo (`graphify-out/graph.union.json`), the floor adds an
**Impact** section: the change's blast radius (changed symbols → who depends on them, with green/amber
per-file staleness and informational findings) from `code-graph-blast.py`. With `--format html`/`both`
the recap also **embeds an interactive impact graph panel** (changed symbols amber + their depth-1
neighbours): click a node to jump to that file's diff. It's a sandboxed `<iframe srcdoc>`, so
vis-network's `unsafe-eval` is confined to the frame and the recap's CSP stays strict
([ADR 0022](../../decisions/0022-graph-native-pr-recap.md)). A standalone full-UI viewer
(`<out>.impact.html`) is also written and linked. Optional: no graph, no panel
([ADR 0016](../../decisions/0016-graph-aware-review.md)).

## Presentation (HTML): the review flow

The HTML tier is **AI-driven and grounded**. Three steps:

1. **Review.** Run [`code-audit`](../code-audit/SKILL.md): read the diff, the changed
   files *in context*, the commits, the session handovers, and the relevant ADRs. This produces the findings.
2. **Structure**: write the review as one JSON object:
   ```jsonc
   { "title", "pr_url", "verdict", "verdict_level": "ok|warn|block", "summary",
     "walkthrough": [{ "heading", "detail" }],
     "files":    [{ "path", "description", "importance": "important|noise", "role": "code|doc|context" }],
     "findings": [{ "severity": "critical|serious|moderate|question|nit", "title", "detail", "ref": "path:line", "fix": "concrete suggested fix" }],
     "evidence":     [{ "command", "note" }],
     "alternatives": [{ "option", "why_rejected" }],
     "flow": "mermaid change-flow, copied verbatim from the governing contract",
     "edges":    [{ "from", "to", "label" }] }
   ```
   Write it like a peer review, not a summary:
   - **`title` is the H1; `pr_url` links back to the PR** ([ADR 0011](../../decisions/0011-visual-recap-headline.md)).
     Give a human-readable `title` (e.g. `PR #40, chore: untrack notes scratch doc`); the renderer uses
     it as the headline and falls back to the commit range only when it is absent. The range always
     shows as a small provenance sub-line. Set `pr_url` (an `http(s)` URL) and it renders as a "View PR"
     link beside the range. (`--title` / `--pr-url` on the CLI override these.)
   - **Verdict + summary: concrete.** `verdict` is a clear recommendation (Approve / Approve with
     caveats / Request changes / Block): it renders labeled "Reviewer verdict". `summary` states the
     real bottom line and the actual risk, never filler like "solid". Use `verdict_level: warn` when
     something gates the merge. `findings` come from the code-audit pass and render under that label.
   - **Account for removed code.** Deletions surface automatically (git marks them `removed` and the
     renderer expands them): your walkthrough must say *what* was removed and whether anything was lost.
   - **`role`:** `code` is the review focus; `doc`/`context` (ADRs, READMEs) is rationale, rendered
     muted and collapsed: don't mark docs `important`.
   - **Every finding carries a `fix`** (concrete and actionable). visual-recap presents it; it never
     applies it: resolving stays the author's job (ADR 0010, present-only).
   - **`evidence` is executed, not quoted** ([ADR 0058](../../decisions/0058-recap-executed-evidence.md)):
     declare the commands that prove the change (the test suite, a smoke, an exercised flow);
     `visual-recap.sh` **runs them at render time** and embeds the real exit code + output: a
     failing command renders a loud red FAIL, so run them yourself before rendering. Each run is
     bounded by `EVIDENCE_TIMEOUT` (default 900s). Rendering a review object you did **not**
     author? Pass `--skip-evidence-exec`: never execute a foreign object's commands.
   - **`alternatives` and `flow` come from the governing contract** (its `## Alternatives` and
     `## Flow` sections, or the ticket): copy the one-line alternatives and the change-coloured
     mermaid verbatim so the reviewer sees the rationale and the picture: contracts are local and
     personal ([ADR 0043](../../decisions/0043-local-contracts.md)), the recap is how they travel.
     The renderer never reads `contracts/` itself.
   - **Stay lean: a recap is a skim surface.** Budgets (renderer warns past them, never
     truncates): `summary` ≤ 2 sentences; `walkthrough` ≤ 3 cards of ≤ 60 words;
     `files[].description` ≤ 10 words; alternatives one line each. Verbosity is a defect
     (`agent-behavior`, Write short); detail the reviewer might want lives in the diffs and
     findings, not in more prose.
   - Severities reuse code-audit's tiers. `edges` draws the "files affected" map; omit it and
     the diagram (and its bundle) are skipped.
3. **Render**: pass it with the real range. Install deps once
   (`npm install --prefix good-vibes/tools/visual-recap/visual-recap-tier`):
   ```sh
   good-vibes/tools/visual-recap/visual-recap.sh --base main --format html \
     --out .dev/recaps/pr-recap.html --review review.json --pr-url https://github.com/org/repo/pull/40
   ```
   **Write to a durable, gitignored dir: not `/tmp`.** `/tmp` is cleared and the recap is lost;
   default `--out` to a subdirectory of the repo's working-notes directory (commonly `.dev/`,
   typically gitignored; follow the repo's convention), e.g. `.dev/recaps/`, and **ensure it is
   gitignored** (it is not by default), so recaps survive without being committed.

The renderer pulls the **real diff** itself and emits: verdict → walkthrough → affected-map →
findings → per-file collapsibles, each holding that file's actual highlighted diff (important
expanded, noise collapsed).

**View it inside Cursor/VSCode** (no external browser): `good-vibes/tools/serve-html.sh <recap.html>`
serves it on `127.0.0.1` → paste the printed URL into the built-in **Simple Browser**
(`Simple Browser: Show`). Use the `127.0.0.1` URL, not `localhost` (Simple Browser may resolve
`localhost` to IPv6 and refuse).

### Authoring conventions

One renderer, one authoring style: the renderer is identical across PRs, so consistency is entirely
in how you write the object. Pin these so recaps match across a batch and across sessions:

- **`files[].description` is the ≤10-word what-changed skim line** (*this file: did X*, e.g.
  "adds retry with backoff to the upload path": [ADR 0058](../../decisions/0058-recap-executed-evidence.md);
  the file's *kind* stays in `role`). Analysis (counts, risks, trade-offs) belongs in
  `walkthrough`/`findings`, never here. The renderer warns on stderr when a description runs long.
- **Walkthrough headings: a fixed default, topic headings only when warranted.** Default to
  `What changed` / `Why it's correct` / `Risks & ADR alignment`; reach for a topic-specific heading
  only when a change genuinely needs one. Don't invent a fresh heading scheme per PR.
- **Populate `edges` only for a real multi-file dependency or lineage** worth a graph (a module that
  feeds another; a migration touching a model and its consumers). For an independent or single-file
  change, leave `edges: []`: the affected-map is skipped, and a trivial graph is noise.
- **Ground `edges` in the code-graph when one exists** ([ADR 0016](../../decisions/0016-graph-aware-review.md)):
  `git diff <base> | python3 good-vibes/tools/code-graph/code-graph-blast.py graphify-out/graph.contract.json
  --source-root . --json` returns a file-level affected map as `edges` (the deterministic *facts*
  side) plus a blast radius and informational findings: fold those into `findings` as the **Impact**
  of the change. Without a graph, `edges` stays your agent-inferred map (the meaning side).

### Grounding (enforced)

Facts are git's, meaning is yours, and the renderer refuses to mix them up:

- The diff, file list, and counts come from `git`: you can't alter them.
- Every `files[].path` and every `findings[].ref` **must be a real changed file**, or the render
  **errors**. No invented files or locations.
- Each file's real diff sits in its collapsible, so every claim is checkable on the page.

## CI: floor recap on every PR

`.github/workflows/visual-recap.yml` posts the floor recap as a **sticky PR comment** (GitHub renders
the Mermaid map inline). It checks out full history, runs a pinned, checksum-verified gitleaks that
**blocks** the comment if the diff carries a secret, then comments via the built-in `gh` CLI: no
third-party action, only `pull-requests: write`. Consumers copy the workflow into their own repo.

## Safety: why it's company-safe

- **Local only.** Reads `git diff` on your machine; no network or telemetry. The floor uses no LLM;
  the HTML review content comes from the in-session agent (no external LLM call).
- **Secret-scan.** With [gitleaks](https://github.com/gitleaks/gitleaks) (MIT) on PATH the diff is
  scanned: the floor (paths/counts only) warns; the HTML tier (which embeds raw diff lines) masks each
  detected secret as «REDACTED». Without gitleaks the HTML tier **fails closed** unless you pass
  `--allow-unscanned-html`.
- **Fail-loud.** An empty diff, a bad ref, or a review that names a file outside the diff is an error
  with a non-zero exit, never a blank or ungrounded report.
- **Egress-gated.** `tools/visual-recap/visual-recap-tier/egress-check.sh` renders the HTML inside a `--network none`
  container and asserts no remote-load directive. CI runs it on any tier change.

## Related

- [`code-audit`](../code-audit/SKILL.md) **produces the review** this presents (the
  upstream stage of the flow).
- [`code-graph`](../code-graph/SKILL.md): real dependency/affected edges for the map + the blast
  radius/Impact ([ADR 0016](../../decisions/0016-graph-aware-review.md); an optional `edges` source).
- [`session-handover`](../session-handover/SKILL.md): agent *resumption*, not review presentation.
- [`coding-principles`](../coding-principles/SKILL.md), [`verify-not-assume`](../verify-not-assume/SKILL.md): the
  grounding guards are these rules applied.
