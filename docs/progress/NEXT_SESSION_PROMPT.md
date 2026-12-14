You are session 0-integrator on branch main in ~/python-projects/voice-companion/companion.
You take over from a session whose context filled up.

Read CLAUDE.md, docs/ORCHESTRATOR.md, docs/HARNESS.md and the "Handoff" section of
docs/progress/0-integrator.md (its earlier "Open items" still apply). Then finish its
"Exact steps left", in order: finish the promise audit and re-prove the new checks, write the
"N promises, N guarded" counts, and set up the A-voice, B-sim and C-dash worktrees.

Rules:
- Never print, log or commit a key. Pass a key's name, never its value. Don't open or print
  .env or .env.tracks.
- Commit small and often, only when make verify and the key scan (scripts/secrets_scan.py)
  pass. Never push.
- Ask me before changing a locked test; log it as a TEST-CHANGE.
- Keep every server on 127.0.0.1. The board server keeps refusing dotfiles.
- Break things only in a throwaway copy and throwaway database, never in the real ones.
  Stop only programs you started, or ones the handoff names as left over from the old session.
- Keep the board's "Working on now" line true with scripts/progress.py now.
- Tell me anything that failed or that you could not check.
