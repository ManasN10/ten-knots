# Ten Knots. Run `make setup` once, then `make test`.
PY ?= python3.12
VENV := .venv
BIN := $(VENV)/bin
JAVA_HOME ?= $(shell /usr/libexec/java_home -v 21 2>/dev/null || /usr/libexec/java_home -v 17 2>/dev/null || echo $(HOME)/.local/jdk/current)
export JAVA_HOME
export PYSPARK_PYTHON := $(abspath $(BIN)/python)
export PYSPARK_DRIVER_PYTHON := $(abspath $(BIN)/python)
export TZ ?= America/New_York
START ?= 2025-10-01
END ?= 2025-11-08
ZONES ?= CHES

.PHONY: setup test lint load crossings estimate charts site sample readme package infra-check destroy bench bench-run bench-engines season engine-match dbt dbt-docs

setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -e ".[dev]"

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .
	$(BIN)/sqlfluff lint sql

load:
	$(BIN)/python -m tenknots.load --start $(START) --end $(END)

crossings:
	$(BIN)/python -m tenknots.crossings --start $(START) --end $(END) --zones $(ZONES)

estimate:
	$(BIN)/python -m tenknots.estimate

charts:
	$(BIN)/python -m tenknots.charts

site:
	$(BIN)/python -m tenknots.site

readme:
	$(BIN)/python -m tenknots.readme

# The whole path on a small made-up season: no downloads. Used by CI.
SAMPLE := data_sample
sample:
	rm -rf $(SAMPLE)
	$(BIN)/python -m tenknots.sample --out $(SAMPLE)/src
	$(BIN)/python -m tenknots.load --start 2025-10-01 --end 2025-11-08 --data $(SAMPLE) \
		--base-url file://$(abspath $(SAMPLE)/src) --min-bytes 1000 --min-free-gb 0
	$(BIN)/python -m tenknots.load --start 2025-10-01 --end 2025-11-08 --data $(SAMPLE) --check
	$(BIN)/python -m tenknots.crossings --start 2025-10-01 --end 2025-11-08 --data $(SAMPLE) --include-rule-on
	$(BIN)/python -m tenknots.crossings --start 2025-10-01 --end 2025-11-08 --data $(SAMPLE) --include-rule-on \
		--variant wide_gap
	$(BIN)/python -m tenknots.estimate --data $(SAMPLE)
	$(BIN)/python -c "import json; e = {r['name']: r for r in json.load(open('$(SAMPLE)/gold/effects.json'))['effects']}; \
		m = e['main']; assert m['low'] < 30 < m['high'], m; print('sample: planted 30, found', round(m['effect'], 1))"
	TENKNOTS_DATA=$(SAMPLE) $(BIN)/dbt build --project-dir dbt --profiles-dir dbt

# Cloud (piece 3). Nothing here creates resources: `terraform apply` is run by hand after approval.
package:
	mkdir -p dist && rm -f dist/tenknots.zip && zip -q -r dist/tenknots.zip tenknots -x '*/__pycache__/*'

infra-check: package
	cd infra && terraform fmt -check -recursive && terraform init -backend=false -input=false >/dev/null && terraform validate

destroy:
	cd infra && terraform destroy

# Storage benchmark (piece 3). `make bench` rebuilds the table and chart from the saved event logs only.
bench:
	$(VENV)/bin/python -m bench.parse

bench-run:
	$(VENV)/bin/python -m bench.layouts --start 2026-01-01 --end 2026-01-30
	$(VENV)/bin/python -m bench.run --start 2026-01-01 --end 2026-01-30

bench-engines:
	$(VENV)/bin/python -m bench.engines --days 1,5,30

season:
	$(VENV)/bin/python -m tenknots.season
	$(VENV)/bin/python -m tenknots.season --report

engine-match:
	$(VENV)/bin/python -m tenknots.engine_match

# Warehouse (piece 4). dbt reads Spark's output in data/ and never recomputes crossings.
dbt:
	TENKNOTS_DATA=data $(BIN)/dbt build --project-dir dbt --profiles-dir dbt

dbt-docs:
	TENKNOTS_DATA=data $(BIN)/dbt docs generate --project-dir dbt --profiles-dir dbt --static
