#!/usr/bin/env python3
"""Serve the build board and nothing else: the page, the progress files and the decisions log.

BOARD_ROOT is the folder that holds the worktrees; BOARD_PORT defaults to 8765."""
import functools
import http.server
import os
import re
import urllib.parse

ALLOWED = re.compile(
    r"/companion/board/(index\.html)?"
    r"|/(companion|companion-voice|companion-sim|companion-dash)/docs/progress/"
    r"(0-integrator|A-voice|B-sim|C-dash)\.json"
    r"|/companion/docs/DECISIONS\.md")


class BoardOnly(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        path = urllib.parse.unquote(self.path.split("?", 1)[0].split("#", 1)[0])
        if any(part.startswith(".") for part in path.split("/")):
            self.send_error(403, "Refused")
            return None
        if not ALLOWED.fullmatch(path):
            self.send_error(404, "Not served")
            return None
        relative = path.lstrip("/") + ("index.html" if path.endswith("/") else "")
        wanted = os.path.join(os.path.realpath(self.directory), *relative.split("/"))
        if os.path.realpath(wanted) != wanted:  # a symlink could point at anything
            self.send_error(403, "Refused")
            return None
        if not os.path.isfile(wanted):  # never a directory listing, even when index.html is gone
            self.send_error(404, "Not served")
            return None
        self.path = "/" + relative  # serve exactly the allowed file, never a directory
        return super().send_head()

    def list_directory(self, path):
        self.send_error(403, "Refused")
        return None


def main():
    root = os.environ.get("BOARD_ROOT") or os.path.expanduser("~/python-projects/voice-companion")
    port = int(os.environ.get("BOARD_PORT") or 8765)
    handler = functools.partial(BoardOnly, directory=root)
    print(f"Board: http://127.0.0.1:{port}/companion/board/", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()


if __name__ == "__main__":
    main()
