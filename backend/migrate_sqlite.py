"""Copy a local SQLite installation and its certificate uploads to PostgreSQL.

Set DATABASE_URL to the destination first, then run ``python -m backend.migrate_sqlite``.
The destination must be empty; the source database and uploads are left untouched.
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from .config import Config
from .db import Database

TABLES = (
    "users", "candidate", "recruiter", "admin", "job", "submission", "evidence",
    "stored_file", "proof_score", "shortlist", "contact_request", "audit_log",
    "system_config", "notification", "assessment_attempt", "profile_view",
    "job_application", "candidate_message",
)


def migrate(source_path, upload_dir, target: Database):
    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    try:
        existing_tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "users" not in existing_tables:
            raise RuntimeError(f"No ProofHire SQLite database found at {source_path}")
        target.init_schema()
        with target.session(write=True) as session:
            for table in TABLES:
                if session.conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()["n"]:
                    raise RuntimeError("PostgreSQL already contains ProofHire data; migration only accepts an empty destination")

            for table in TABLES:
                if table not in existing_tables:
                    continue
                rows = source.execute(f'SELECT * FROM "{table}"').fetchall()
                for item in rows:
                    row = dict(item)
                    if table == "evidence" and row.get("file_ref") and "stored_file" not in existing_tables:
                        # Older releases kept certificate bytes under instance/uploads.
                        path = upload_dir / row["file_ref"]
                        if not path.is_file():
                            raise RuntimeError(f"Missing certificate file {path}; migration stopped without committing")
                        session.conn.execute("INSERT INTO stored_file(file_ref,data) VALUES (?,?)",
                                             (row["file_ref"], path.read_bytes()))
                    columns = list(row)
                    marks = ",".join("?" for _ in columns)
                    names = ",".join(f'"{col}"' for col in columns)
                    session.conn.execute(f'INSERT INTO "{table}" ({names}) VALUES ({marks})', tuple(row.values()))
        return True
    finally:
        source.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", help="source SQLite file (defaults to PROOFHIRE_INSTANCE/proofhire.db)")
    parser.add_argument("--uploads", help="legacy upload folder (defaults to PROOFHIRE_INSTANCE/uploads)")
    args = parser.parse_args()
    cfg = Config.from_env().finalize()
    if not cfg.database_url:
        raise SystemExit("Set DATABASE_URL to the destination PostgreSQL database first")
    db_path = args.sqlite or cfg.db_path
    uploads = Path(args.uploads or cfg.upload_dir)
    migrate(db_path, uploads, Database(url=cfg.database_url))
    print(f"Migration completed from {db_path}. The SQLite database was not changed.")


if __name__ == "__main__":
    main()
