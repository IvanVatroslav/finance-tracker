---
name: code-graph
description: >-
  Use a local Graphify code graph to navigate a codebase by structure (callers,
  dependencies, impact, shortest path) instead of grepping or reading files
  blindly, to cut context cost. Use when exploring an unfamiliar or large
  codebase, tracing what calls/uses a symbol, or assessing the blast radius of a
  change. Builds fully local (no network, no LLM, no telemetry) so it is safe on
  private/company code.
---
# Code graph

Grepping and reading whole files to understand a codebase is expensive. A pre-built **structural graph**
lets the agent jump to relevant symbols and follow edges (calls, imports, dependencies). This skill wraps
**Graphify** (MIT) as the thin contract over the `tools/code-graph/code-graph-*` scripts that do the deterministic work:
testable, offline, no-LLM code; the agent adds only the grounded "why" (same split as [`visual-recap`](../visual-recap/SKILL.md)).

**Use when** exploring an unfamiliar or large codebase (start from the graph, not `grep`), tracing
callers/callees of a function or what imports a module, or assessing the blast radius of a change
(`affected`). *Not* for a two-file script: the graph earns its keep at scale.

## How

Paths below assume the skills repo is mounted at `good-vibes/`: the recommended submodule path;
substitute your checkout path otherwise. Install Graphify once, pinned; build; query or serve:

```sh
good-vibes/tools/code-graph/code-graph-setup.sh .   # installs both engines through uv (graphifyy==0.8.39, codebase-memory-mcp==0.11.0), then builds
good-vibes/tools/code-graph/code-graph.sh                          # build/refresh (code-only, safe) -> graphify-out/
graphify query "how does auth work" --budget 2000   # token-capped structural answer
graphify affected "Session"                         # reverse impact / blast radius
python -m graphify.serve graphify-out/graph.json    # MCP server (stdio)
```

Register the MCP server with any client; Claude Code: `claude mcp add code-graph -- python -m graphify.serve graphify-out/graph.json`;
Cursor (`.cursor/mcp.json`) / Codex: a stdio server running the same command; or `graphify install --platform claude`.
Keep the graph fresh with `graphify hook install` (incremental post-commit/post-checkout rebuild, SHA256-cached).

## Comprehension surfaces

The raw graph is *navigation*; these surfaces add *comprehension*. All read the normalized, engine-agnostic
**graph contract**, built as the **union of both engines** (`graphify-out/graph.union.json`): the most-complete deterministic facts.

**Human: interactive viewer** (one self-contained, offline HTML; file overview → per-file drill-in):

```sh
good-vibes/tools/code-graph/code-graph-view.sh [PATH] [--enrichment why.json] [--out view.html]
```

Union build → grounding gate (if `--enrichment`) → render; needs graphify *and* codebase-memory-mcp
(fails loud otherwise). Edges are deterministic structural relations only: fuzzy/embedding edges are dropped.
The HTML **embeds source**: treat it as **local-only**. In-IDE: the bundled extension (`good-vibes/bin/install-extension.sh`)
or `good-vibes/tools/code-graph/code-graph-serve.sh PATH` + Simple Browser. UI detail: [`references/viewer.md`](references/viewer.md).

**LLM: wikilinked vault**: `INDEX.md` + one page per community/module; **deterministic**
cross-community `[[links]]` from the real graph, each page carrying the grounded "why"; opens in Obsidian:

```sh
python3 good-vibes/tools/code-graph/code-graph-vault.py PATH/graphify-out/graph.union.json why.json VAULT_DIR
```

**Agent: ask the graph directly** (token-cheap, instead of loading the contract or grepping):

```sh
python3 good-vibes/tools/code-graph/code-graph-query.py PATH/graphify-out/graph.union.json <verb> ARGS
# verbs: callers S | callees S | neighbors S [--depth N] | path A B | where S (def site + doc) | find SUBSTRING
```

