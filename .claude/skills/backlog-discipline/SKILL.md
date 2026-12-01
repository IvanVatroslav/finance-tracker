---
name: backlog-discipline
description: >-
  Capture ideas, follow-ups, and "while we're here" items without sidetracking
  the current task. Maintain a backlog file with open items at the top and a
  separate section (or file) for shipped items. Prevents both task creep and
  "I'll remember it" promises that never get tracked.
---
# Backlog discipline

Ideas surface during work. Bugs noticed. Refactor opportunities seen. Things you'd improve "while you're there". If you act on every one, you blow the scope of the current task. If you ignore them, they're lost.

The fix is a backlog: capture the idea, keep working on the current task. The backlog is a sketch of future work, lightly organised, with done items migrated out so the open section stays scannable.

## When to invoke

- An idea surfaces mid-task that's out of scope for now.
- You finish a task and want to capture follow-ups.
- You're planning the next session's work.
- You're reviewing the backlog to prune or re-prioritise.

## Where the backlog lives

Common conventions (paths use a working-notes directory: commonly `.dev/`, typically gitignored; follow the repo's convention):

- `.dev/BACKLOG.md` (open items).
- `.dev/BACKLOG-shipped.md` (or a "Shipped" section at the bottom of the same file) for done items.
- `docs/BACKLOG.md` if the team-wide backlog lives in the public docs tree.

If the repo has an established location, use it. If not, default to `.dev/BACKLOG.md` and ask if it should live elsewhere or be shared with the team.

## What goes in the backlog

| Goes in backlog | Doesn't go in backlog |
|---|---|
| Feature ideas not yet scoped | Approved features being built right now (those are tickets/issues, not backlog) |
| Bugs noticed but out of current scope | The current task's work items (in the diary or PR description) |
| Refactor opportunities you'd do "while you're there" but the PR is already big | Tiny one-line cleanups you can do inside the current PR without expanding scope |
| Library/tool evaluations to consider later | Already-decided tool choices (those are ADRs) |
| Open questions that don't block the current work | Open questions blocking the current task (those go in the diary's "Open questions") |
| "We should think about X someday" items | Things you'd never realistically do: say no, don't pretend by parking |

## Capture > implement (the core rule)

When an out-of-scope idea surfaces:

1. **Pause** for 30 seconds.
2. **Write it** in the backlog. One line is fine.
3. **Return** to the current task.

Do *not* expand the current PR to include it. Do *not* keep it in your head. Do *not* mention it once in chat and hope it sticks. Write it down, then forget it.

When you notice something wrong outside the current scope there are three moves, and only one is right:

- **Silently fix it** → scope creep; the reviewer can no longer separate your task from your opinion. Wrong.
- **Silently ignore it** → you saw a real problem and said nothing. Also wrong.
- **File it** → flag it, capture it, move on. If it's real it becomes its own backlog line / ticket / branch / PR. Right.

The test for "fix it inline now" versus "file it for later" is narrow: **is it part of *this* logical change?** A typo in the function you're already editing: fix it. A bug in a neighbouring module you happened to notice: file it. "Reversible and small" is not the green light; "part of this change" is.

This is the same scope-protection rule as in [`agent-behavior`](../agent-behavior/SKILL.md) ("Stay on scope"): the backlog is where ideas safely live without contaminating the current change.

## Structure of the backlog

A simple structure that scales:

```markdown
# Backlog

## Open

### High
- ☐ Add login throttling (3-strike lockout). Linked to security audit finding #2.
- ☐ Migrate the analytics module off the legacy queue library.

### Medium
- ☐ Refactor the user-onboarding pages to use the shared form components.
- ☐ Add structured logging to the billing service.

### Low / "Someday"
- ☐ Investigate whether we can drop the polyfill bundle.
- ☐ Look at adopting `<new tool>` once it stabilises.

## Open questions

- Should we standardise on one HTTP client across services? (Currently mix of `fetch` and `axios`.)
- Is the email-delivery delay an SES config issue or a code issue?
```

Items are one line if possible. Linked to ADRs / issues / PRs where useful.

## Migrating done items

When you ship a backlog item, **move it** to the shipped section (or shipped file):

```markdown
## Shipped

### 2026-05
- ☑ Added login throttling (PR #234). Closed security audit finding #2.

### 2026-04
- ☑ Migrated analytics to the new queue (PRs #198, #201).
```

This keeps the "Open" section short and scannable, AND preserves the history of what's been delivered: useful for retrospectives, demos, and "what did we ship this quarter?" conversations.

Two viable patterns:

- **Shipped section in same file**: simpler. The open section is at the top; the shipped section is at the bottom.
- **Separate `BACKLOG-shipped.md`**: cleaner when the shipped history grows long. Both files commit together.

Either works: pick one per repo and stick to it.

## Shortcut ledger

A deliberate shortcut in code carries `shortcut: <the limit>, <when to upgrade>` on its line
(`coding-principles`, Comments). Grooming harvests them so "later" never becomes "never":

1. `git grep -n 'shortcut:'`, comment lines only (skip prose that merely mentions the convention).
2. One backlog row per marker: `<file>:<line>: <what was simplified>. ceiling: <the limit>. upgrade: <the trigger>.`
3. A marker that names no upgrade trigger gets a `no-trigger` tag: those are the ones that rot.
4. Close with `<N> markers, <M> with no trigger.`

A marker that names its limit is a decision, not a review finding, unless the expected load
already crosses it (`code-audit`). The ledger reads and reports; the code changes when the
trigger fires.

## Periodic grooming

Once in a while (every few weeks, or at milestone boundaries):

1. **Prune** items that are no longer relevant: circumstances change.
2. **Re-prioritise**: what was "medium" three months ago may be "high" now (or vice versa).
3. **Promote** mature items that are ready to become tickets / issues / actual work.
4. **Merge** duplicates: the same idea sometimes accretes multiple entries.

Backlog grooming is a small recurring chore, not a big project. Aim for "scannable in 30 seconds" on the open section.

## Anti-patterns

| Anti-pattern | Why it's bad | Fix |
|---|---|---|
| Backlog used as a TODO list for active work | Mixes "queued ideas" with "in-flight tasks"; both lose their shape. | Use a tracker / issue for active work; backlog is for not-yet-active. |
| Backlog with no shipped section | Open section grows unboundedly; people stop scanning it. | Migrate done items every time you ship one. |
| Items written so vaguely future-you can't act on them ("improve the API") | Useless; gets pruned by frustration in 3 months. | Be concrete: what specifically? linked to where? |
| Backlog as a graveyard | Items pile up forever; nobody trusts the file. | Prune ruthlessly. If you wouldn't pick it up given two months free, delete it. |
| Hidden backlog (only one person knows about it) | Defeats the point. | At minimum, commit it to the repo. Ideally, point at it from the README. |

## When to escalate to a real tracker

The backlog is a sketch. When an item is approved, scoped, and going to be built, it becomes a ticket / issue / PR: out of the backlog, into the work pipeline. Mark it as "promoted to issue #N" or just move it to shipped once the PR lands.

Backlog and tracker are not duplicates of each other: they're at different points in the lifecycle.

## Related skills

- `agent-behavior`: "Stay on scope". The backlog is the safe destination for ideas that are out of the current scope.
- `session-handover`: the handover captures what happened, dead ends included; backlog captures what's next.
- `commit-discipline`: backlog updates are `docs:` commits; one commit per logical change to the backlog is fine.
- `docs-and-decisions`: when a backlog item is actually a decision waiting to be made, promote it to a proposed ADR.
