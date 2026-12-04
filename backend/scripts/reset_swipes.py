"""Reset swipe history so the suggestion deck shows project cards again.

Useful while demoing/testing: once every project has been swiped the feed is
empty by design. This deletes the swipe rows for one account (matches and
owner decisions are untouched).

    cd backend
    .venv\\Scripts\\python.exe scripts\\reset_swipes.py --email rahul@example.com

Options:
    --user-id N        reset by id instead of email
    --direction right  only right (or left / saved) swipes
    --dry-run          count what would be deleted, change nothing
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import delete, func, select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import SessionLocal  # noqa: E402
from app.models import Swipe, User  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--email", help="account email")
    who.add_argument("--user-id", type=int, help="account id")
    parser.add_argument(
        "--direction",
        choices=("right", "left", "saved"),
        help="only clear this swipe direction",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.email:
            user = db.execute(
                select(User).where(func.lower(User.email) == args.email.lower())
            ).scalar_one_or_none()
        else:
            user = db.get(User, args.user_id)
        if user is None:
            print("No such account.")
            return 1

        condition = [Swipe.user_id == user.id]
        if args.direction:
            condition.append(Swipe.direction == args.direction)

        total = db.execute(
            select(func.count(Swipe.id)).where(*condition)
        ).scalar_one()
        label = f"{user.name} <{user.email}> (id {user.id})"
        scope = f"{args.direction} swipes" if args.direction else "swipes"
        if args.dry_run:
            print(f"{label}: would delete {total} {scope}.")
            return 0

        db.execute(delete(Swipe).where(*condition))
        db.commit()
        print(f"{label}: deleted {total} {scope}. The deck is refilled.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
