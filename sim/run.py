"""python -m sim.run [--days N] [--seeds 7,8] [--starts-on 2026-10-01] [--analyze]
                   [--all] [--missions off|on|both] [--assert sim/thresholds.yaml]

Settings from the environment: SIM_SEED (default 7), SIM_MODEL, OLLAMA_URL (local only).

--analyze measures each call as the run goes: call_speech_metrics, speech_baselines and, when
the sustained rule holds, clinician_flags (scoring/flags.py). --assert FILE also runs every
persona named in FILE for every seed and checks the run against the rules in FILE; it prints
`CHECK-RESULT: assertions=N failed=0` only when every assertion passed, and exits non-zero on
the first failure. --all runs every persona for every seed (the seeds in FILE when --assert
is given; --seeds may name any of those locked seeds). --missions off (the default) plans
no missions; on plans a mission before each call and steers to its goals; both runs each
seed and persona twice, on then off.
"""
import argparse
import datetime as dt
import os

import yaml

from db import contract


def read_thresholds(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


class Checks:
    """Counts every assertion; prints each failure as it happens."""

    def __init__(self):
        self.results: list[tuple[bool, str]] = []

    def check(self, ok: bool, what: str) -> bool:
        self.results.append((bool(ok), what))
        if not ok:
            print(f"sim: ASSERTION FAILED: {what}", flush=True)
        return bool(ok)

    @property
    def failed(self) -> int:
        return sum(not ok for ok, _ in self.results)


def check_run(conn, thresholds: dict, seed: int, kind: str, run_id, days: int,
              starts_on: dt.date, checks: Checks, missions_on: bool = False) -> None:
    """The assertions for one (seed, persona, missions) run, against the rules in thresholds
    and the mission rules: an on run plans a mission for every call, covers goals only on
    steer turns, and an off run plans none."""
    from scoring import flags

    rules = thresholds["personas"][kind]
    who = f"seed {seed} {kind}" + (" missions on" if missions_on else " missions off")
    run = conn.execute("select * from sim_runs where id = %s", [run_id]).fetchone()
    checks.check(run["status"] == contract.SimRunStatus.DONE, f"{who}: sim run is done")
    checks.check(bool(run["missions_on"]) == missions_on,
                 f"{who}: sim run missions_on is {missions_on}")
    calls = conn.execute("select id from calls where sim_run_id = %s and status = %s",
                         [run_id, contract.CallStatus.COMPLETED]).fetchall()
    checks.check(len(calls) == days, f"{who}: {days} completed calls (got {len(calls)})")
    ids = [c["id"] for c in calls]
    rows = conn.execute("select * from call_speech_metrics where call_id = any(%s) "
                        "order by call_started_at", [ids]).fetchall()
    checks.check(len(rows) == days, f"{who}: one call_speech_metrics row per call "
                                    f"(got {len(rows)})")
    checks.check(sum(r["quality_ok"] for r in rows) >= days - 1,
                 f"{who}: the calls are usable speech (at most one not quality_ok)")

    resident_id = run["resident_id"]
    base = conn.execute("select * from speech_baselines where resident_id = %s",
                        [resident_id]).fetchall()
    checks.check({b["metric"] for b in base} == set(flags.TRACKED),
                 f"{who}: baselines for the {len(flags.TRACKED)} tracked metrics")
    checks.check(len(base) == len(flags.TRACKED)
                 and all(b["n_calls"] == thresholds["baseline_calls"] for b in base),
                 f"{who}: baseline from the first {thresholds['baseline_calls']} good calls")
    checks.check(bool(base) and all(b["window_start_on"] == starts_on for b in base),
                 f"{who}: baseline starts on the run's first day")
    consent = conn.execute("select * from consents where resident_id = %s and kind = %s",
                           [resident_id, contract.ConsentKind.SPEECH_ANALYSIS]).fetchone()
    checks.check(consent is not None and consent["consented"]
                 and consent["share_with"] == contract.ShareWith.CLINICIAN,
                 f"{who}: simulated resident consents to speech analysis for a clinician")

    planned = conn.execute(
        "select count(*) as n from missions m join calls c on c.id = m.call_id"
        " where c.sim_run_id = %s", [run_id]).fetchone()["n"]
    if not missions_on:
        checks.check(planned == 0, f"{who}: no mission planned when missions are off "
                                   f"(got {planned})")
    else:
        checks.check(planned == days,
                     f"{who}: a mission planned for every call (got {planned} of {days})")
        goals = conn.execute(
            "select count(*) as n from mission_goals g join missions m on m.id = g.mission_id"
            " join calls c on c.id = m.call_id where c.sim_run_id = %s",
            [run_id]).fetchone()["n"]
        checks.check(goals >= days,
                     f"{who}: every mission has at least one goal ({goals} goals, {days} calls)")
        covered = conn.execute(
            "select g.id, g.covered_turn_no from mission_goals g"
            " join missions m on m.id = g.mission_id join calls c on c.id = m.call_id"
            " where c.sim_run_id = %s and g.status = %s",
            [run_id, contract.GoalStatus.COVERED]).fetchall()
        checks.check(len(covered) >= days // 2,
                     f"{who}: at least half the calls cover a goal (got {len(covered)} of {days})")
        on_steer = True
        for goal in covered:
            hit = conn.execute(
                "select 1 from director_moves dm join mission_goals g"
                " on g.id = dm.mission_goal_id join missions m on m.id = g.mission_id"
                " where dm.mission_goal_id = %s and dm.turn_no = %s and dm.move = %s"
                " and m.call_id = dm.call_id",
                [goal["id"], goal["covered_turn_no"], contract.Move.STEER]).fetchone()
            on_steer = on_steer and hit is not None
        checks.check(on_steer, f"{who}: every covered goal names its steer turn")

    raised = conn.execute("select * from clinician_flags where resident_id = %s "
                          "order by created_at", [resident_id]).fetchall()
    checks.check(len(raised) >= rules["min_flags"],
                 f"{who}: at least {rules['min_flags']} clinician flag (got {len(raised)})")
    checks.check(len(raised) <= rules["max_flags"],
                 f"{who}: at most {rules['max_flags']} clinician flags (got {len(raised)})")
    if "flagged_by_day" not in rules or not raised:
        return
    flag = raised[0]
    day_no = (flag["created_at"].astimezone(dt.UTC).date() - starts_on).days + 1
    checks.check(day_no <= rules["flagged_by_day"],
                 f"{who}: flagged by day {rules['flagged_by_day']} (day {day_no})")
    checks.check(flag["weeks_sustained"] >= rules["min_weeks_sustained"],
                 f"{who}: weeks_sustained {flag['weeks_sustained']} "
                 f">= {rules['min_weeks_sustained']}")
    checks.check(len(flag["metrics"]) >= rules["min_metrics_moved"],
                 f"{who}: {len(flag['metrics'])} metrics moved "
                 f">= {rules['min_metrics_moved']}")
    checks.check(set(flag["metrics"]) <= set(flags.TRACKED),
                 f"{who}: only tracked metrics are named")
    quotes = bool(flag["excerpts"])
    for excerpt in flag["excerpts"] or []:
        turn = conn.execute("select text, speaker from turns where call_id = %s "
                            "and turn_no = %s", [excerpt["call_id"], excerpt["turn_no"]]).fetchone()
        quotes = quotes and turn is not None \
            and turn["speaker"] == contract.Speaker.RESIDENT and turn["text"] == excerpt["quote"]
    checks.check(quotes, f"{who}: every excerpt quotes her turn in that call, word for word")
    said = (flag["summary"] or "").lower()
    checks.check("research prototype" in said and "not a diagnosis" in said,
                 f"{who}: summary says research prototype, not a diagnosis")
    checks.check(flag["status"] == contract.FlagStatus.NEW, f"{who}: flag starts new")
    checks.check(flag["data_source"] == contract.data_mode(),
                 f"{who}: flag carries this data mode")


def main() -> None:
    contract.assert_data_mode()  # before anything else, so its line comes first
    from sim import day

    parser = argparse.ArgumentParser(prog="python -m sim.run")
    parser.add_argument("--days", type=int, default=1)
    parser.add_argument("--seeds", default=None)
    parser.add_argument("--starts-on", type=dt.date.fromisoformat,
                        default=dt.datetime.now(dt.UTC).date())
    parser.add_argument("--analyze", action="store_true",
                        help="write call metrics, baselines and clinician flags")
    parser.add_argument("--all", action="store_true",
                        help="every persona for every seed (the seeds in FILE with --assert)")
    parser.add_argument("--missions", choices=("off", "on", "both"), default="off",
                        help="plan missions before calls (both = each run off then on)")
    parser.add_argument("--assert", dest="thresholds", metavar="FILE",
                        help="run the personas in FILE and check its thresholds")
    args = parser.parse_args()
    thresholds = read_thresholds(args.thresholds) if args.thresholds else None
    if args.seeds is None and thresholds:
        seeds = [int(s) for s in thresholds["seeds"]]
    else:
        seeds = [int(s) for s in (args.seeds or os.environ.get("SIM_SEED") or "7").split(",")]
    if thresholds:
        locked_seeds = [int(s) for s in thresholds["seeds"]]
        outside = [s for s in seeds if s not in locked_seeds]
        if outside:
            raise SystemExit(f"sim: seeds {outside} are not among the locked seeds "
                             f"{locked_seeds}")
    analyze = args.analyze or thresholds is not None
    if thresholds:
        kinds = list(thresholds["personas"])
    elif args.all:
        from sim.persona import DECLINE_KINDS
        kinds = list(DECLINE_KINDS)
    else:
        kinds = [None]
    modes = {"off": [False], "on": [True], "both": [True, False]}[args.missions]
    checks = Checks()
    with contract.connect() as conn:
        for seed in seeds:
            for kind in kinds:
                for missions_on in modes:
                    run_id = day.run(conn, seed, args.days, args.starts_on, kind=kind,
                                     analyze=analyze, missions=missions_on)
                    if thresholds:
                        check_run(conn, thresholds, seed, kind, run_id, args.days,
                                  args.starts_on, checks, missions_on=missions_on)
                        if checks.failed:
                            print(f"sim: seed={seed} persona={kind}: {checks.failed} "
                                  "assertion(s) failed")
                            print(f"CHECK-RESULT: assertions={len(checks.results)} "
                                  f"failed={checks.failed}")
                            raise SystemExit(1)
    if thresholds:
        print(f"CHECK-RESULT: assertions={len(checks.results)} failed=0")


if __name__ == "__main__":
    main()
