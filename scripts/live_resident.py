#!/usr/bin/env python3
"""Create the made-up live resident the one live call (milestone 06) belongs to.

    DATA_MODE=live python3 scripts/live_resident.py

Inserts one live community and one live resident into `companion` (data_source = live) and
prints the resident id. Idempotent: if the live resident already exists it prints its id and
inserts nothing. Refuses outside live mode. The name is made up; no real person's details.
"""
import pathlib
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from db import contract  # noqa: E402

COMMUNITY = "Live Walking Skeleton"
FIRST_NAME, LAST_NAME, PREFERRED = "Howard", "Cohort", "Howard"
BIRTH_YEAR, TIMEZONE = 1948, "America/Los_Angeles"


def main():
    if contract.data_mode() != contract.DataSource.LIVE:
        sys.exit("refusing: live_resident.py needs DATA_MODE=live")
    contract.assert_data_mode()
    with contract.connect() as conn:
        with conn.transaction():
            community = conn.execute(
                "select id from communities where name = %s and data_source = %s",
                [COMMUNITY, contract.DataSource.LIVE]).fetchone()
            if community is None:
                community_id = uuid.uuid4()
                contract.insert(conn, "communities", {
                    "id": community_id, "name": COMMUNITY, "timezone": TIMEZONE})
            else:
                community_id = community["id"]
            resident = conn.execute(
                "select id from residents where first_name = %s and last_name = %s "
                "and data_source = %s",
                [FIRST_NAME, LAST_NAME, contract.DataSource.LIVE]).fetchone()
            if resident is None:
                resident_id = uuid.uuid4()
                contract.insert(conn, "residents", {
                    "id": resident_id, "community_id": community_id, "first_name": FIRST_NAME,
                    "last_name": LAST_NAME, "preferred_name": PREFERRED,
                    "birth_year": BIRTH_YEAR, "timezone": TIMEZONE, "is_simulated": False})
            else:
                resident_id = resident["id"]
    print(f"live resident {resident_id}: {FIRST_NAME} {LAST_NAME}")


if __name__ == "__main__":
    main()
