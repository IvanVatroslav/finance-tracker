---
name: session-handover
description: >-
  Snapshot the current session into a handover doc so a fresh session can resume
  with zero ambiguity. Use when the context-canary warns of degradation, before
  a long pause, or when handing work to another session/agent/person. Keeps the
  dead ends too (what was tried and failed), so a future session doesn't repeat
  them.
---
# Session handover

When context is degrading (the [`context-canary`](../context-canary/SKILL.md) warned) or you're
handing work off, write a handover **while you're still coherent**: don't wait for the cliff
edge, because that's exactly when a cold summary is least reliable. See
[ADR 0002](../../decisions/0002-canary-and-handover.md). Work spanning several sessions
appends one dated handover per session to the same file, so the record of what was tried
builds up.

## Write it

Create (or append to) `HANDOVER-<task>-YYYY-MM-DD.md` in the repo's working-notes archive:
commonly `.dev/archive/`, typically gitignored; follow the repo's convention:

```markdown
## Handover: <task>, 2026-06-14

**State:** branch X at commit Y; build/tests Z.
**Done:** the concrete things completed this session.
**Tried, didn't work:** the dead ends and why, so the next session doesn't repeat them.
**Next:** the exact next step(s).
**Open questions / blockers:** …
**Key files:** the paths the next session needs first.
```

One screen, skimmable: facts, not narrative.

## Archive the transcript

Then run the script beside this skill, from the repo root:

```sh
bash <this skill's dir>/scripts/archive-transcript.sh      # e.g. .claude/skills/session-handover/
```

It copies the session's Claude Code transcript into `.dev/archive/` as `session-<date>-<id>.jsonl`
plus a readable `.md`, local only. The handover is the summary; the transcript is the full
record behind it. With no Claude Code transcript (Codex), it says where the rollouts are.

## Review the skills

Then judge this session's skills, one line each, with the other script beside this skill:

```sh
python3 <this skill's dir>/scripts/review-skill.py SKILL helped|no-help|missed "one-line reason"
```

`helped`: it fired and made the work better. `no-help`: it fired but did not fit or did not help.
`missed`: it should have fired and did not (name the moment). Only skills that fired or should
have. The verdicts land beside the skill log, local only, and `good-vibes skills report` counts them.

## Then hand over a kickstart message, in the chat

After the file is written, end your reply with the **first message for the new session**:
one fenced block the user pastes as-is. It goes in the chat, never in the handover file. The
file is the record, which `session-rehydrate.sh` injects on its own; the kickstart is the
disposable instruction that points at it, and a copy inside the file would be delivered twice.

The kickstart names, in this order:
1. **Where:** the directory to open and the branch to be on.
2. **Read first:** the handover file's path, then the one or two key files.
3. **Do next:** the single next step, as an instruction.
4. **Hold:** the constraints the new session must keep, such as "don't push", "the owner signs, not you", or a permission that was refused.

```text
Continue the <task> work. Open <dir>, branch <branch>.
Read <handover path> first, then <key file>.
Next: <the one next step>.
Hold: <constraint>; <constraint>.
```

Keep it under ten lines. The handover file carries the detail; the kickstart only has to get
the new session to read it and start in the right place.

## Resume

Start a fresh session and seed it with the handover:

```sh
claude --resume                 # pick up the most recent session, or
# in any new session / tool: "read .dev/archive/HANDOVER-<…>.md and continue"
```

A `SessionStart` hook (`session-rehydrate.sh`) auto-injects the latest **fresh** handover
(Claude-first; mtime-gated, so a stale one never leaks). A `PreCompact` hook
(`precompact-snapshot.sh`) writes a deterministic fallback snapshot if you didn't hand over in
time. `claude --resume` stays the manual path.

## Why agent-authored, not the hook

A `PreCompact` hook can snapshot *facts* (git state, paths), but it cannot run the LLM: only
you can write the *semantic* handover. That's also why the canary nudges you to do it **early**,
not at the compaction cliff.

## Related

- [`context-canary`](../context-canary/SKILL.md): the trigger that tells you when to hand over.
