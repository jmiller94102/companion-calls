export SEED ?= 1234
export PYTHONHASHSEED = 0
export STRICT_CHECKS = 1
# Every target runs from the locked venv (uv pip sync --require-hashes requirements.lock).
export PATH := $(CURDIR)/.venv/bin:$(PATH)
# macOS make 3.81 finds a plain recipe line's program on the shell's PATH, not this one, so name
# the venv's pytest. A scratch copy without a .venv uses the one on PATH.
PYTEST := $(firstword $(wildcard $(CURDIR)/.venv/bin/pytest) pytest)

.PHONY: verify verify-gate audit audit-main prove-red verify-contract verify-voice verify-sim verify-dash verify-board verify-slow verify-live verify-phase0
# Tier 2: the full suite (DECISIONS 2026-12-19). Runs at milestone close (progress.py check,
# evening merge), the final handoff and nightly — not on every commit.
verify: audit audit-main
	$(PYTEST) tests -q --ignore=tests/journeys -m "not slow and not live"

# Tier 1: the change-scoped gate (scripts/hook-gate.sh) — base gate plus the area tests for
# the paths changed against main (--auto: merge, else staged, else main..worktree, else
# HEAD~1); shared/risky files run the full suite. Same gate the commit and merge hooks run.
verify-gate:
	bash scripts/hook-gate.sh --auto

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
# Independent mutants run in parallel, one lane per session, each on its own FAKE_DB
# (DECISIONS 2026-12-16). A mutant whose check runs make verify or touches all four fake
# databases (a check naming test_03_harness.py, test_04_merge.py, test_fake_dbs.py,
# test_schema.py or test_02_entry_points.py) runs alone, one at a time with nothing else
# running, on companion_fake_0. Any mutant that is not red fails the target.
prove-red:
	@set -u; \
	tmp=$$(mktemp -d); \
	trap 'rm -rf "$$tmp"' EXIT; \
	fakedb() { case "$$1" in \
	  0-integrator) echo companion_fake_0;; \
	  A-voice) echo companion_fake_a;; \
	  B-sim) echo companion_fake_b;; \
	  C-dash) echo companion_fake_c;; \
	  *) echo "prove-red: unknown session $$1" >&2; return 1;; esac; }; \
	alone() { case "$$1" in \
	  *test_03_harness.py*|*test_04_merge.py*|*test_fake_dbs.py*|*test_schema.py*|*test_02_entry_points.py*|*"make verify"*) return 0;; \
	  *) return 1;; esac; }; \
	check_of() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["milestones"][sys.argv[2]]["check"])' "$$1" "$$2"; }; \
	ids_of() { python3 -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["milestones"]))' "$$1"; }; \
	run() { SESSION=$$1 FAKE_DB=$$2 python3 scripts/integrity.py mutate $$3 2>&1 | tee "$$tmp/$$1.$$3.log"; \
	  if grep -qE "^$$3 mutant: red " "$$tmp/$$1.$$3.log"; then :; \
	  else echo "prove-red: $$3 did not turn red" >&2; : > "$$tmp/failed.$$1.$$3"; fi; }; \
	for f in docs/locks/*.json; do \
	  s=$$(basename "$$f" .json); db=$$(fakedb "$$s") || exit 1; \
	  for id in $$(ids_of "$$f"); do \
	    if alone "$$(check_of "$$f" "$$id")"; then run "$$s" "$$db" "$$id"; fi; \
	  done; \
	done; \
	for f in docs/locks/*.json; do \
	  s=$$(basename "$$f" .json); db=$$(fakedb "$$s") || exit 1; \
	  ( trap - EXIT; \
	    for id in $$(ids_of "$$f"); do \
	      if ! alone "$$(check_of "$$f" "$$id")"; then run "$$s" "$$db" "$$id"; fi; \
	    done ) & \
	done; \
	wait; \
	if ls "$$tmp"/failed.* >/dev/null 2>&1; then \
	  echo "prove-red: FAILED ($$(ls "$$tmp"/failed.* | sed 's|.*/failed\.||' | tr '\n' ' '))" >&2; exit 1; \
	fi; \
	echo "prove-red: every mutant red"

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
