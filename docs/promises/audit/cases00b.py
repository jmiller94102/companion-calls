CASES = [
    ("live_unmarked", "make verify leaves hosted services to verify-live",
     "tests/infra/test_00_promises.py",
     "perl -pi -e 's/^pytestmark = pytest.mark.live$/pytestmark = []/' tests/infra/test_00_connections.py"),
]
