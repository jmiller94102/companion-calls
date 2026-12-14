HERE = 'docs/promises/audit'  # run from the companion folder
import pathlib
HERE = str(pathlib.Path(HERE).resolve())
exec(open(HERE + "/cases03.py").read())
N = "tests/board/test_03_promises.py"
where = dict.fromkeys(["track_folders", "deny_push", "deny_env", "skill_others", "check_needs_lock",
                       "three_attempts", "two_reviews", "min_passed", "weak_command",
                       "unlock_needs_decision", "strict_skips", "audit_against", "commit_rule"], N)
where["board_review"] = "tests/board/test_board_accept.py"
# Cases the first run could not judge (no git hooks in the clone) keep their own tests.
for k, _, tests, _ in CASES:
    if k in ("merge_hook", "verify_audits", "feature_map"):
        where[k] = tests
CASES = [(k, p, where[k], m) for k, p, _, m in CASES if k in where]
CASES.append(("decisions_log", "Sessions read the decisions log", N,
              [("CLAUDE.md", "Read at start and after every merge of main.", "")]))
