"""Grant or revoke platform rights (ops only): python scripts/make_admin.py user@example.com [--support] [--revoke]

Without --support the user becomes a platform admin (read + write); with --support a read-only platform support user
(dashboard, feedback inbox, read-only club drill-down; ADR-0027). These flags are only ever set server-side.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sqlalchemy as sa  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import User  # noqa: E402
from app.db.session import create_db_engine, create_session_factory, session_scope  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true")
    parser.add_argument("--support", action="store_true", help="read-only platform support instead of platform admin")
    args = parser.parse_args()
    # Only the database settings are needed (DATABASE_URL / DATABASE_AUTH), like Alembic.
    engine = create_db_engine(get_settings())
    with session_scope(create_session_factory(engine)) as session:
        users = list(session.scalars(sa.select(User).where(sa.func.lower(User.email) == args.email.lower())))
        if not users:
            print("No user with that email has signed in yet", file=sys.stderr)
            return 1
        role = "platform support" if args.support else "platform admin"
        for user in users:
            if args.support:
                user.is_platform_support = not args.revoke
            else:
                user.is_platform_admin = not args.revoke
        print(f"{'Revoked' if args.revoke else 'Granted'} {role} for {len(users)} user(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
