"""Give the shop a complete recent history:  python seed.py --days 120

On a new database this creates everything. On an existing one it only fills the
stretches of over two hours without a sale, and keeps every sale already there.
"""
import argparse

import numpy as np
from sqlalchemy import text

from database import engine
from migrate import migrate
from store import fill_history

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=float, default=120)
    parser.add_argument("--seed", type=int, default=None, help="repeatable random numbers")
    args = parser.parse_args()
    with engine.connect() as conn:
        migrate(conn)
        conn.commit()
        added = fill_history(conn, args.days, rng=np.random.default_rng(args.seed))
        print(f"Added {added:,} simulated orders.")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("ANALYZE sales_transactions"))
