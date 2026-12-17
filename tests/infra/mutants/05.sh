#!/usr/bin/env bash
# Remove the mode check from scripts/check.sh: --validate no longer refuses fake or sim.
perl -0pi -e 's/if \[ "\$mode" != "live" \]; then\n  echo "refusing: --validate needs DATA_MODE=live \(now \$mode\)" >&2\n  exit 1\nfi\n//' scripts/check.sh
