"""python -m sim.run [--days N] [--seeds 7,8] [--starts-on 2026-10-01]

Settings from the environment: SIM_SEED (default 7), SIM_MODEL, OLLAMA_URL (local only).
"""
import argparse
import datetime as dt
import os

from db import contract


def main() -> None:
    contract.assert_data_mode()  # before anything else, so its line comes first
    from sim import day

    parser = argparse.ArgumentParser(prog="python -m sim.run")
    parser.add_argument("--days", type=int, default=1)
    parser.add_argument("--seeds", default=os.environ.get("SIM_SEED") or "7")
    parser.add_argument("--starts-on", type=dt.date.fromisoformat,
                        default=dt.datetime.now(dt.UTC).date())
    args = parser.parse_args()
    with contract.connect() as conn:
        for seed in (int(s) for s in args.seeds.split(",")):
            day.run(conn, seed, args.days, args.starts_on)


if __name__ == "__main__":
    main()
