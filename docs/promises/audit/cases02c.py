# Promises in 02's pass rule and the contract that the first case lists never tried.
def e(key, promise, path, old, new, tests):
    return (key, promise, tests, [(path, old, new)])
def sh(key, promise, tests, cmd):
    return (key, promise, tests, cmd)
F = "tests/contract/test_fake_dbs.py "
S = "tests/contract/test_seed.py "
CASES = [
 sh("create_all_four", "All four fake databases exist", "tests/contract/test_02_entry_points.py -k create_all",
    "perl -pi -e 's/for s in \"0abc\"\)/for s in \"0a\")/' scripts/seed.py"),
 e("reset_isolation", "Resetting one database leaves the others unchanged", "scripts/seed.py",
   """        c.execute(f'drop database if exists "{name}" with (force)')\n""",
   """        c.execute(f'drop database if exists "{name}" with (force)')
        others = c.execute("select datname from pg_database where datname like 'companion_fake_scratch%%' and datname <> %s", [name]).fetchall()
        for row in others:
            other = row["datname"] if isinstance(row, dict) else row[0]
            c.execute(f'drop database "{other}" with (force)')\n""",
   F + "-k leaves_the_other"),
 sh("planted_cases", "planted_cases.json lists exactly the seed's planted cases", S + "-k planted_cases",
    "perl -0pi -e 's/\"private_turns\": \[/\"private_turns\": [[\"x\", 1], /' fixtures/dash/planted_cases.json"),
 sh("fa4e_ids", "Every seed id starts fa4e", S + "-k starts_fa4e",
    "perl -0pi -e 's/fa4e/ab4e/' db/seed/fixtures/sim_runs.json"),
 sh("resident_names", "Residents are Test Resident Alpha to Delta", S + "-k obviously_fake",
    "perl -pi -e 's/\"Delta\"/\"Dora\"/' db/seed/fixtures/residents.json"),
]
