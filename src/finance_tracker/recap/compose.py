"""The recap prompts and the one model call per recap (SPEC D5, D6: the model gets the
aggregates JSON, never a raw transaction). Prompts carry prompt_version on line 1."""

from __future__ import annotations

import json
import re
from pathlib import Path

from finance_tracker import llm

DEFAULT_MODEL = "gemini-2.5-flash"
PROMPT_PATH = Path(__file__).resolve().parent / "prompt.md"


def prompt_text(path: Path = PROMPT_PATH) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"prompt_version:\s*(\S+)", text.splitlines()[0])
    if not match:
        raise RuntimeError(f"{path.name} must carry prompt_version in line 1")
    return text, match.group(1)


def compose_month(
    project: str, system: str, aggregates: dict, *, model: str, region: str | None
) -> str:
    return llm.generate(
        project,
        llm.Prompt(system, json.dumps(aggregates, ensure_ascii=False)),
        llm.ModelOptions(model, region, max_tokens=8192, temperature=0.2, thinking_budget=1024),
    ).strip()
