#!/usr/bin/env python3
"""Give the hackathon-feedback mission to more made-up live residents (demo showcase).

    DATA_MODE=live python3 scripts/demo_people.py [--count 3]

Creates up to N more made-up live residents in the live community (never a real person),
each with one scheduled live call and the same "Feedback on the Fireworks Nexus Buildathon"
mission as scripts/demo_call.py (4 goals: the hackathon, what she likes about Nexus, what is
frustrating, advice for another builder). Idempotent per name: an existing resident is reused.
Prints each resident id, call id and the call-page command. Refuses outside live mode."""
import argparse
import datetime as dt
import pathlib
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from db import contract  # noqa: E402
from scripts.demo_call import GOALS, PLANNER_MODEL  # noqa: E402

COMMUNITY = "Live Walking Skeleton"
TIMEZONE = "America/Los_Angeles"
# Made-up people only (product rule: no real resident's name or details).
PEOPLE = [
    ("Harold", "Bennett", "Harold", 1944),
    ("Margaret", "Ellis", "Margaret", 1949),
    ("Samuel", "Okafor", "Samuel", 1941),
    ("Dorothy", "Kim", "Dorothy", 1946),
    ("Walter", "Nguyen", "Walter", 1943),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=3, help="how many more residents (default 3)")
    args = parser.parse_args(argv)
    if contract.data_mode() != contract.DataSource.LIVE:
        sys.exit("refusing: demo_people.py needs DATA_MODE=live")
    contract.assert_data_mode()
    now = dt.datetime.now(dt.UTC)
    made = []
    with contract.connect() as conn:
        community = conn.execute(
            "select id from communities where name = %s and data_source = %s",
            [COMMUNITY, contract.DataSource.LIVE]).fetchone()
        if community is None:
            sys.exit("no live community: run scripts/live_resident.py first")
        for first, last, preferred, birth_year in PEOPLE[: args.count]:
            resident = conn.execute(
                "select id from residents where first_name = %s and last_name = %s "
                "and data_source = %s", [first, last, contract.DataSource.LIVE]).fetchone()
            with conn.transaction():
                if resident is None:
                    resident_id = uuid.uuid4()
                    contract.insert(conn, "residents", {
                        "id": resident_id, "community_id": community["id"],
                        "first_name": first, "last_name": last, "preferred_name": preferred,
                        "birth_year": birth_year, "timezone": TIMEZONE, "is_simulated": False})
                else:
                    resident_id = resident["id"]
                call = contract.insert(conn, "calls", {
                    "resident_id": resident_id, "scheduled_at": now,
                    "status": contract.CallStatus.SCHEDULED})
                mission = contract.insert(conn, "missions", {
                    "call_id": call["id"], "resident_id": resident_id,
                    "planned_at": now, "planner_model": PLANNER_MODEL})
                base = uuid.uuid4().int & ~0xFF
                for index, (kind, text, why) in enumerate(GOALS, start=1):
                    contract.insert(conn, "mission_goals", {
                        "id": uuid.UUID(int=base + index),
                        "mission_id": mission["id"], "kind": kind, "text": text, "why": why,
                        "added_by": contract.GoalAddedBy.PLANNER,
                        "status": contract.GoalStatus.OPEN})
            made.append((resident_id, f"{first} {last}", call["id"], mission["id"]))
    for resident_id, name, call_id, mission_id in made:
        print(f"{name}: resident {resident_id}")
        print(f"  call    {call_id}")
        print(f"  mission {mission_id} ({len(GOALS)} goals: Feedback on the Fireworks Nexus Buildathon)")
        print("  page:   DATA_MODE=live .venv/bin/python -m voice.testing.live_call "
              f"--resident {resident_id} --call {call_id} --port 8766")


if __name__ == "__main__":
    main()
