def e(key, promise, path, old, new, tests):
    return (key, promise, tests, [(path, old, new)])
def sh(key, promise, tests, cmd):
    return (key, promise, tests, cmd)
CASES = [
 sh("runner_agent", "The milestone-runner agent exists with its header",
    "tests/infra/test_03_harness.py -k skills_and_agents",
    "perl -pi -e 's/^name: milestone-runner$/name: x/' .claude/agents/milestone-runner.md"),
 e("board_local", "The board server listens on this Mac only", "scripts/board_server.py",
   'ThreadingHTTPServer(("127.0.0.1", port)', 'ThreadingHTTPServer(("0.0.0.0", port)',
   "tests/board/test_03_promises.py -k listens"),
]