Dependency edges only (calls/references/inherits/imports: ownership excluded); an ambiguous name prints
its matches with `--id` to re-query. A map, not a proof: dynamic/reflective calls are invisible to any static
graph; confirm with tests. The raw Mermaid export (`graphify export callflow-html`) stays the deterministic, no-LLM artifact for CI.

## Authoring the enrichment (the AI "why")

The "why" is a thin layer **you (the agent)** write: never a Graphify LLM call (that egresses;
forbidden). It lives in `enrichment.json`:

```json
{ "summary": "one-paragraph architecture summary (optional)",
  "communities": { "8": "Request handler + BigQuery egress" },
  "nodes": { "main.py::collect::193": { "role": "HTTP entry point", "why": "1–3 sentences of intent" } },
  "edges": { "main.py::collect::193|main.py::verify_iap_jwt::64": "why this relationship matters" },
  "tours": [ { "name": "Request lifecycle", "story": "one line: what this walk shows",
    "steps": [ { "node": "main.py::collect::193", "note": "why this stop matters" } ] } ] }
```

A **tour** is a guided walkthrough the viewer plays stop-by-stop (focus + your note per step).
Author 1–3 for the flows a newcomer must see (entry → core → persistence); every `steps[].node`
must be a real node id: the gate rejects a tour naming anything else, and the render drops a
holed tour whole rather than playing a misleading walk.

A node's annotation may add **persona variants**: the same "why" retold for a specific reader:

```json
"personas": { "new-dev": "where to start reading and what runs first",
              "architect": "the invariant this node owns and what breaks if it moves" }
```

Only `new-dev` and `architect` exist (the gate refuses other keys, and empty variants).
Author a variant only where the base "why" genuinely reads differently per audience:
most nodes need none; the viewer's persona picker falls back to the base text.

Build the contract (`code-graph-view.sh PATH`, no `--enrichment`); read the node ids, labels, communities,
and edges plus the few source files they point to; describe **only** what exists in the contract: node keys
are `file::name::line`, edge keys `"source_id|target_id"`. The **grounding gate** (`tools/code-graph/code-graph-validate.py`,
deterministic, no AI) runs before render and **aborts loud** if any annotation references a node/edge/community
absent from the graph: a hallucinated relation cannot ship; everything you wrote renders labelled
"AI note: not verified". Keep `why` about **intent/rationale**, not a restatement of the code.

## Impact / blast radius: facts + AI leads + tests

`tools/code-graph/code-graph-blast.py` maps a diff to changed symbols and their unchanged callers: the deterministic
*effect* a diff alone can't show, feeding `code-audit` (Step 7) and `visual-recap` (affected-map +
Impact). No static graph is complete (dynamic calls are undecidable), so impact is **three tiers, never blended**:

