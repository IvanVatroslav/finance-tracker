#!/usr/bin/env sh
# The python CI checks before a push: two of the last four pushes to main were red on ruff alone.
# Install once per clone, into the slot good-vibes' pre-push chains after its own gates:
#     cp scripts/pre-push.sh .git/hooks/pre-push.local && chmod +x .git/hooks/pre-push.local
# Not run here: dbt parse and the web job (network, or a minute of build); the audits run Mondays in audit.yml.
set -eu
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
