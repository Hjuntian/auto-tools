#!/bin/zsh
set -eu
cd "${0:A:h}"
.venv/bin/python scripts/make_demo.py
.venv/bin/python -m app.main tests/fixtures/dirty_1688_sample.csv --demo --data-dir .local-data --output outputs/demo
open outputs/demo
