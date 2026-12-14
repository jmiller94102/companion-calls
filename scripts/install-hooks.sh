#!/usr/bin/env bash
# Installs the pre-merge-commit hook (plan 11.4): every --no-ff merge runs make verify first.
# Run from any worktree; hooks are shared by all of them.
set -euo pipefail
hook="$(git rev-parse --git-path hooks/pre-merge-commit)"
mkdir -p "$(dirname "$hook")"
cat > "$hook" <<'HOOK'
#!/bin/sh
# git points these at the repo being merged; the tests make their own repos, so clear them.
unset $(git rev-parse --local-env-vars)
unset SESSION
exec make verify
HOOK
chmod +x "$hook"
echo "installed $hook"

