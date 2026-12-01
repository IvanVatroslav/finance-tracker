#!/usr/bin/env python3
"""Record the handover's verdict on one skill for this session, beside the skill-log hook's
calls, so `good-vibes skills report` learns from every handover (ADR 0089 lets it live here).

  review-skill.py SKILL helped|no-help|missed "one-line reason"

helped: it fired and made the work better. no-help: it fired but did not fit or did not help.
missed: it should have fired and did not. Local only: one JSON line in the machine state dir
($XDG_STATE_HOME/good-vibes/skill-invocations.jsonl), never in a repo.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

VERDICTS = ("helped", "no-help", "missed")


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "good-vibes"


def main(argv):
    if len(argv) != 3 or argv[1] not in VERDICTS:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    skill, verdict, note = argv
    line = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "skill": skill,
            "repo": Path.cwd().name, "review": verdict, "note": note.strip()}
    state_dir().mkdir(parents=True, exist_ok=True)
    with (state_dir() / "skill-invocations.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(line, sort_keys=True) + "\n")
    print(f"recorded: {skill} {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
