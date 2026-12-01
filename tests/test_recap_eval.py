"""The mechanical recap checks are the contract for prompt changes."""

from finance_tracker.jobs.recap_eval import checks

GOOD = """## Ukratko
Prihod je bio 2.512 €, a potrošnja 2.106 €.
## Što se pomaknulo
- Gorivo: 148 €, 74 € više nego prošli mjesec
## Ponavljajući troškovi
Spotify (7 €) kao i obično.
## Anomalije
- Gorivo: 148 €, 86 % iznad prosjeka zadnja tri mjeseca (80 €).
## 3 konkretne akcije
1. Uštedi 30 € na gorivo.
"""


def test_good_recap_passes():
    assert checks(GOOD, {"uncategorized": {"count": 0}}) == []


def test_checks_catch_the_known_slips():
    bad = (
        GOOD.replace("86 %", "86%")
        .replace("2.106 €", "2.106,45 €")
        .replace("na gorivo", "na Gorivo")
    )
    bad += "## Treba pogledati\nSve je razvrstano.\n"
    found = checks(bad, {"uncategorized": {"count": 0}})
    assert any("percent" in f for f in found)
    assert any("cents" in f for f in found)
    assert any("nominative" in f for f in found)
    assert any("Treba pogledati" in f for f in found)
