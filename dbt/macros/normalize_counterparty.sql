{% macro normalize_counterparty(col) %}
    -- Mirror of finance_tracker.contract.normalize_counterparty. Keep the two in sync;
    -- tests/test_contract.py holds the examples both must agree on.
    nullif(trim(
        regexp_replace(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(upper({{ col }}), r'\b\d{4,6}\*+\d{2,4}\b|\*{3,}\d{2,4}\b', ' '),
                        r'^(POVRAT (TRANS\.|POS) ?\d*ODOBRENJE-\s*|(REZERVACIJA POS PLA[ĆC]ANJE|PBZ POS|POS|ATM|KARTICA|CARD)\s+)', ''),
                    r'^PBZ[0-9T]([A-Z]{3,})', r'\1'),
                        r'\b[A-Z]{0,3}\d{5,}\b|\s+\d+([.,]\d{2})?\s*\(\d{3}\)\s*$', ' '),
                    r'\b(P|PJ|OJ|MP|PO|F)-?\d{1,4}\b', ' '),
                r'\b([A-Z]{4,})\d{1,4}\b', r'\1'),
            r'\s+', ' '),
        ' -,.'), '')
{% endmacro %}
