#!/usr/bin/env python3
"""Make a fresh demo call with its mission for the live resident (the hackathon feedback call).

    DATA_MODE=live python3 scripts/demo_call.py [--resident ID]

Inserts one scheduled live call for the resident (the live resident from
scripts/live_resident.py when --resident is not given) and its mission: a short checklist of
product-feedback goals about the hackathon and Fireworks Nexus. The companion's brief picks
the first open goal as its one gentle intention, and the director may steer to a goal once.
Prints the call id and the command that starts the call page. Refuses outside live mode."""
import argparse
import datetime as dt
import pathlib
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from db import contract  # noqa: E402

PLANNER_MODEL = "demo-feedback-v1"

# (kind, text, why). The brief shows one at a time; keep each short and natural to ask.
GOALS = [
    (contract.GoalKind.FOLLOWUP,
     "How the hackathon has been going and what she has been building",
     "Demo mission: product feedback on the hackathon experience"),
    (contract.GoalKind.FOLLOWUP,
     "How she has been using Fireworks Nexus, and what she likes about it",
     "Demo mission: product feedback on Fireworks Nexus"),
    (contract.GoalKind.FOLLOWUP,
     "What has been frustrating or slow with Fireworks Nexus, and what she would change",
     "Demo mission: product feedback on Fireworks Nexus"),
    (contract.GoalKind.SOCIAL,
     "What she would tell another builder trying Fireworks Nexus for the first time",
     "Demo mission: product feedback on Fireworks Nexus"),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--resident", default=None, help="live resident id (default: the live one)")
    args = parser.parse_args(argv)
    if contract.data_mode() != contract.DataSource.LIVE:
        sys.exit("refusing: demo_call.py needs DATA_MODE=live")
    contract.assert_data_mode()
    with contract.connect() as conn:
        if args.resident:
            resident = conn.execute(
                "select id, first_name from residents where id = %s and data_source = %s",
                [args.resident, contract.DataSource.LIVE]).fetchone()
        else:
            resident = conn.execute(
                "select id, first_name from residents where data_source = %s"
                " order by created_at, id limit 1", [contract.DataSource.LIVE]).fetchone()
        if resident is None:
            sys.exit("no live resident: run scripts/live_resident.py first")
        now = dt.datetime.now(dt.UTC)
        with conn.transaction():
            call = contract.insert(conn, "calls", {
                "resident_id": resident["id"], "scheduled_at": now,
                "status": contract.CallStatus.SCHEDULED})
            mission = contract.insert(conn, "missions", {
                "call_id": call["id"], "resident_id": resident["id"],
                "planned_at": now, "planner_model": PLANNER_MODEL})
            # ids in ascending order, so the goals come back from the database in this order
            # (the brief picks the first open goal; the dashboard lists them by id too)
            base = uuid.uuid4().int & ~0xFF
            for index, (kind, text, why) in enumerate(GOALS, start=1):
                contract.insert(conn, "mission_goals", {
                    "id": uuid.UUID(int=base + index),
                    "mission_id": mission["id"], "kind": kind, "text": text, "why": why,
                    "added_by": contract.GoalAddedBy.PLANNER,
                    "status": contract.GoalStatus.OPEN})
    print(f"resident {resident['id']} ({resident['first_name']})")
    print(f"call     {call['id']}")
    print(f"mission  {mission['id']} ({len(GOALS)} goals)")
    print("\nStart the call page with:\n"
          f"  DATA_MODE=live .venv/bin/python -m voice.testing.live_call "
          f"--resident {resident['id']} --call {call['id']} --port 8766")


if __name__ == "__main__":
    main()
