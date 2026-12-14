#!/usr/bin/env bash
# Serves the build board on this Mac only: the page, progress files and decisions log.
# Nothing else in the worktrees is reachable, and dotfiles such as .env are refused.
exec python3 "$(cd "$(dirname "$0")" && pwd)/board_server.py"
