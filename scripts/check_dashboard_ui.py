"""Real-browser check of the dashboard: screenshots + layout guards.

Unit tests (jsdom) cannot see layout: a squeezed column or a dropped card passes them.
Run this after any UI change or rebuild, then LOOK at the screenshots it saves.

  .venv/bin/python scripts/check_dashboard_ui.py \
      --base http://127.0.0.1:8013/app --out logs/evidence/ui-<name>

For each width and page it saves a PNG and checks:
  - no horizontal overflow (scrollWidth > clientWidth)
  - no browser console errors
  - no card squeezed below 150 px while holding a long text (the "mashed" layout)
Exit code 0 = all checks pass. Read the PNGs before calling it verified.
"""
import argparse
import json
import pathlib
import sys
import time

from playwright.sync_api import sync_playwright

PAGES = ["", "/alerts", "/residents"]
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8013/app")
    ap.add_argument("--out", default="logs/evidence/ui-check")
    ap.add_argument("--widths", default="1280,1570")
    ap.add_argument("--pages", default=",".join(PAGES))
    ap.add_argument("--wait-ms", type=int, default=1500)
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    widths = [int(w) for w in args.widths.split(",") if w.strip()]
    pages = [p for p in args.pages.split(",")]
    results, failed = [], False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in widths:
            page = browser.new_page(viewport={"width": width, "height": 1000})
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            for path in pages:
                errors.clear()
                url = args.base.rstrip("/") + path
                page.goto(url, wait_until="networkidle")
                page.wait_for_timeout(args.wait_ms)  # let count-up numbers settle
                overflow = page.evaluate(
                    "document.documentElement.scrollWidth - document.documentElement.clientWidth")
                squeezed = page.evaluate(SQUEEZE_JS)
                name = (path.strip("/").replace("/", "_") or "story") + f"-{width}.png"
                page.screenshot(path=str(out / name))
                ok = overflow <= 1 and not squeezed and not errors
                failed = failed or not ok
                results.append({"url": url, "width": width, "shot": str(out / name),
                                "overflow_px": overflow, "squeezed": squeezed,
                                "console_errors": list(errors), "ok": ok})
                print(("PASS " if ok else "FAIL ") + f"{width}px {url} -> {out / name}")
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
