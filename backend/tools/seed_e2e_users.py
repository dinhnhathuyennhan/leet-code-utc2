"""Seed ephemeral admin/teacher accounts for the GitHub Actions E2E job.

This script refuses to run outside an explicitly marked CI E2E database. It
generates short-lived passwords, stores only bcrypt hashes in PostgreSQL, and
passes credentials to later workflow steps through GITHUB_ENV without printing
them to stdout.
"""

import os
import secrets
import sys
import uuid

from sqlmodel import Session, select

from app.core.database import engine
from app.core.security.passwords import hash_password
from app.models import User


USERS = (
    ("E2E_ADMIN_EMAIL", "e2e-admin@st.utc2.edu.vn", "E2E Admin", 1),
    ("E2E_TEACHER_EMAIL", "e2e-teacher@st.utc2.edu.vn", "E2E Teacher", 2),
)


def main() -> None:
    if (
        os.getenv("CI") != "true"
        or os.getenv("GITHUB_ACTIONS") != "true"
        or os.getenv("E2E_SEED_ENABLED") != "1"
    ):
        raise SystemExit("Refusing to seed: this script is restricted to the CI E2E job.")

    if not os.getenv("GITHUB_ENV"):
        raise SystemExit("GITHUB_ENV is required to pass temporary test credentials safely.")

    db_name = os.getenv("DB_NAME", "")
    if not db_name.lower().startswith(("e2e", "test")):
        raise SystemExit("Refusing to seed: DB_NAME must identify a test database.")
    if os.getenv("DB_SERVER", "").lower() not in {"localhost", "127.0.0.1"}:
        raise SystemExit("Refusing to seed: DB_SERVER must be local to the GitHub runner.")

    credentials: list[tuple[str, str]] = []
    with Session(engine) as session:
        for env_name, email, full_name, role_id in USERS:
            password = secrets.token_urlsafe(32)
            existing = session.exec(select(User).where(User.email == email)).first()
            if existing is None:
                user = User(
                    user_id=uuid.uuid4(),
                    full_name=full_name,
                    email=email,
                    hashed_password=hash_password(password),
                    must_change_password=False,
                    role_id=role_id,
                    is_active=True,
                )
                session.add(user)
            else:
                existing.hashed_password = hash_password(password)
                existing.must_change_password = False
                existing.role_id = role_id
                existing.is_active = True
            credentials.extend(((env_name, email), (env_name.replace("EMAIL", "PASSWORD"), password)))

        session.commit()

    env_path = os.environ["GITHUB_ENV"]
    with open(env_path, "a", encoding="utf-8") as env_file:
        for name, value in credentials:
            env_file.write(f"{name}={value}\n")

    # Register generated values for log redaction. No credential is printed.
    for _, password in credentials[1::2]:
        print(f"::add-mask::{password}")
    print("Seeded 2 ephemeral E2E accounts.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Avoid exception details containing SQL parameters or connection strings.
        print("E2E account seeding failed; details were suppressed to protect credentials.", file=sys.stderr)
        raise SystemExit(1) from None
