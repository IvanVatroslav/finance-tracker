{% macro org_pattern() -%}
    {#- Mirror of finance_tracker.jobs.categorize.ORG_PATTERN; tests/test_categorize.py checks the
        two strings are identical. A bank-transfer counterparty without one of these tokens is a
        private person: category 'people', never sent to the model, kept out of the merchant marts. -#}
r'\b(D\.?O\.?O|J\.?D\.?O\.?O|D\.?D|DOO|DD|OBRT|UDRUGA|ZAVOD|HOLDING|BANKA|BANK|LTD|GMBH|KFT|INC|CORP|S\.?R\.?O|OY|AG|PLC|LLC|OSIGURANJE|PODRU[ZŽ]|PLINARA|VODOVOD|POREZ|KAMAT[AE]|[CČ]LANARINA|NAKNADA|HZZO|HRVATSK[AI]|GRAD|OP[CĆ]INA|MINISTARSTVO|FOND|[SŠ]KOLA|FAKULTET|SVEU[CČ]ILI[SŠ]TE|KLUB|CENTAR|SERVIS|TRGOVINA|STUDIO|SALON|ORDINACIJA|POLIKLINIKA|LJEKARNA|APOTEKA|AGENCIJA|ZAKLADA|[ZŽ]UPA|CRKVA|VRTI[CĆ]|ODVJETNI[KC]|JAVNI BILJE[ZŽ]NIK|TRANSFERWISE|WISE|REVOLUT|PAYPAL|POVRAT|TRADING)\b'
{%- endmacro %}

{% macro is_private_person(name_col, iban_col) -%}
    ({{ iban_col }} is not null and {{ name_col }} is not null
     and not regexp_contains({{ name_col }}, {{ org_pattern() }}))
{%- endmacro %}
