#!/usr/bin/env bash
# Installs the git hooks (plan 11.4, Tier 1 gate 2026-12-19). Run from any worktree; hooks
# are shared. Every commit and every --no-ff merge runs scripts/hook-gate.sh first: the base
# gate (audits, sentinel/key rules, tests/infra, tests/contract, root tests) plus the area
# tests for the changed paths (scripts/verify_gate.py); shared or risky files run the full
# make verify. The pre-commit hook runs scripts/secrets_scan.py --staged before hook-gate.
set -euo pipefail
hook="$(git rev-parse --git-path hooks/pre-merge-commit)"
mkdir -p "$(dirname "$hook")"
cat > "$hook" <<'HOOK'
#!/bin/sh
# git points these at the repo being merged; the tests make their own repos, so clear them.
unset $(git rev-parse --local-env-vars)
unset SESSION
exec bash scripts/hook-gate.sh --merge
HOOK
chmod +x "$hook"
echo "installed $hook"

# No commit may carry a key (CLAUDE.md "Keys and quotas"), and every commit runs the Tier 1
# gate for what it stages. hook-gate.sh is skipped where it is not installed (scratch repos).
hook="$(git rev-parse --git-path hooks/pre-commit)"
cat > "$hook" <<'HOOK'
#!/bin/sh
unset $(git rev-parse --local-env-vars)
unset SESSION
python3 "$(git rev-parse --show-toplevel)/scripts/secrets_scan.py" --staged || exit 1
if [ -f scripts/hook-gate.sh ]; then exec bash scripts/hook-gate.sh --staged; fi
HOOK
chmod +x "$hook"
echo "installed $hook"

hook="$(git rev-parse --git-path hooks/commit-msg)"
printf '#!/bin/sh\nexec python3 "$(git rev-parse --show-toplevel)/scripts/secrets_scan.py" --message "$1"\n' > "$hook"
chmod +x "$hook"
echo "installed $hook"
