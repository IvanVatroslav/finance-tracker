#!/usr/bin/env bash
# archive-transcript.sh: copy this repo's newest Claude Code session transcript beside the
# handover, as raw jsonl plus a readable markdown rendering. Local only, nothing transmitted.
# Took over the `good-vibes export-session` verb (owner, 2026-09-26: the handover archives it).
#
# Usage:
#   bash <skill dir>/scripts/archive-transcript.sh [--out DIR]
#
# Defaults:
#   --out .dev/archive
#
# Examples:
#   bash .claude/skills/session-handover/scripts/archive-transcript.sh

set -euo pipefail

out_dir=".dev/archive"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out)
      [[ $# -ge 2 ]] || { echo "Error: --out requires a value" >&2; exit 1; }
      out_dir="$2"; shift 2 ;;
    -h | --help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Error: unknown argument: $1" >&2; exit 1 ;;
  esac
done

# Claude Code names a project's store after the native cwd with every character outside
# [A-Za-z0-9] turned into '-' (C:\Users\me\repo -> C--Users-me-repo, verified 2026-09-26);
# Git Bash's /c/Users/... form would miss it.
native_cwd=$(pwd -W 2>/dev/null || pwd)
store="$HOME/.claude/projects/$(printf '%s' "$native_cwd" | sed 's/[^A-Za-z0-9]/-/g')"
newest=$(ls -t "$store"/*.jsonl 2>/dev/null | head -n 1 || true)
[[ -n "$newest" ]] || { echo "Error: no Claude Code transcripts at $store: Codex keeps its rollouts under ~/.codex/sessions (copy by hand)" >&2; exit 1; }

mkdir -p "$out_dir"
session_id=$(basename "$newest" .jsonl)
base="$out_dir/session-$(date +%F)-${session_id:0:8}"
cp "$newest" "$base.jsonl"
python3 - "$base.jsonl" "$base.md" <<'PY'
import json
import sys

source, destination = sys.argv[1], sys.argv[2]


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(part.get("text", "") for part in content
                         if isinstance(part, dict) and part.get("type") == "text")
    return ""


lines = ["# Session transcript", ""]
with open(source, encoding="utf-8", errors="replace") as handle:
    for raw in handle:
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError:
            continue
        message = entry.get("message") or {}
        role = message.get("role")
        if role not in ("user", "assistant"):
            continue
        text = text_of(message.get("content")).strip()
        if not text:
            continue
        lines.extend([f"## {role}", "", text, ""])
with open(destination, "w", encoding="utf-8") as handle:
    handle.write("\n".join(lines))
PY
echo "archived: $base.jsonl + $base.md (local only, nothing transmitted)"
