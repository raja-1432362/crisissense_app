"""Admin CLI.  python -m app.manage create-user --username bob --password '...' --role operator [--mfa]
                python -m app.manage simulate"""
from __future__ import annotations

import argparse
import json

from .db import Base, SessionLocal, engine
from .seed import create_user
from .services.simulation import run_simulation


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("--username", required=True)
    c.add_argument("--password", required=True)
    c.add_argument("--role", required=True, choices=["operator", "coordinator", "admin", "auditor"])
    c.add_argument("--mfa", action="store_true", help="enrol TOTP (mandatory for admin outside demo mode)")
    sub.add_parser("simulate")
    a = p.parse_args()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if a.cmd == "create-user":
            u = create_user(db, a.username, a.password, a.role, a.mfa)
            print(f"created {u.username} ({u.role})")
            if u.mfa_secret:
                print(f"TOTP secret (add to an authenticator app, shown once): {u.mfa_secret}")
        else:
            print(json.dumps(run_simulation(db), indent=2))


if __name__ == "__main__":
    main()
