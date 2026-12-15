"""Evidence for the two states the locked verify_c4.py cannot show since the review fix: a badly
shaped note is now withheld (verify_c4.py still expects a 500 from it), and a real crash.

Fake database only. Run by hand, .venv/bin first on PATH, with no tests running:
    python tests/dash/verify_c4_changed.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tests.dash import verify_c4 as v  # noqa: E402


def walk(page):
    v.sql("update family_updates set sections = '[1]'::jsonb")
    got = page.goto(v.BASE + "/family").status
    v.evidence("withheld", page, [
        ("status 200", got == 200), ("banner", v.banner(page)),
        ("3 withheld, 1 held", (v.count(page, "withheld"), v.count(page, "held")) == (3, 1)),
        ("no email", v.count(page, "email") == 0)])
    v.seed()
    v.sql("alter table family_updates rename column sections to sections_away")
    got = page.goto(v.BASE + "/family").status
    v.error_page("error-crash", page, 500, got, "That did not work.")


if __name__ == "__main__":
    v.walk = walk
    sys.exit(v.main())  # main() calls assert_data_mode() first and reseeds before and after
