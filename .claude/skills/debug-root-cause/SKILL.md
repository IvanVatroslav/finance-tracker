---
name: debug-root-cause
description: >-
  Find the cause of a failure before touching code: read the whole error,
  reproduce it, trace the bad value to its source, write one hypothesis as 'X
  because Y', test one variable, fix at the source with a failing test first.
  Use when a test fails, a bug report arrives, or something works on one machine
  and not another. Stops after two fixes that share a premise and puts the
  architecture question to the human.
---
# Debug: root cause first

A fix at the symptom hides the cause and comes back under another name. This skill is the
order of work from the first error line to the verified fix, synthesized from Superpowers'
`systematic-debugging` (MIT), ponytail's caller rule (already in `coding-principles`) and
pstack's `attack-the-premise`; the reasons are in
[ADR 0097](../../decisions/0097-second-batch-borrowed.md). No gate: this is judgment.

## When

A test fails, a bug report arrives, a pipeline breaks, something works here and not there.
Not for a feature request dressed as a bug, and not instead of `code-audit` on a diff.

## 1. Root cause first

- **Read the whole error.** Every line of the trace, the file, the line number, the code.
  The exact solution is often in the message that was skipped.
- **Reproduce it.** The exact command, run now, with its output in the notes. No
  reproduction: gather data (logs, inputs, the environment), never guess.
- **What changed.** The diff since it last worked, dependencies, config, environment.
- **Multi-component systems.** Log what enters and leaves each boundary, run once, find
  where it breaks, then look only there.
- **Trace the bad value backward** to where it is born. The fix goes at the source; a
  coercion, a default or a guard at the symptom is a second bug.

## 2. Pattern

Find a working example of the same thing in this codebase, or the reference
implementation. Read it completely. List every difference, however small; "that can't
matter" is a hypothesis, not a finding.

## 3. One hypothesis

Written, in the notes, as "X because Y". Specific: a name and a line, not an area. Test
one variable with the smallest change that can confirm or refute it. Refuted: write a new
hypothesis; never stack a second fix on the first. Not knowing is written as "I don't
understand X", and the next step is to find out, not to try something.

## 4. Fix

1. A failing test that reproduces the cause (`code-audit`'s real-test standard: it asserts
   the outcome, not the mock), before the fix.
2. Every caller of the function is grepped before the first edit; shared code is fixed
   once, in the shared place (`coding-principles`).
3. One fix for the cause, no "while I'm here".
4. A fresh run: the new test passes, nothing else broke, the original symptom is gone
   (`verify-not-assume`, pillar 3). "I made the change" is not "the bug is fixed".

## 5. The stop

Two fixes that share a premise have failed the same check: the premise is wrong, not the
fixes. Name it, question it, and put the architecture question to the human before a third
attempt (`agent-behavior`: a fork with shared state or an irreversible change is theirs).
A third fix on the same premise is the one this skill exists to prevent.

## Red flags

"Quick fix for now", "just try X and see", "it's probably X", several changes then the
tests, "I don't fully understand but this might work", a list of fixes before any trace.
Each one means: back to step 1.

## No root cause

A failure still environmental, timing-dependent or external after steps 1 to 3 gets three
things: what was investigated, explicit handling (a bounded retry, a timeout, a named
error), and enough logging to find it next time. Most "no root cause" is an unfinished step 1.

## Related

`coding-principles` (fail loud, fix the shared code once, no silent fallbacks),
`code-audit` (the failing test that is worth trusting), `verify-not-assume` (run it, read
it, don't reason about it), `agent-behavior` (the stop is an ask, not a decision).
