"""Create the first administrator interactively: ``python -m backend.bootstrap_admin``."""
from __future__ import annotations

import getpass

from .config import Config
from .db import Database
from .repositories import AdminRepository, UserRepository
from .security import EMAIL_RE, hash_password, validate_password
from .services.auth import clean_text


def main() -> int:
    cfg = Config.from_env().finalize()
    db = Database(cfg.db_path, url=cfg.database_url)
    db.init_schema()
    name = clean_text(input("Administrator name: "), "name", 2, 80)
    email = input("Administrator e-mail: ").strip().lower()
    if not EMAIL_RE.fullmatch(email) or len(email) > 254:
        raise SystemExit("Enter a valid e-mail address.")
    password = getpass.getpass("Administrator password (8-128 characters): ")
    validate_password(password)
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")

    # A single database transaction makes first-admin creation atomic and prevents
    # this utility from becoming a way to silently add privileged accounts later.
    with db.session(write=True) as session:
        users = UserRepository(session.conn)
        admins = AdminRepository(session.conn)
        if users.search(role="ADMIN", limit=1):
            raise SystemExit("An administrator account already exists; use the admin controls to manage access.")
        if users.find_by_email(email):
            raise SystemExit("That e-mail address already belongs to an account.")
        user_id = users.create(name, email, hash_password(password), "ADMIN")
        admins.create(user_id, ["MANAGE_ACCOUNTS", "MODERATE", "VIEW_AUDIT", "MANAGE_CONFIG"])
    print(f"Created the first administrator account for {email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
