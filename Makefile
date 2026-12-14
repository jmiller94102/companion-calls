export SEED ?= 1234
export PYTHONHASHSEED = 0
export STRICT_CHECKS = 1
# Every target runs from the locked venv (uv pip sync --require-hashes requirements.lock).
export PATH := $(CURDIR)/.venv/bin:$(PATH)
# macOS make 3.81 finds a plain recipe line's program on the shell's PATH, not this one, so name
# the venv's pytest. A scratch copy without a .venv uses the one on PATH.
PYTEST := $(firstword $(wildcard $(CURDIR)/.venv/bin/pytest) pytest)

.PHONY: verify audit audit-main prove-red verify-contract verify-voice verify-sim verify-dash verify-board verify-slow verify-live verify-phase0
verify: audit audit-main
	$(PYTEST) tests -q --ignore=tests/journeys -m "not slow and not live"

# Phase 0 gate (plan 11.0.1), on main before the tracks start. No marker filter, so it also
# runs 00's live connection checks and the slow harness check of 03.
verify-phase0: audit
	$(PYTEST) tests/infra tests/contract tests/test_data_mode.py tests/dash/test_12_shell.py -q
	@echo PHASE0 OK

# Per-area fast checks (make verify runs all of them).
verify-contract:
	$(PYTEST) tests/contract tests/test_data_mode.py -q
verify-voice:
	$(PYTEST) tests/voice -q -m "not slow and not live"
verify-sim:
	$(PYTEST) tests/sim tests/scoring -q -m "not slow and not live"
verify-dash:
	$(PYTEST) tests/dash -q -m "not slow and not live"
verify-board:
	$(PYTEST) tests/board -q

# Evening, on main. slow: long runs that assert on saved results (B4, B5, B7).
# live: calls Deepgram, Groq or the judge with the TEST keys (A1, A3, A5, A6).
verify-slow:
	$(PYTEST) tests -q --ignore=tests/journeys -m slow
verify-live:
	$(PYTEST) tests -q --ignore=tests/journeys -m live

# Locks intact, no skips/empty tests/constant asserts, no check command that hides failures.
audit:
	python3 scripts/integrity.py audit

# Nothing locked on main was dropped or changed here without a TEST-CHANGE decision.
audit-main:
	python3 scripts/integrity.py audit --against main

# Evening, on main: every locked milestone's mutant must still turn its check red.
prove-red:
	@for f in docs/locks/*.json; do \
	  for id in $$(python3 -c "import json,sys;print(' '.join(json.load(open('$$f'))['milestones']))"); do \
	    SESSION=$$(basename $$f .json) python3 scripts/integrity.py mutate $$id | tee /dev/stderr | grep -q ": red " || exit 1; \
	  done; done

.PHONY: serve-restart verify-journeys verify-journeys-live
serve-restart:
	scripts/serve.sh --restart

# Fake mode, recorded responses. 0-integrator runs it on main after every evening merge.
verify-journeys: serve-restart
	python3 scripts/doctor.py --expect-sha $$(git rev-parse HEAD)
	$(PYTEST) tests/journeys -q

# Day 4 on main only: J1 against the live services, with the live keys.
verify-journeys-live:
	DATA_MODE=live $(MAKE) serve-restart
	DATA_MODE=live $(PYTEST) tests/journeys/test_j1_call.py -q
