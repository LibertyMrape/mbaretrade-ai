"""Admin CLI for the user store. Passwords are read with getpass (never argv, never echoed).

    cd backend
    python -m app.auth.cli create-user --email you@example.com --name "Your Name"
    python -m app.auth.cli reset-password --email you@example.com

Uses ``AUTH_DB_PATH`` (default ``<repo>/data/mbaretrade.db``).
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from .audit import ensure_handler
from .config import AuthSettings
from .service import AuthError, AuthService


def _read_password() -> str | None:
    first = getpass.getpass("New password: ")
    second = getpass.getpass("Repeat password: ")
    if first != second:
        print("Passwords do not match.", file=sys.stderr)
        return None
    return first


def main(argv: list[str] | None = None, settings: AuthSettings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.auth.cli", description="MbareTrade AI user admin")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user", help="create a user (prompts for the password)")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    r = sub.add_parser("reset-password", help="set a new password, revoke all sessions, clear lockout")
    r.add_argument("--email", required=True)
    args = parser.parse_args(argv)

    ensure_handler()
    service = AuthService(settings or AuthSettings.from_env(os.environ))
    password = _read_password()
    if password is None:
        return 2
    try:
        if args.cmd == "create-user":
            user = service.create_user(args.email, args.name, password)
            service.audit("user_created_cli", ts=service.now, ip="cli", user_id=user.id)
            print(f"Created user {user.id}.")
        else:
            user = service.reset_password(args.email, password)
            service.audit("password_reset_cli", ts=service.now, ip="cli", user_id=user.id)
            print(f"Password reset for user {user.id}; all sessions revoked.")
    except AuthError as e:
        print(f"Error ({e.code}): {e.detail}", file=sys.stderr)
        return 1
    except ValueError as e:  # PolicyError from reset_password's email check
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
