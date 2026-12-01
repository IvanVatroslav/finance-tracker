import re

import pytest

from finance_tracker.jobs.categorize import (
    ORG_PATTERN,
    Candidate,
    batches,
    prompt_text,
    response_schema,
    validate_results,
)
from finance_tracker.llm import gemini_schema

CATS = ["dining", "groceries", "other", "shopping"]


def test_prompt_has_version():
    text, version = prompt_text()
    assert version.startswith("v")
    assert "category_id" in text


@pytest.mark.parametrize(
    "name, is_org",
    [
        ("DOLUNO PROJEKT J.D.O.O", True),
        ("ACQUISITUM MAGNUM D.O.O", True),
        ("ZAGREBAČKI HOLDING PODRUŽ.ZAGREBPARKING", True),
        ("HRVATSKI ZAVOD ZA ZDRAVSTVENO OSIGURANJE", True),
        ("PRIVREDNA BANKA ZAGREB D.D", True),
        ("PRIPIS KAMATE", True),
        ("POREZ NA DOHODAK", True),
        ("ANA HORVAT", False),
        ("MARKO MARIĆ", False),
        ("M", False),
    ],
)
def test_org_pattern_keeps_private_persons_out(name, is_org):
    assert bool(re.search(ORG_PATTERN, name)) is is_org


def test_org_pattern_matches_dbt_macro():
    """The dbt macro org_pattern() must carry the same regex as ORG_PATTERN."""
    from pathlib import Path

    macro = Path(__file__).resolve().parent.parent / "dbt" / "macros" / "is_private_person.sql"
    text = macro.read_text(encoding="utf-8")
    m = re.search(r"^r'(.*)'$", text, re.MULTILINE)
    assert m, "macro must hold the pattern as one r'...' line"
    assert m.group(1) == ORG_PATTERN


def test_candidate_input_shape():
    c = Candidate("GOOD FOOD HOB ZAGREB", txn_count=10, card_count=10, debit_count=10)
    assert c.as_input() == {
        "name": "GOOD FOOD HOB ZAGREB",
        "transactions": 10,
        "kind": "card",
        "money": "out",
    }
    t = Candidate("ACME D.O.O", txn_count=4, card_count=0, debit_count=0)
    assert t.as_input()["kind"] == "transfer" and t.as_input()["money"] == "in"


def test_batches():
    assert batches(list(range(7)), 3) == [[0, 1, 2], [3, 4, 5], [6]]
    assert batches([], 3) == []


def test_validate_results_fills_gaps_and_rejects_bad_answers():
    batch = [
        Candidate("A", 1, 1, 1),
        Candidate("B", 1, 1, 1),
        Candidate("C", 1, 1, 1),
        Candidate("D", 1, 1, 1),
    ]
    raw = {
        "results": [
            {"name": "A", "display_name": " Alpha ", "category_id": "dining", "confidence": 0.93},
            {"name": "B", "display_name": "", "category_id": "unknown_cat", "confidence": 0.9},
            {"name": "C", "display_name": "Gamma", "category_id": "shopping", "confidence": 1.7},
            {"name": "ZZZ", "display_name": "Noise", "category_id": "dining", "confidence": 0.9},
        ]
    }
    rows, invalid = validate_results(raw, batch, CATS)
    assert [r["merchant_key"] for r in rows] == ["A", "B", "C", "D"]
    assert rows[0] == {
        "merchant_key": "A",
        "display_name": "Alpha",
        "category_id": "dining",
        "confidence": 0.93,
    }
    assert rows[1]["category_id"] == "other" and rows[1]["display_name"] is None
    assert rows[2]["category_id"] == "other" and rows[2]["confidence"] == 0.0
    assert rows[3]["category_id"] == "other"
    assert invalid == 3


def test_validate_results_survives_garbage():
    rows, invalid = validate_results({"results": "nope"}, [Candidate("A", 1, 1, 1)], CATS)
    assert rows[0]["category_id"] == "other" and invalid == 1


def test_gemini_schema_drops_additional_properties_and_uppercases_types():
    g = gemini_schema(response_schema(CATS))
    assert g["type"] == "OBJECT"
    assert "additionalProperties" not in g
    item = g["properties"]["results"]["items"]
    assert item["type"] == "OBJECT" and "additionalProperties" not in item
    assert item["properties"]["category_id"]["enum"] == CATS
