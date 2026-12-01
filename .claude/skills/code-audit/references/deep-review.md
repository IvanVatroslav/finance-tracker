# Deep review: the checklist, the load question, the exclusions, the subagent briefs

The deep review mode of [`../SKILL.md`](../SKILL.md) in full. The diff audit's steps 1 to 5
run first; this adds correctness on top of them. Folded from Cursor's thermonuclear review
rubrics and DietrichGebert/ponytail's review skill (ADR 0096), calibrated against the
exclusion list of Anthropic's security review tool (ADR 0097).

## Read before you judge

- The diff, then the code it touches: every caller of a changed function, the functions it calls, its tests, the README.
- The real flow: where data comes in, what is stored, what goes out.
- A change breaks code it does not touch. A changed signature, return value or behavior means every caller is grepped before the first finding, and the grep is named in the report.
- The expected load, from the repo (README, deploy config): one person running a script, or many users and processes at once. Scale findings are judged against that, and the report says which load was assumed.

## The checklist, in order of consequence

1. **Bug.** Wrong result, crash, a missed edge case (empty, zero, one, the last item, rounding, time zones), a fix applied in one caller while the shared function stays broken.
2. **Broken caller.** A caller the change breaks, including one the diff never shows.
3. **Security.** Injection, weak randomness, a secret in code or logs, unchecked input from users, a missing auth check on a path that had one.
4. **Data loss.** Errors swallowed, writes in the wrong order, no transaction around related updates, a migration with no way back.
5. **Scale at the expected load.** Check-then-write races, the same work done by every process, memory or lists that only grow, a query per item, quadratic work on real input sizes, per-process state that must be shared.
6. **Missing test.** Risky new logic (a branch, a parser, money, security, a data write, a bug fix) with no test that fails when it breaks. One real test, not coverage.
7. **Developer-experience breakage.** A changed env var name, a moved secret, a remapped port, a script a developer must now run before the old workflow works again. A new optional way to run things is not breakage.
8. **Feature-flag leak.** Behavior meant to sit behind a flag or an internal check that is reachable without it.
9. **Speed.** A real slowdown on a real path is a finding; work repeated in a hot loop is a suggestion unless the software counts milliseconds.

## What is never a finding

The exclusion list. A reviewer who reports these loses the author's trust for the ones that
matter.

- Denial of service and rate limiting, unless the change removed a limit that existed.
- An open redirect with no sink that acts on it.
- A race with no reachable path at the expected load.
- Anything in test files, fixtures or documentation, except a test that asserts the mock (that is the test-quality standard, not this list).
- Intended breakage: the branch says it removes the feature, the flag or the safeguard, and the scope is constrained. Report it only when the author plausibly does not see the full effect, or the intent itself is the danger ("delete the database").
- A style preference the codebase already accepts.
- A library or framework choice already made.
- A claim you could have checked in the code you have and did not.

## The bet

A finding is reported when the reviewer would bet on it: the case is concrete, the path from
a real caller or input to the wrong result was traced, and the code was re-read to confirm
the caller exists, the value can really be empty, the branch is really unreachable. "Could
be", "consider", "might" are not findings. When the checklist produced nothing that clears
the bet, the report says so and names what was checked.

## Two subagents on a large diff

When the diff is too large to hold, deep review runs as two subagents against the same scoped
diff, each under a slice-contract (Gate 0): the intended slice, the files allowed, the tests
that must pass, the non-goals.

- **Correctness brief:** the checklist above, items 1 to 9, with the load stated. Returns findings with file and line, the case, and the grep or run that confirmed it.
- **Structure brief:** the smell taxonomy and the reframing question. Returns findings with file and line and, for a reframe, what disappears.

The lead merges: a finding both raised weighs more, a disagreement is settled by the lead
re-reading the code, and nothing a subagent said is passed through unread. One report, the
Step 6 shape, with the fifth part on every finding.
