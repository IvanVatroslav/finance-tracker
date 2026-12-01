"""Godišnji pregled: the fixed frame of each card (key, title, the big figure, rows) from the
year facts; the model only writes one or two sentences per card around them."""

from __future__ import annotations

CARD_KEYS = (
    "ukratko", "stednja", "mjeseci", "kategorije", "trgovci", "promjene", "navike", "stanje",
    "zakljucak",
)  # fmt: skip


def eur(amount: float) -> str:
    """1240.4 -> "1.240 €", the app's own way of writing money (a minus sign, not a hyphen; the
    space before € does not break)."""
    whole = round(amount)
    return ("−" if whole < 0 else "") + f"{abs(whole):,}".replace(",", ".") + " €"


def cards(facts: dict) -> list[dict]:
    """The fixed frame of each card: key, title, the big figure and optional rows. The model adds
    `text` to each."""
    totals, months, habits, balance = (
        facts["totals"],
        facts["months"],
        facts["habits"],
        facts["balance"],
    )
    rate = f" ({totals['savings_rate_pct']} %)" if totals["savings_rate_pct"] is not None else ""
    prev_label = f"{facts['year'] - 1}." + ("" if facts["complete"] else ", iste dane")
    return [
        {
            "key": "ukratko",
            "title": f"{facts['year']}. ukratko",
            "figure": eur(totals["spend"]) + " potrošeno",
            "rows": [["primanja", eur(totals["income"])]]
            + [
                ["jednokratno: " + one_off["name"], eur(one_off["spend"])]
                for one_off in facts.get("one_offs", [])
            ],
        },
        {
            "key": "stednja",
            "title": "Ostalo ti je",
            "figure": eur(totals["saved"]) + rate,
            "rows": _saved_rows(totals, facts["prev_totals"], prev_label),
        },
        {
            "key": "mjeseci",
            "title": "Najskuplji mjesec",
            "figure": f"{months['most_expensive']['month']}, {eur(months['most_expensive']['spend'])}"
            if months["most_expensive"]
            else "–",
            "rows": [
                [
                    "najjeftiniji",
                    f"{months['cheapest']['month']}, {eur(months['cheapest']['spend'])}",
                ]
            ]
            if months["cheapest"]
            else [],
        },
        {
            "key": "kategorije",
            "title": "Gdje je otišlo",
            "figure": facts["categories"][0]["name"] if facts["categories"] else "–",
            "rows": [[entry["name"], eur(entry["spend"])] for entry in facts["categories"]],
        },
        {
            "key": "trgovci",
            "title": "Trgovci",
            "figure": facts["merchants"][0]["name"] if facts["merchants"] else "–",
            "rows": [
                [merchant["name"], f"{eur(merchant['spend'])} · {merchant['count']}×"]
                for merchant in facts["merchants"]
            ],
        },
        {
            "key": "promjene",
            "title": "Što se promijenilo",
            "figure": "",
            "rows": [
                [entry["name"], ("+" if entry["change"] > 0 else "−") + eur(abs(entry["change"]))]
                for entry in facts["changes"]["up"] + facts["changes"]["down"]
            ],
        },
        {
            "key": "navike",
            "title": "Navike",
            "figure": f"{habits['payments']} plaćanja",
            "rows": [["prosječno plaćanje", eur(habits["average_payment"])]]
            if habits["average_payment"]
            else [],
        },
        {
            "key": "stanje",
            "title": "Na računima",
            "figure": eur(balance["end"]) if balance["end"] is not None else "–",
            "rows": [["na početku godine", eur(balance["start"])]]
            if balance["start"] is not None
            else [],
        },
        {"key": "zakljucak", "title": "Za kraj", "figure": "", "rows": []},
    ]


def _saved_rows(totals: dict, prev: dict | None, prev_label: str) -> list[list[str]]:
    """What was left, and the same without a one-off, this year and the year before."""
    rows = []
    if totals.get("one_off"):
        rows.append(["bez jednokratnog", eur(totals["saved_without_one_off"])])
    if prev:
        rows.append([prev_label, eur(prev["saved"])])
        if prev.get("one_off"):
            rows.append([prev_label + " bez jednokratnog", eur(prev["saved_without_one_off"])])
    return rows
