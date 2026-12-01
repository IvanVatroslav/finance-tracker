---
name: code-audit
description: >-
  Review code, a diff, or tests before they ship. Use when the user asks for a
  code review, audit, smell check, refactor opportunities, or a code-quality
  assessment; asks for a deep, thermonuclear or pre-merge review that hunts
  bugs, broken callers, security holes, data loss and scale problems; asks
  whether code is over-engineered and what to delete or simplify; asks to audit
  a branch, review a PR, or do a final pass before merging ("is this ready?");
  or when writing or reviewing tests, judging whether a suite is worth trusting,
  or asking why coverage is high but bugs still ship. Provides a diff-first
  protocol with a Gate 0 authorization check against a slice-contract, a
  three-tier smell taxonomy (Critical / Serious / Moderate), a deep-review mode
  with a concrete-case rule and an exclusion list against over-reporting, a
  delete-list mode, the real-test vs slop-test standard, and one report format.
---
# Code audit

What to look for in code, a diff, or tests, how confident to be, and how to report it. Language- and framework-agnostic. The rules live in `coding-principles`: write to them there, detect violations here.

Five modes share one taxonomy and one report: **diff audit** (a branch or PR, the diff-first protocol; only here is the diff the scope), **deep review** (the diff audit plus correctness: bugs, broken callers, security, data loss, scale; asked for by name, or before a merge), **codebase audit** (the file, module, or codebase you were asked about), **delete-list** (subtractive, either scope), and **tests** (writing, reviewing, judging a suite).

## When to use (and when not)

