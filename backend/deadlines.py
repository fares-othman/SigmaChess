"""Run separately to settle expired games even if all clients disconnect."""

import argparse
import time
from .api import expire, load, now
from .database import db, one


def settle_due(limit=100):
    count = 0
    for _ in range(limit):
        with db() as c:
            game = one(
                c,
                """SELECT game_id FROM games WHERE state='playing' AND deadline<=NOW(3)
                        ORDER BY deadline LIMIT 1 FOR UPDATE SKIP LOCKED""",
            )
            if not game:
                break
            seat = one(
                c,
                "SELECT user_id FROM game_seats WHERE game_id=%s AND user_id IS NOT NULL LIMIT 1",
                (game["game_id"],),
            )
            if not seat:
                raise RuntimeError("Active match missing an account seat")
            g, seats, b = load(c, game["game_id"], seat["user_id"])
            count += int(expire(c, g, seats, b, now(c)))
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        completed = settle_due()
        if args.once:
            print(f"Settled {completed} games")
            break
        if completed < 100:
            time.sleep(0.5)
