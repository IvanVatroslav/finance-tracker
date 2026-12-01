# Graph evidence

Details behind [`../SKILL.md`](../SKILL.md) (Graph evidence, Step 7). Both tools need a
[`code-graph`](../../code-graph/SKILL.md) contract. Every graph finding is a hint until you confirm
it in the code; once confirmed, it takes its normal tier.

## Blast radius of a diff (ADR 0016)

Diff reading is structurally blind to what *unchanged* code depends on the change.
`code-graph-blast.py` adds the deterministic **effect** dimension
([ADR 0016](../../../decisions/0016-graph-aware-review.md)). The command assumes the skills repo is
mounted at `good-vibes/`, the recommended submodule path; substitute your checkout path otherwise:

```sh
git diff <base> | python3 good-vibes/tools/code-graph/code-graph-blast.py \
  graphify-out/graph.contract.json --source-root .
```

It maps the diff to changed symbols and reports their unchanged callers (direct, plus a transitive
count), plus four findings:

- **wide blast radius**
- **untested ripple** (heuristic: test-to-code call edges, not coverage)
- **cross-module reach**
- **cycle touched**

These are informational (`[QUESTION]` / `[NIT]`) and never block: they direct attention to risky,
un-obvious paths, not the merge gate. Fold them into the Step 6 report under their tiers.

Each changed file is marked **green** (graph current, so the mapping is reliable) or **amber** (the
file changed since the graph build, so the mapping is approximate). Trust green; treat amber as a
hint. No graph: skip the step; the audit still stands.

The deterministic blast is a **map, not a proof**: no static graph catches dynamic calls. For the most
complete picture run it on a **union** contract (`code-graph-union.py` over both engines). The report
also carries grounded, clearly separate **AI dynamic-call leads** and the **tests to run**, the only
ground truth ([ADR 0020](../../../decisions/0020-trustworthy-call-graph.md)). Verify impact by running
those tests, not by trusting the list.

## Structural smells (ADR 0017)

Some smells are visible deterministically in the graph, not just by eyeballing. When a contract
exists, `good-vibes/tools/code-graph/code-graph-rank.py` surfaces them once:

- **God objects:** high-degree nodes (maps to *Large class/module*).
- **Dependency cycles:** import/call cycles, a design smell grep won't show.
- **Uncalled symbols:** nothing calls, references, or inherits them (a *Dead code* candidate). Confirm
  before deleting: entry points and dynamically-called code also surface here.

The same source feeds CODESTYLE's "anti-patterns observed"
([ADR 0017](../../../decisions/0017-graph-evidenced-codestyle.md)); here you *flag* them in review
context. One producer (the graph), two consumers, no double-report. This is evidence, not a verdict:
confirm each against the code before acting.