1. **Facts: trust fully.** The deterministic call graph; for the most recall build the union of
   both engines (each finds calls the other misses):
   ```sh
   good-vibes/tools/code-graph/code-graph-union-build.sh <repo>     # -> <repo>/graphify-out/graph.union.json
   git diff <base> | python3 good-vibes/tools/code-graph/code-graph-blast.py graphify-out/graph.union.json --source-root . [--json]
   ```
   codebase-memory-mcp installs once; the binary from its [GitHub releases](https://github.com/DeusData/codebase-memory-mcp/releases)
   on PATH, or point `CMM_BIN` at it; the wrapper keeps each engine from indexing the other's output.
   With only graphify installed, run blast on the plain `graph.contract.json` (one engine, less recall).
2. **AI dynamic-call leads: check, never trust.** *You* (the in-session agent, no egress) propose the
   dynamic calls static analysis can't see as `[{caller,callee,file,line,why}]` via `--ai-edges`. Each is
   **grounded** (a cited line that doesn't resolve is dropped), shown **separately, labelled "not verified"**,
   and **additive**: a lead may say "also check Y", never "safe". Absence of leads is not evidence of safety.
3. **Tests: the only ground truth.** Every report ends with the direct test callers + "run the
   suite"; tests catch the dynamic breakage no graph can.

Blast findings (wide blast / untested ripple / cross-module / cycle) are **informational, never a
gate**; each changed file is **green** (graph current) or **amber** (changed since build). The
deterministic and AI tiers are never merged; the `slopcheck`/merge gates are untouched.

## Truthfulness + freshness

The facts layer is only trustworthy if it matches the source *and* is current. Two checks verify
that against reality (no engines, no AI):

```sh
python3 good-vibes/tools/code-graph/code-graph-selfaudit.py graphify-out/graph.union.json --source-root .
python3 good-vibes/tools/code-graph/code-graph-freshness.py graphify-out/graph.union.json --source-root .
```

- **self-audit** fails if any file node is a phantom, any symbol node's `file:line` doesn't resolve
  to a real definition, or a code file has no node (uncovered). Node granularity is **top-level
  definitions**: nested/inner functions are intentionally not nodes.
- **freshness** compares the contract's per-file sha map to disk and names the files **changed /
  deleted / new** since the build (`--warn` to downgrade the exit code). Finer than a commit check.

`test/code-graph/truthful.sh` gates both. The AI tiers have their own grounding gates
(`code-graph-validate.py` for enrichment, `--ai-edges` grounding in blast).

## Onboarding + quality evidence

`tools/code-graph/code-graph-rank.py` turns the graph into evidence for the code-quality skills: representative files
(ranked by centrality) for CODESTYLE to sample, and structural smells (god objects, dependency cycles, uncalled
symbols) for CODESTYLE's "anti-patterns observed" and `code-audit`. The `slopcheck` per-commit gate is **not** fed by this. Opt-in chain:

```sh
good-vibes/tools/code-graph/code-graph-onboard.sh [PATH]      # union -> ranked files + smells, for CODESTYLE
python3 good-vibes/tools/code-graph/code-graph-rank.py graphify-out/graph.union.json --json
```

## Safety: why it's company-safe

- **Code-only.** The wrappers run only `graphify update` (tree-sitter AST) and codebase-memory-mcp
  `index_repository`: local, no LLM, no network. Never run `graphify extract` (routes docs/images
  through an LLM) on company code.
- **No telemetry.** Graphify collects none; codebase-memory-mcp processes 100% locally (its
  MCP-server mode does a startup update-check: the `cli index` path the wrappers use does not).
- **Verified offline:** graphify builds under `--network none`; cmm re-indexed identically under a
  network-deny sandbox.
- **Any AI layer** (the "why", dynamic-call leads) is the **in-session agent**: no external call.

## Gotchas and related

- Use the graph to *navigate*, then read the few files it points to: a map, not a substitute for
  reading the code you're about to change (`coding-principles`, `verify-not-assume`).
- The full `graph.json` is larger than the source; the savings come at **query** time
  (`query --budget N` returns a token-capped slice), not from a smaller artifact.
- Shared evidence layer for other skills: `code-audit` + `visual-recap` get blast radius;
  `coding-principles` + `code-audit` get ranked files + structural smells.
- **The graph (and the viewer HTML) is only as current as its last build.** After code changes,
  rebuild: stale nodes read as fact but aren't (e.g. a symbol deleted by a refactor lingers with
  old line numbers). `code-graph-freshness.py` tells you when a rebuild is due; note that rebuilding
  the union does **not** regenerate `graph-view.html`: re-run `code-graph-view.sh` for the viewer.

Decision history is in this repo's ADRs (`decisions/`): 0001 stack, 0004 cross-tool delivery,
0014–0015 comprehension + in-IDE delivery, 0016–0017 review + CODESTYLE evidence, 0018–0021
engines/contract/trust, 0024 viewer level-of-detail, 0028 truthfulness gate.
