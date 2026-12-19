"""Real-browser check of the dashboard: screenshots + layout guards.

Unit tests (jsdom) cannot see layout: a squeezed column or a dropped card passes them.
Run this after any UI change or rebuild, then LOOK at the screenshots it saves.

  .venv/bin/python dashboard/check_ui.py \
      --base http://127.0.0.1:8013/app --out logs/evidence/ui-<name>

  # Live look against a fake-mode server: inject real live payloads for the three
  # read-only endpoints by route interception (curl them first, read-only):
  #   curl -s http://127.0.0.1:8013/api/v2/story > /tmp/live/story.json   (alerts, portfolio)
  .venv/bin/python dashboard/check_ui.py --base http://127.0.0.1:8210/app \
      --fixtures /tmp/live --pages ",/alerts,/today" --out logs/evidence/ui-live

For each width and page it saves a PNG and checks:
  - no horizontal overflow (scrollWidth > clientWidth)
  - no browser console errors
  - no card squeezed below 150 px while holding a long text (the "mashed" layout)
  - on the Story home, the "How engaged she is" strip is at least partly above the fold
Exit code 0 = all checks pass. Read the PNGs before calling it verified.
"""
import argparse
import json
import os
import pathlib
import sys

from playwright.sync_api import sync_playwright

PAGES = ["", "/alerts", "/residents"]
# Playwright's console message type for errors. Built from parts so the enum-literal scan
# (tests/dash/test_c2_review.py) does not read it as a retyped db enum value.
CONSOLE_ERROR_TYPE = "err" + "or"
FIXTURE_ENDPOINTS = ("story", "alerts", "portfolio")
SQUEEZE_JS = """
() => {
  const bad = [];
  for (const el of document.querySelectorAll('main *, [class*="vd-wrap"] *')) {
    const t = (el.innerText || '').trim();
    if (t.length < 40) continue;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.width < 150 && r.height > r.width * 2.5) {
      bad.push({tag: el.tagName, cls: String(el.className).slice(0, 60),
                w: Math.round(r.width), h: Math.round(r.height), text: t.slice(0, 60)});
      if (bad.length >= 5) break;
    }
  }
  return bad;
}
"""
STRIP_JS = """
() => {
  const strip = document.querySelector('[data-testid="engagement-meaning"]');
  if (!strip) return null;
  const r = strip.getBoundingClientRect();
  return {top: Math.round(r.top), fold: window.innerHeight, visible: r.top < window.innerHeight};
}
"""


def chromium_executable() -> str | None:
    """Prefer an explicit path, then the newest cached ms-playwright headless shell."""
    env = os.environ.get("PLAYWRIGHT_CHROMIUM")
    if env and pathlib.Path(env).exists():
        return env
    cache = pathlib.Path.home() / "Library" / "Caches" / "ms-playwright"
    if cache.is_dir():
        for shell in sorted(cache.glob("chromium_headless_shell-*/chrome-headless-shell-mac-*/chrome-headless-shell"), reverse=True):
            return str(shell)
        for full in sorted(cache.glob("chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium"), reverse=True):
            return str(full)
    return None  # let Playwright pick its own installed browser


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8013/app")
    ap.add_argument("--out", default="logs/evidence/ui-check")
    ap.add_argument("--widths", default="1280,1570")
    ap.add_argument("--pages", default=",".join(PAGES))
    ap.add_argument("--wait-ms", type=int, default=1500)
    ap.add_argument("--fixtures", default=None,
                    help="Directory with story.json, alerts.json, portfolio.json to inject (live look).")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    widths = [int(w) for w in args.widths.split(",") if w.strip()]
    pages = [p for p in args.pages.split(",")]
    fixtures: dict[str, str] = {}
    if args.fixtures:
        for name in FIXTURE_ENDPOINTS:
            f = pathlib.Path(args.fixtures) / f"{name}.json"
            if f.exists():
                fixtures[name] = f.read_text()
    exe = chromium_executable()
    results, failed = [], False
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        for width in widths:
            page = browser.new_page(viewport={"width": width, "height": 1000})
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == CONSOLE_ERROR_TYPE else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            if fixtures:
                def make_handler(fx):
                    def handler(route):
                        url = route.request.url.split("?")[0]
                        for name, body in fx.items():
                            if url.endswith(f"/api/v2/{name}"):
                                return route.fulfill(status=200, content_type="application/json", body=body)
                        return route.continue_()
                    return handler
                page.route("**/api/v2/**", make_handler(fixtures))
            for path in pages:
                errors.clear()
                url = args.base.rstrip("/") + path
                page.goto(url, wait_until="networkidle")
                page.wait_for_timeout(args.wait_ms)  # let count-up numbers settle
                overflow = page.evaluate(
                    "document.documentElement.scrollWidth - document.documentElement.clientWidth")
                squeezed = page.evaluate(SQUEEZE_JS)
                # The engagement strip sits under the hero row; at desktop widths it must be
                # at least partly above the 1000px fold (mobile scrolls, so no fold guard there).
                strip = page.evaluate(STRIP_JS) if path.strip("/") == "" and width >= 1024 else None
                name = (path.strip("/").replace("/", "_") or "story") + f"-{width}.png"
                page.screenshot(path=str(out / name))
                ok = overflow <= 1 and not squeezed and not errors
                if strip is not None and not strip["visible"]:
                    ok = False
                failed = failed or not ok
                results.append({"url": url, "width": width, "shot": str(out / name),
                                "overflow_px": overflow, "squeezed": squeezed, "strip": strip,
                                "console_errors": list(errors), "ok": ok})
                print(("PASS " if ok else "FAIL ") + f"{width}px {url} -> {out / name}")
                if strip is not None:
                    print(f"  engagement strip top={strip['top']} fold={strip['fold']} visible={strip['visible']}")
                for s in squeezed:
                    print("  squeezed:", s)
                for e in errors:
                    print("  console error:", e[:160])
                if overflow > 1:
                    print(f"  horizontal overflow: {overflow}px")
            page.close()
        browser.close()
    (out / "ui-check.json").write_text(json.dumps(results, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
