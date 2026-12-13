#!/usr/bin/env bash
# Serves the folder that holds all four worktrees, on this Mac only.
# 127.0.0.1 matters: this serves every file under ~/python-projects/voice-companion, .env files included.
cd "$HOME/python-projects/voice-companion" || exit 1
echo "Board: http://127.0.0.1:8765/companion/board/"
exec python3 -m http.server 8765 --bind 127.0.0.1
