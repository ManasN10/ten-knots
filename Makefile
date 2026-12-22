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

.PHONY: setup test lint load crossings estimate charts site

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
	$(BIN)/python -m tenknots.inference

charts:
	$(BIN)/python -m tenknots.charts

site:
	$(BIN)/python -m tenknots.site
