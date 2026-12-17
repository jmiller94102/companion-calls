# Milestone 05: the non-live promises. The live-path promises are deferred (see docs/promises/05.md).
T = "tests/test_validate_gate.py -k "
CK = T + '"check_sh_validate_refuses_outside_live and {}"'
DM = T + '"demo_sh_refuses_outside_live and {}"'
GUARD = T + "calls_the_data_mode_guard_first"
NO_MODE_CHECK = ("perl -0pi -e 's/if \\[ \"\\$mode\" != \"live\" \\]; then\\n"
                 "  echo \"refusing: --validate needs DATA_MODE=live \\(now \\$mode\\)\" >&2\\n"
                 "  exit 1\\nfi\\n//' scripts/check.sh")
DEMO_EXIT_0 = [("scripts/demo.sh",
                "  echo \"refusing: demo.sh needs DATA_MODE=live (now $mode)\" >&2\n  exit 1",
                "  echo \"refusing: demo.sh needs DATA_MODE=live (now $mode)\" >&2\n  exit 0")]
CASES = [
    ("check_fake", "check.sh --validate exits non-zero under DATA_MODE=fake", CK.format("fake"), NO_MODE_CHECK),
    ("check_sim", "check.sh --validate exits non-zero under DATA_MODE=sim", CK.format("sim"), NO_MODE_CHECK),
    ("check_other", "check.sh --validate refuses any mode other than live", CK.format("demo"), NO_MODE_CHECK),
    ("check_message", "check.sh --validate's refusal names the mode it needs and the mode it saw",
     CK.format("fake"), [("scripts/check.sh", "refusing: --validate needs DATA_MODE=live",
                         "refusing: --validate needs live")]),
    ("demo_fake", "demo.sh exits non-zero under DATA_MODE=fake", DM.format("fake"), DEMO_EXIT_0),
    ("demo_sim", "demo.sh exits non-zero under DATA_MODE=sim", DM.format("sim"), DEMO_EXIT_0),
    ("demo_other", "demo.sh refuses any mode other than live", DM.format("demo"), DEMO_EXIT_0),
    ("demo_message", "demo.sh's refusal names the mode it needs and the mode it saw",
     DM.format("fake"), [("scripts/demo.sh", "refusing: demo.sh needs DATA_MODE=live",
                         "refusing: demo.sh needs live")]),
    ("demo_guard", "demo.sh calls assert_data_mode from db/contract.py first",
     GUARD, [("scripts/demo.sh",
              "python3 -c 'from db import contract; contract.assert_data_mode(\"live\")'", "true")]),
]
