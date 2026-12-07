# the first Python 3.11+ found (macOS ships 3.9 as python3)
PY ?= $(shell for p in python3.13 python3.12 python3.11 python3; do command -v $$p >/dev/null 2>&1 && $$p -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && echo $$p && break; done)
VENV = .venv
BIN = $(VENV)/bin
PORT ?= 8000

.PHONY: setup lint test data-check eval site serve clean

setup:            ## create .venv and install the package with test tools (no keys needed)
	@test -n "$(PY)" || { echo "Python 3.11 or newer is needed (python3 --version)"; exit 1; }
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -c constraints.txt -e ".[dev]"   # exact versions from constraints.txt

lint:             ## ruff: pycodestyle, pyflakes, import order, bugbear
	$(BIN)/ruff check src tests

test:             ## offline unit tests
	$(BIN)/pytest -q

data-check:       ## the committed clinic, patients and scenarios are exactly what the seed produces
	$(BIN)/cvr generate --check

eval:             ## replay the 164 held-out test calls with the saved model outputs; check they match and pass the bar
	$(BIN)/cvr run --split test --run replay-check --brain replay --replay-from test-haiku --workers 4 --force
	$(BIN)/cvr eval --run replay-check --judge test-haiku --name replay-check --min-success 0.85
	$(BIN)/cvr run --split test --run replay-check-ivr --brain replay --replay-from test-ivr --workers 4 --force

site:             ## rebuild the demo's data from saved results
	$(BIN)/cvr build-site

serve: site       ## open the demo at http://localhost:8000 (a small server that lets the audio player seek)
	$(BIN)/python -m cvr.serve $(PORT)

clean:
	rm -rf results/runs/replay-check results/runs/replay-check-ivr results/evals/replay-check.json work
