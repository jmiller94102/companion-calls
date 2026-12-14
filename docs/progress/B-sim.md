# B-sim progress

Current milestone: B1 · Persona and one simulated day
Status: formal check passed after the failed review; waiting for review
Last check: PASS, 13 passed, mutant red (2026-12-14). `make verify` passed (338 passed) just before.
The locked test was edited under 0-integrator's TEST-CHANGE and relocked.
Next step: orchestrator sends B1 to the milestone-reviewer, then commits
Open questions: the flake fix unloads llama3.1:8b once per sim run (sim/llm.py reset). Another
session using that model during a run could still change a reply.
Decisions to log:
- sim.run unloads the shared Ollama model (keep_alive 0) at the start of each run
- companion stubs in sim/companion.py until voice/ lands
- one new resident per seed per sim run; SIM_SEED, SIM_MODEL, OLLAMA_URL; fake-mode naming
- audit --against main blocks a branch that is only behind main
Notes for the next context: code in sim/ (run, day, persona, companion, resident, speech, llm),
test tests/sim/test_b1_one_day.py (locked, 13), mutant tests/sim/mutants/B1.sh (went red by
integrity.py mutate). Put a .venv/bin on PATH for progress.py (its `pytest` must have psycopg).
The hook refuses any Bash command that has both a redirect and a locked path such as
scripts/progress.py. Ollama 0.40.22 answered identical requests identically when alone.
