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

# No commit may carry a key (CLAUDE.md "Keys and quotas").
for name in pre-commit commit-msg; do
  hook="$(git rev-parse --git-path "hooks/$name")"
  if [ "$name" = pre-commit ]; then args="--staged"; else args='--message "$1"'; fi
  printf '#!/bin/sh\nexec python3 "$(git rev-parse --show-toplevel)/scripts/secrets_scan.py" %s\n' "$args" > "$hook"
  chmod +x "$hook"
  echo "installed $hook"
done