- Asked for a code review, audit, refactor pass, smell check, or quality assessment; to audit a branch, review a PR, or check what's about to ship.
- Asked for a deep, thermonuclear or pre-merge review, or whether a change is safe: the deep review below, on top of the diff audit.
- Before opening or approving a PR you wrote (Pre-PR self-audit), before approving someone else's, before declaring a feature "done".
- On "is this ready?", "anything to fix before merge?", "does this look ok?".
- When a file feels hard to read: run the audit and name what's wrong.
- Writing tests for new code; reviewing tests in a diff (new tests are fully in scope); judging whether a suite is worth trusting; coverage is high but bugs still ship (the tests probably don't assert).

Not for formatting or whitespace alone: see Out of scope.

## Hard rules

1. **The diff is the scope** (diff audit). Pre-existing code outside it is out, even if it has problems: the PR is about what's about to ship.
2. **New code is not exempt.** "Only audit the diff" means don't audit untouched code; every smell, consistency, and naming rule applies to new code. Two new files duplicating each other is still duplication.
3. **The diff has to be legible.** A change the reviewer can't hold in their head fails regardless of correctness: review is the gate, and an unreviewable diff can't pass it. Size, scope creep ("while I was here..."), and mixing a refactor with a behavior change all attack legibility. Keep the diff small, single-purpose, and in-style; if it has grown past that, split it before review rather than make the reviewer absorb it. The size flags are the symptom; this is the principle.
4. **Others' code: report. Your own branch: fix before push.** On someone else's code, report and never auto-refactor: the author decides, and you refactor only on explicit approval. A delete-list is listed, never applied.
5. **A smell is a hypothesis:** a starting point for discussion, not a verdict.

## Defer to CODESTYLE.md

In a pre-existing codebase, `coding-principles` records the user's per-anti-pattern decisions in `CODESTYLE.md` at the repo root. Read it before reporting findings.

- A smell recorded as **match** (the user chose consistency over the rule): do not flag it. The decision is made.
- A smell recorded as **break** (the user chose to fix it going forward): flag occurrences as usual.
- A smell **undecided** or absent from `CODESTYLE.md`: flag it once, pointing to the precedence section in `coding-principles`. One occurrence is enough for the user to decide.
- No `CODESTYLE.md` yet: audit normally.

## Diff-first protocol

### Step 1: find the base branch

```bash
git remote show origin | grep 'HEAD branch'        # usually main or master
git branch -a | grep -E 'main|master|develop'      # confirm which exists locally
```

The base is what the branch diverged from, typically `main`; auditing `main` before tagging a release, it is the previous release tag.

### Step 2: get the changed file list

```bash
git diff <base> --name-only
git diff <base> --stat                              # quick size/shape overview
```

Note the file count and total churn (see When the diff is too big).

### Step 3: get the actual diff

```bash
git diff <base>                                      # full diff
git diff <base> -- path/to/specific/file             # one file at a time, for large PRs
git log <base>..HEAD --oneline                       # what commits are in scope
```

For PRs on GitHub: `gh pr diff <number>` or `gh pr view <number> --json files`.

### Gate 0: authorization (orchestrated/delegated work only, runs before Step 4)

When the change was produced against a frozen **slice-contract**, authorization runs *before* the quality audit: a diff can look locally clean while quietly moving the feature boundary, so check the boundary first. (No slice-contract, a normal hand-written PR: skip to Step 4.)

A slice-contract is written before work is delegated to a subagent: the **intended slice** in one sentence, the **allowed files/functions**, what **must not change**, the **tests that must pass**, and the **non-goals**. A worker that needs anything outside it stops and returns for a new contract; it never widens the lane itself.

Compare the **actual changed surface** against the contract's **allowed files/functions**:

- Any file/function outside the allowed list → **authorization fails.** Flag it and stop; do not run the quality audit until it's resolved by splitting the change or widening the contract; and widening is the human's call, not the agent's.
- **Hard-stop categories** trip the gate even for a one-line change: auth, billing, DB schema, shared types, global state, routing, public API contracts. Separate explicit approval, never an in-passing edit.

Emit the **focused receipt** (5 fields) plus the `authorized:` verdict line as the gate's output, six lines in total:

```
intended slice:  <one sentence>
allowed files:   <from the contract>
actual files:    <from git diff --name-only>
behavior +/−:    <added / removed>
rollback:        <how to undo>
authorized:      yes | no (<out-of-slice items if no>)
```

Only on `authorized: yes` proceed to the quality gate (Steps 4–6).

### Step 4: audit only the `+` lines

Only additions are audited. Removed lines (`-`) are gone; context lines (no prefix) are pre-existing code. Neither is your problem.

Check the diff against its claims, the PR description and the commit messages: a behavior change neither mentions is a finding.

### Step 5: cross-check new code against itself

- Compare every new file against every other new file. Same logic, shape, or imports: duplication to flag; both being new makes neither innocent.
- Compare a new file against the rest of the codebase only for a reinvented wheel: does it re-implement something that exists?
- Compare every new function against the others added in the PR. The same signature with slight variation often means data clumps or a missing abstraction.
- Ask the reframing question of every meaningful change: is there a restructuring that makes whole branches, modes or layers disappear, rather than moving them? Such a finding reads `reframe: <what disappears>`. Working code that left the codebase messier is a finding, not a pass (ADR 0096).

### Deep review

The diff audit, plus correctness. Read the diff, then the code it touches: every caller of a changed function, what it calls, its tests. A changed signature, return value or behavior means grepping every caller before the first finding. Then look for, in this order: bugs and missed edge cases (empty, zero, the last item, rounding, time zones); callers the change breaks; security (injection, weak randomness, secrets, unchecked input from users); data loss (swallowed errors, writes in the wrong order, no transaction); scale at the load the repo expects (check-then-write races, lists that only grow, a query per item, per-process state that must be shared); risky new logic with no test that fails when it breaks; developer-experience breakage (an env var, a port, a script a developer must now run); a feature-flag leak. Say which load you assumed.

Four rules keep it honest (ADR 0096, ADR 0097):

- **No case, no finding.** Every finding names the input or situation and the wrong result it produces.
- **Never report unfinished research.** A claim you could check in the code you have is checked before it is written; "if the backend handles it" is not a finding when the backend is in front of you.
- **Intended breakage is not a finding** when the branch's stated intent is that breakage and its scope is constrained. Report it only when the author plausibly does not see the full effect.
- **Bet on it or leave it out.** A finding is reported when the reviewer would bet on it, and the exclusion list in [`references/deep-review.md`](references/deep-review.md) names what is never a finding. Over-reporting is the failure mode: a reviewer who cries high loses the author.

On a large diff, deep review may run as two subagents, correctness and structure, each under a slice-contract (Gate 0) against the same scoped diff, then one merged report: overlapping findings weigh more, disagreements are settled by the lead. The checklist in full, the load question and the subagent briefs: [`references/deep-review.md`](references/deep-review.md).

### Scope: audit vs ignore

| In scope (audit it) | Out of scope (ignore it) |
|---|---|
| Every `+` line in the diff | Every line without a `+` prefix |
| New files added in the PR | Pre-existing files not touched |
| Cross-file consistency *between new code* | Cross-file consistency between new and old code (the old code wins, match it) |
| Whether new code reinvents existing utilities | Whether existing utilities have a better design |
| Comments in new code | Comments in pre-existing code |
| Test coverage for new behavior | Test coverage of pre-existing behavior |
| Whether the PR description and commit messages match the diff | Whether previous PRs had good descriptions |

New code matching a pre-existing pattern is consistency, not a smell (arrow functions everywhere, arrow functions in the new file). Where styles are mixed, new code matches the dominant pattern; old code is not converted in this diff.

### When the diff is too big

Over 50 files or 2000 lines, the PR does too much and the audit will miss things however careful you are. Say so:

```
PR is 87 files / 3400 lines. Too large for high-confidence audit.
Recommend splitting into:
  - <area 1> changes (~40% of churn)
  - <area 2> changes (~35%)
  - leftover refactor/cleanup
Audited what's tractable below, but expect blind spots.
```

Then audit what is tractable and state your coverage.

## Smell taxonomy

A smell is a surface symptom of a deeper design issue. Each smell has exactly one tier:

| Tier | Meaning | Smells |
|---|---|---|
| Critical | never allow to ship | Duplicate code, Dead code, Long function, Long parameter list, Primitive obsession, Reinvented wheel |
| Serious | avoid unless justified | Feature envy, Data clumps, Middle man, Improper names, Comments explaining what, Empty/swallowed catches, Mutable module-level or global state, Redundant dependency, Scattered special case, Leaked layer |
| Moderate | case-by-case judgement | Large class/module, Speculative generality, Temporary field, Message chains, Repeated type checks, Boolean parameter, Inconsistent style |

Symptoms, detection heuristics, and fixes for every row are in [`references/smells.md`](references/smells.md). The heuristics that work across audits: grep for repeated literals and shapes; read names cold; count parameters (4+); count abstraction layers; watch boolean parameters, repeated `null` checks on one value, and comments.

## Slop, and the test underneath every smell

A smell is the symptom; **slop is the root:** content made to satisfy a pattern rather than a need (a comment because functions have comments, a test because code has tests, an abstraction because the shape looked configurable). Provenance is irrelevant: correct, minimal, idiomatic AI code is not slop. Two tests sort it:

- **The delete test.** What breaks if you remove this? Nothing breaks and nothing reads less clearly: slop. A real test fails, a real why-comment's absence hurts, or an abstraction has 2+ callers: not slop.
- **Confidence minus grounding.** `timeout = 3000` is slop if it's a guess; it's fine beside `// upstream SLA 2.5s + 500ms margin`. Same code, opposite verdict: slop is *ungrounded* generation. This is the review-time face of `verify-not-assume`.

**AI-characteristic smells.** Hunt these on top of the taxonomy because an agent wrote the code: defensive bloat (try/catch and null checks where nothing can fail), tests that assert the mock instead of behavior (Test quality below), scope-creep diffs ("while I was here..."), plausible-but-wrong APIs (a method that doesn't exist or moved versions), and magic numbers with no provenance. Plausibility disarms review: the most dangerous AI code is the code that looks most professional, so weight these above what their individual severity suggests.

## Test quality

Every test must answer **"what bug would make this fail?"** If you can't name one, it's coverage-shaped decoration: a test earns its place by being able to fail for a real, nameable reason. A slop test is written to satisfy "code should have tests", not to catch a regression; if deleting it loses no coverage of real behavior, delete it. In a diff audit, a new test that asserts the mock is a finding.

A bad test fails in one of two opposite directions; most AI test slop is the first:

- **Tests nothing** (too weak: passes even when the code is wrong): asserts the mock, tautology, weak assertion, no assertion, tests the framework.
- **Tests the wrong thing** (too coupled: fails when the code is still correct): over-specified internals, snapshot-everything, flaky by construction.

Symptoms and fixes: [`references/test-anti-patterns.md`](references/test-anti-patterns.md). A test worth having:

- **Tests the contract, not the implementation:** observable behavior (return value, emitted event, persisted state, error raised). It survives any refactor that preserves behavior and fails any change that breaks it.
- **Tests the boundaries, where bugs live:** empty, null, zero, one, max, off-by-one, the error path, the duplicate, the malformed input. Happy-path-only is half a test.
- **One behavior per test,** Arrange, Act, Assert, and a name that states it: `returns 404 when the user is missing`, not `test getUser 2`.
- **Mocks only at real boundaries** (network, clock, filesystem, external services); never the thing under test or your own pure logic.
- **Asserts that failures surface,** never that an error was silently swallowed (`coding-principles`, Fail loud).

**The mutation check.** Break the covered code (flip a condition, return a wrong constant, delete a line) and run the test. Red: a real test. Green: it asserts nothing real; fix or delete it. A test you've never watched fail is a claim you haven't verified.

**Don't over-call slop.** A one-line `expect(slugify("A B")).toBe("a-b")` pins real behavior and is a good test. The target is tests that *can't fail for a real reason*, not tests that are merely short.

## Reporting findings (Step 6)

For each finding: **identify** the smell and tier; **locate** it (file and line range; in a diff audit, the diff line, marked `(new)`); **explain** the symptom in one sentence; **propose** a minimal fix; and say **if skipped** what happens, in one sentence, so the reader can rank without re-reading the code. Plain words: the reader may never have seen this code. Told "just describe, don't propose fixes"? Do that.

| Tag | Meaning |
|---|---|
| `[CRITICAL]` | never allow to ship; blocks the merge |
| `[SERIOUS]` | avoid unless justified |
| `[MODERATE]` | case-by-case judgement |
| `[QUESTION]` | unsure whether it is a smell or a stylistic choice; never invent a tier |
| `[NIT]` | informational, never blocking |

Group by tier, sort by file and line within a tier, and keep every finding actionable. AI-characteristic smells weigh above their tier (Slop above).

```
[CRITICAL] Broken caller - src/jobs/close_day.ts:40 (unchanged) calls billDay(date) renamed in this diff
The rename in src/billing/day.ts:12 (new) left this caller on the old name; the nightly job throws at import.
Fix: rename the call, and add the job to the test that imports the module.
If skipped: the first nightly run after deploy crashes before billing anything.

[CRITICAL] Duplicate code - src/auth/login.ts:42-58 (new) and src/auth/refresh.ts:31-47 (new)
Both new files duplicate the token-validation block.
Fix: extract validateAccessToken(token) to a shared module before merge.
If skipped: the next token rule lands in one copy and not the other.

[CRITICAL] Long parameter list - src/api/createUser.ts:12 (new)
createUser() takes 7 positional arguments.
Fix: introduce a CreateUserRequest type.

[QUESTION] Naming - src/utils/helpers.ts (new)
The new file is named "helpers": what specifically lives here? Suggest renaming to e.g. "dateFormatters" or "responseValidators" once you know.

[NIT] Test name - test/api/createUser.test.ts:40 (new)
it("works") doesn't state the behavior it pins.
Fix: name it "returns 409 when the email is taken".
```

End with one closing line, by mode:

- **Codebase audit:** one sentence on the overall shape ("Mostly clean; one critical duplicate to extract before merge."), or say explicitly that there is nothing to flag.
- **Diff audit and deep review:** the count, `2 critical, 1 question, 1 nit. Critical findings block merge.`; with nothing to flag, `Diff is 4 files, 87 lines added, 12 removed. Clean: no findings.`; when the code works but left the codebase messier, say so in that line: `Works. Messier: one reframe finding above.`
- **Delete-list:** `net: -<N> lines possible.`, or `Lean already. Ship.`

## Delete-list mode

When the ask is **subtractive** ("what can I delete", "is this over-engineered", "what should I cut", "simplify this", "trim it"), drop the tiered report. The best outcome is the shortest diff that still works: same detection as the taxonomy, one line per removable finding.

| Tag | The smell it comes from | Replacement |
|---|---|---|
| `delete:` | dead code, unused flexibility, a speculative feature with no caller | nothing |
| `stdlib:` | reinvented wheel | name the stdlib/framework function |
| `native:` | redundant dependency: a dependency doing what the platform already does | name the native feature |
| `yagni:` | speculative generality: an abstraction, config, or layer with one user | inline it until a second user exists |
| `shrink:` | duplicate or verbose code: same logic, fewer lines | the shorter form |

Format: `<file>:L<line>: <tag> <what>. <replacement>.` End with `net: -<N> lines possible.`, the only number that matters. Nothing to cut: `Lean already. Ship.` and stop.

**List, never apply:** the author cuts. Over-engineering only: a correctness, security, or performance problem is never a cut (those are deep-review findings). And never list as deletable the smallest real test that pins the behavior and passes the mutation check: that floor is signal, not bloat.

## Graph evidence (Step 7, optional)

Diff reading is blind to unchanged code that depends on the change, and grep can't see dependency cycles. When a [`code-graph`](../code-graph/SKILL.md) contract exists, `code-graph-blast.py` adds the blast radius of a diff ([ADR 0016](../../decisions/0016-graph-aware-review.md)) and `code-graph-rank.py` surfaces structural smells ([ADR 0017](../../decisions/0017-graph-evidenced-codestyle.md)). Commands, the four blast findings, and the green/amber reliability marks are in [`references/graph-evidence.md`](references/graph-evidence.md).

Graph findings are hints until confirmed in the code: fold them into the Step 6 report as `[QUESTION]` or `[NIT]`. Once confirmed (an uncalled symbol really is dead, not an entry point or a dynamic call), a finding takes its normal tier. The graph is a map, not a proof: verify impact by running the tests it lists ([ADR 0020](../../decisions/0020-trustworthy-call-graph.md)). No graph: skip this step; the audit still stands.

## Pre-PR self-audit

Before opening a PR:

1. `git diff <base> --stat`: does the size match what you set out to do?
2. `git diff <base>`: read every `+` line. Catch the obvious before review.
3. Run the smell audit and the test checks above on your diff.
4. `git log <base>..HEAD --oneline`: does the commit history read sensibly? (`commit-discipline`)
5. **Run** the build, the tests, and the linter, and observe the exit code of a fresh run *now*, not a green from earlier in the session.
6. Fix every finding and failure before push: this is your branch.
7. PR description: 1-2 sentences saying what the change does and why. No bullet-point essay.

## Out of scope

- Formatting and whitespace alone: the linter's and formatter's job. Smells are about design and intent.
- Personal style preferences the codebase already accepts (where braces go, single vs double quotes).
- Performance micro-optimization without a measured problem. Premature optimization is not a smell; speculative generality usually is.
- Library and framework choices already made. Flag a problem with the choice if relevant; the swap itself is a separate conversation, not an audit finding.
- Correctness in a plain diff or codebase audit: it belongs to the deep review, asked for by name, so the smell audit stays cheap.

## Related

- `coding-principles`: the rules each smell maps to; its dependency injection makes clock, network, and randomness mockable; Fail loud lists the acceptable error handlers.
- `verify-not-assume`: the shared root of three checks. Confidence minus grounding is its review-time face, Reinvented wheel its pillar 2 ("exhaust existing capabilities before writing custom code"), and the mutation check and fresh pre-PR run are "see it yourself".
- `code-graph` (Step 7), `commit-discipline` (good history), `visual-recap` (presents these findings for review).
