"""Create accounts or reset passwords from the command line.

Run from the repo root on the machine that runs stagix:

    uv run python tools/accounts.py create alice bob     # new accounts with generated passwords
    uv run python tools/accounts.py reset alice          # a new generated password for an existing account
    uv run python tools/accounts.py list

This is for setting up the first accounts and for recovery when nobody can sign
in. Day to day, people are added in the web interface and get an invite link.
Passwords are printed once and stored only as hashes.
"""
import secrets
import sys

from sqlalchemy import create_engine, text

from stagix.config import get_settings
from stagix.orchestrator.accounts import hash_password, normalise, valid_login


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("create", "reset", "list") or (argv[0] != "list" and len(argv) < 2):
        print(__doc__)
        return 2
    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:
        if argv[0] == "list":
            for login, ready, seen in conn.execute(text("select login, password_hash is not null, last_sign_in_at from accounts order by login")):
                print(f"{login:<24} {'ready' if ready else 'waiting for invite':<20} last sign-in: {seen or 'never'}")
            return 0
        for raw in argv[1:]:
            login = normalise(raw)
            if not valid_login(login):
                print(f"{raw}: not a valid sign-in name")
                return 1
            exists = conn.execute(text("select 1 from accounts where login = :l"), {"l": login}).scalar()
            if argv[0] == "create" and exists:
                print(f"{login}: already exists (use reset)")
                continue
            if argv[0] == "reset" and not exists:
                print(f"{login}: no such account")
                continue
            password = secrets.token_urlsafe(9)
            values = {"l": login, "h": hash_password(password)}
            if exists:
                conn.execute(text("update accounts set password_hash = :h, invite_hash = null, invite_expires_at = null where login = :l"), values)
            else:
                conn.execute(text("insert into accounts (login, password_hash) values (:l, :h)"), values)
            print(f"{login:<24} {password}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
