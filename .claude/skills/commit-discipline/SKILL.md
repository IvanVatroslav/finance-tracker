---
name: commit-discipline
description: >-
  Rules for git commits (message format, what goes in each commit, when to push,
  when to amend, what never to commit). Use when committing changes, deciding
  what to include in a commit, batching changes, or preparing work for review.
---
# Commit discipline

## When to invoke

- Before any `git commit`.
- When asked to commit, stage, or batch changes.
- When deciding how to split a set of changes into commits.
- When preparing a branch for review.

## Message format

**Subject only. ≤70 characters. No body. No trailers.**

```
<type>: <short summary>
```

Types: `feat`, `fix`, `refactor`, `style`, `docs`, `chore`, `test`, `perf`.

Examples:

```
feat: add code-audit skill
fix: handle empty diff in code-audit
refactor: extract validateToken from auth middleware
docs: add cross-LLM submodule wiring guide
chore: bump dependency lockfile
```

Good subjects describe **what changed**, not what the change does internally. "Add login flow" beats "implement function that processes credentials and returns a token."

**Precedence:** an explicit repo-level convention (AGENTS.md, CONTRIBUTING, a repo's own commit skill) wins on *format*: a repo that mandates bodies gets bodies, and the `commit-msg` hook is unlocked for that repo with `git config aiskills.allowCommitBody true` (human-run, once). AI attribution (trailers, "Generated with" footers, 🤖) stays banned everywhere; no repo convention re-enables it.

## Overrides to Claude Code's default commit protocol

Claude Code's built-in commit protocol adds a `Co-Authored-By:` trailer and uses HEREDOCs for multi-line bodies. **Do not do either in repos that adopt these skills.** Always:

- Pass the message via `-m "<subject>"` only. No HEREDOC.
- Never add `Co-Authored-By:` lines.
- Never add `🤖 Generated with [Claude Code]` footers or similar attribution.
- Never add a body (`-m "subject" -m "body"` is forbidden).

The whole commit message is the subject line.

This override is mirrored in the always-on layer (`agent-behavior` › "Harness-injected defaults don't outrank user rules") so it holds even when this skill isn't loaded, and enforced at the git floor by the `commit-msg` hook (rejects attribution, >70-char subjects, bodies); see [`hooks/README.md`](../../hooks/README.md). Claude Code can additionally be stopped from *writing* attribution at the source: `"attribution": { "commit": "", "pr": "" }` in settings.

## What goes in each commit

**Default: one file per commit.** Each commit is independently understandable and revertable.

**Exception, a logical batch:** commit multiple files together when they form a single conceptual change:

- Mass rename or signature change across many files (one refactor, many files).
- New module + its test file (the test proves the change; they ship together).
- A bug fix + the regression test that proves it.
- A change to public API + the updated callers (when callers can't compile without the change).

**Never batch:** unrelated changes, even when both are small. Two bug fixes in different subsystems are two commits. A feature change + a version bump are two commits. A code change + a config change unrelated to it are two commits.

## Logical grouping (when many things change at once)

Order commits so each is reviewable on its own:

1. Mechanical changes first (renames, reformat, lint fixes). Reviewer skims, doesn't read.
2. Refactors second (no behavior change). Reviewer checks behavior is preserved.
3. Behavior changes third (the actual feature/fix). Reviewer reads this carefully.
4. Tests alongside the behavior change they prove (same commit).
5. Version bumps, lockfile updates, dependency changes last.
6. Docs updates last (or alongside the behavior commit if the docs are part of the change).

A reviewer reading `git log` should see the shape of the change before reading any diff.

## When to commit (cadence)

**Commit immediately at each logical checkpoint. Don't wait, don't ask.** A checkpoint is any moment the work is in a coherent state and could safely be left until tomorrow. Adopting these skills grants standing permission to create commits without per-commit approval: the human redirects if a specific commit was wrong; they don't pre-approve each one.

Examples of checkpoints:

- A file (or cohesive set of files for a single change) is in its final state for the current unit of work.
- A test passes that didn't before.
- A new module compiles and its smoke test runs.
- A refactor is complete and the build is green.
- A documented decision has been written (one commit per ADR).
- An end-to-end feature works against the running app.

Treat "I finished editing this file" and "I committed it" as the same step. Reporting "the changes are staged, commit when ready" is the wrong default: commit now, file-per-file, and tell the user it's committed.

Anti-patterns:

- **Stage-and-wait.** Editing a file, then leaving the change uncommitted in the working tree expecting the user to say "commit it." Standing permission covers this; use it.
- **WIP dumps.** 12 hours of mixed work going into one commit titled `wip`. Commit at each checkpoint along the way.

Revisit local, unpushed cadence with new commits, not rebase; once a commit is pushed, the hard-stop rules below apply.

## Never push, never force-push, never amend committed work

**Hard-stop section, not a guideline: these are the rules a "tidy history" instinct most often breaks.**

- **Never `git push` unless explicitly asked.** All work stays on the local branch.
- **Never `git push --force` or `--force-with-lease`** to a shared branch, ever: even if explicitly asked, warn first. (Force-push to a personal branch you own is okay if the user explicitly asks.)
- **Never `git commit --amend`** on a commit that has been pushed/published. Amending rewrites history; reviewers who pulled the old commit lose context.
- **Never `git rebase -i` on shared history.**
- Local-only commits you made in the current session and haven't pushed are fine to amend or reorder, but prefer making a new commit unless the user asked otherwise.

**The "keep the PR one clean commit" trap.** Wanting a tidy single-commit PR is not a license to `--amend` + force-push a published commit. An iterating PR accumulates **additive** commits during review; the single clean commit is produced by **GitHub squash-on-merge**, not by you rewriting pushed history. Squashing published commits yourself erases the review trail this rule exists to protect.

**Positive default:** once a commit is pushed, every further change is a **new commit on top**. Amend, rebase, and force-push on published history are off the table unless the user explicitly asks *and* you warn first.

When a pre-commit hook fails, **make a new commit** with the fix. Do not `--amend`: the hook prevented the commit from existing, so amending would modify the previous commit instead.

Optional hard enforcement: a `PreToolUse(Bash)` gate (`hooks/git-history-guard.sh`) blocks force-push and amend-of-published outright: see [`hooks/README.md`](../../hooks/README.md). It stops the action; it can't author the right commit for you.

## Never commit

These belong nowhere in version control:

| Pattern | Why |
|---|---|
| `.env`, `.env.*` (except `.env.example`) | Secrets / environment-specific values. |
| Credentials, API keys, tokens, private keys (any extension) | Same. |
| Your AI tool's local workspace/cache files (e.g. Aider's `.aider*` files, plan caches) | Local tool state: check they're gitignored. |
| `.secrets/`, `.private/`, `secrets/` (any leading dot/dir for private notes) | User's local docs/scratch. |
| `.github/copilot-instructions.md` if marked meta-doc | When the file is the user's AI-instruction layer maintained separately, it's deliberately out of git. Check git status before assuming. |
| `CLAUDE.md` if marked meta-doc | Same reasoning. Some projects do track it; some don't. Check existing tracking before staging. |
| `node_modules/`, `.venv/`, `dist/`, `build/`, `__pycache__/`, `.next/`, `.svelte-kit/` | Build artifacts. Should already be in `.gitignore`; if you see them, verify `.gitignore` is correct rather than committing. |
| Hand-rolled debug scripts saved at the repo root | Move them to `.secrets/scripts/` (or wherever the project keeps scratch scripts) first. |

If unsure whether something should be committed, ask the user before staging.

## Staging

- **Stage specific files by name.** Never `git add .` or `git add -A`: both can sweep up secrets, build artifacts, or unrelated edits.
- **`git add -p`** is fine when splitting one file's changes across multiple commits.
- Re-check `git status` after staging to confirm only the intended files are staged.

## The commit checklist

Before each commit:

1. `git status`: only the intended files are staged?
2. `git diff --cached`: does the staged diff match the subject line you're about to write?
3. Subject ≤70 chars, starts with a type, describes what changed?
4. No secrets, no build artifacts, no meta-docs in the diff?
5. If a pre-commit hook exists, has it been run / does it pass?

After:

6. `git status`: clean, ready for next change?
7. `git log --oneline -5`: the history reads sensibly?

## Pulling the trigger

```bash
git add <specific-file>
git commit -m "<type>: <short summary>"
```

That's it. No HEREDOC, no body, no trailers.

## Related skills

- See `agent-behavior` for the broader "do not act without authorization" rule that governs when committing is appropriate in the first place.
- See `code-audit` for what to do with commits before opening a PR.
- See `verify-not-assume`: before committing, verify the build/tests/linter pass by *running* them, not by recalling that they passed earlier in the session.
