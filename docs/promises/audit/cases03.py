H = "scripts/integrity.py"; P = "scripts/progress.py"
S3 = "tests/infra/test_03_harness.py -k "
PR = "tests/board/test_progress.py"
def e(key, promise, path, old, new, tests):
    return (key, promise, tests, [(path, old, new)])
def sh(key, promise, tests, cmd):
    return (key, promise, tests, cmd)
CASES = [
 e("merge_hook", "A merge with a failing test is refused", "scripts/install-hooks.sh", "exec make verify\nHOOK", "exit 0\nHOOK", S3 + "pre_merge"),
 sh("deny_locked", "The edit guard refuses a write to a locked file", S3 + "edit_guard", "perl -pi -e 's/if rel in locks:/if False:/' scripts/integrity.py"),
 sh("deny_locks_dir", "The edit guard refuses a write to docs/locks", S3 + "edit_guard", "perl -pi -e 's/if rel\\.startswith\\(\"docs\\/locks\\/\"\\):/if False:/' scripts/integrity.py"),
 sh("deny_bash", "The guard refuses a shell command that changes a locked file", S3 + "edit_guard", "perl -pi -e 's/if WRITE_RE\\.search\\(c\\):/if False:/' scripts/integrity.py"),
 sh("deny_noverify", "The guard refuses commands that skip hooks", S3 + "edit_guard", "perl -pi -e 's/if HIDE_RE\\.search\\(c\\):/if False:/' scripts/integrity.py"),
 sh("hook_wired", "The guard is wired into settings.json", S3 + "edit_guard", "perl -pi -e 's/integrity\\.py hook/integrity.py verify/' .claude/settings.json"),
 sh("track_folders", "A track session edits only its own folders", PR, "perl -pi -e 's/if s in EDITS:$/if False:/' scripts/integrity.py"),
 sh("deny_push", "Sessions cannot push, switch branch or rebase", S3 + "edit_guard", "perl -ni -e 'print unless /git (push|checkout|switch|rebase)/' .claude/settings.json"),
 sh("deny_env", "Claude is denied reading .env", S3 + "edit_guard", "perl -ni -e 'print unless /Read\\(\\.\\/\\.env/' .claude/settings.json"),
 sh("skill_verify", "The verify and review skills and agents have their headers", S3 + "skills_and_agents", "perl -pi -e 's/^name: verify$/name: x/' .claude/skills/verify/SKILL.md"),
 sh("skill_others", "write-check, fix-failing-check and capture-lesson skills exist", S3 + "skills_and_agents", "rm -r .claude/skills/write-check .claude/skills/fix-failing-check .claude/skills/capture-lesson"),
 sh("reviewer_readonly", "The reviewer is read-only", S3 + "skills_and_agents", "perl -pi -e 's/^tools: .*/tools: Read, Grep, Glob, Bash/' .claude/agents/milestone-reviewer.md"),
 sh("lessons_template", "LESSONS.md keeps its template", S3 + "lessons_log", "perl -ni -e 'print unless /^Root cause: the real/' docs/LESSONS.md"),
 sh("lesson_after_fail", "A failed check adds a lesson, and the next check waits for it", PR, "perl -pi -e 's/    add_lesson\\(m\\[\"id\"\\], trigger, why\\)/    pass/' scripts/progress.py"),
 sh("lesson_blocks", "An unfilled lesson blocks the next check", PR, "perl -pi -e 's/if open_lessons\\(\\):/if False:/' scripts/progress.py"),
 sh("lock_skip", "Lock refuses skipped, empty and constant tests", PR, "perl -pi -e 's/errs \\+= lint_test_file\\(t\\)$/pass/' scripts/integrity.py"),
 sh("lock_green", "Lock refuses a check that already passes", PR, "perl -pi -e 's/if red\\[\"ok\"\\] and not allow_green:/if False:/' scripts/integrity.py"),
 sh("check_needs_lock", "No check before its lock", PR, "perl -0pi -e 's/if not rec:\\n        sys\\.exit/if False:\\n        sys.exit/' scripts/progress.py"),
 sh("tamper_blocks", "A changed locked test blocks the milestone", PR, "perl -pi -e 's/if tampered:$/if False:/' scripts/progress.py"),
 sh("mutant_blocks", "A surviving mutant blocks", PR, "perl -pi -e 's/if mut\\[\"result\"\\] != \"red\":/if False:/' scripts/progress.py"),
 sh("three_attempts", "Three failed checks block", PR, "perl -pi -e 's/^MAX_ATTEMPTS = 3/MAX_ATTEMPTS = 99/' scripts/progress.py"),
 sh("two_reviews", "Two failed reviews block", PR, "perl -pi -e 's/^MAX_REVIEW_FAILS = 2/MAX_REVIEW_FAILS = 99/' scripts/progress.py"),
 sh("min_passed", "A check cannot pass with fewer tests than locked", PR, "perl -pi -e 's/r\\[\"passed\"\\] < rec\\[\"min_passed\"\\]/False/' scripts/progress.py"),
 sh("weak_command", "A check command cannot hide failures", PR, "perl -pi -e 's/bad_cmd or m\\[\"check\"\\] != rec\\[\"check\"\\]/False/' scripts/progress.py"),
 sh("unlock_needs_decision", "A locked test unlocks only with a TEST-CHANGE on main", PR, "perl -pi -e 's/    if not heading:\\n/    if False:\\n/; s/if not heading:/if False:/' scripts/integrity.py"),
 sh("strict_skips", "A check that skips a test fails", "tests/board/test_progress.py", "perl -pi -e 's/if os\\.environ\\.get\\(\"STRICT_CHECKS\"\\) != \"1\":/if True:/' tests/conftest.py"),
 sh("audit_against", "make audit-main catches a lock that differs from main", PR, "perl -pi -e 's/        errs \\+= against\\(.*\\)$/        pass/' scripts/integrity.py"),
 sh("verify_audits", "make verify runs audit and audit-main", S3 + "make_verify_passes", "perl -pi -e 's/^verify: audit audit-main$/verify: audit/' Makefile"),
 sh("feature_map", "audit refuses an incomplete feature map", S3 + "incomplete_feature", "perl -pi -e 's/errs = verify\\(quiet=True\\) \\+ lint_features\\(\\)/errs = verify(quiet=True)/' scripts/integrity.py"),
 sh("board_columns", "The board shows every column", S3 + "board_shows", "perl -pi -e 's/\"reviewing\", //' board/index.html"),
 sh("board_stuck", "The board marks a stuck session", "tests/board/test_board.py", "perl -pi -e 's/STUCK: /SLOW: /' board/index.html"),
 sh("board_banner", "The board shows the data mode", "tests/board/test_board.py", "perl -pi -e 's/fake: \"FAKE DATA\"/fake: \"DATA\"/' board/index.html"),
 sh("board_review", "The board shows each review's verdict", "tests/board/test_board.py", "perl -pi -e 's/review \\$\\{esc\\(m\\.review\\.result\\)\\}/review/' board/index.html"),
 sh("board_refuses_env", "The board server refuses .env", "tests/board/test_board_server.py", "perl -pi -e 's/if not ALLOWED\\.fullmatch\\(path\\):/if False:/; s/if any\\(part\\.startswith.*:/if False:/' scripts/board_server.py"),
 sh("secret_commit", "No commit carries a key", "tests/infra/test_secrets_scan.py", "perl -pi -e 's/problems \\+= scan\\(root, items\\)/pass/' scripts/secrets_scan.py"),
 sh("commit_rule", "Commit small and often; only when verify and the key scan pass; never push", "tests/infra/test_secrets_rules.py", "perl -pi -e 's/^- Never push\\.$//; s/Commit small and often/Commit/' CLAUDE.md"),
 ("decisions_log", "Sessions read the decisions log", "", ""),
]
