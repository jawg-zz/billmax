"""Reset a staff user's password, optionally creating an admin account.

Usage:
    python -m app.reset_password --email admin@example.com --password newpass
    python -m app.reset_password --email admin@example.com --password newpass --create

When ``--create`` is supplied and the user does not exist, an active, verified
superuser with the ``admin`` role is created in the first organization.
"""

import argparse
import asyncio
import sys

from sqlalchemy import func, select

from app.database import async_session
from app.models.organization import Organization
from app.models.user import User
from app.utils.security import hash_password


async def reset_password(email, password, create=False, session_factory=None):
    """Reset ``email``'s password. Returns 0 on success, 1 on failure."""
    factory = session_factory or async_session
    normalized = email.strip().lower()

    async with factory() as db:
        result = await db.execute(
            select(User).where(func.lower(User.email) == normalized).limit(1)
        )
        user = result.scalars().first()

        if user is None:
            if not create:
                print(
                    f"Error: no user found with email '{email}'. "
                    "Re-run with --create to create an admin account."
                )
                return 1

            org_result = await db.execute(
                select(Organization).order_by(Organization.created_at).limit(1)
            )
            organization = org_result.scalars().first()
            if organization is None:
                print(
                    "Error: cannot create user — no organization exists yet. "
                    "Seed the database or create an organization first."
                )
                return 1

            user = User(
                email=normalized,
                hashed_password=hash_password(password),
                is_active=True,
                is_superuser=True,
                is_verified=True,
                role="admin",
                organization_id=organization.id,
            )
            db.add(user)
            await db.commit()
            print(
                f"Created active admin user '{normalized}' "
                f"in organization '{organization.name}'."
            )
            return 0

        user.hashed_password = hash_password(password)
        user.is_active = True
        user.is_verified = True
        await db.commit()
        print(
            f"Password reset for '{user.email}' "
            f"(active={user.is_active}, verified={user.is_verified}, "
            f"superuser={user.is_superuser})."
        )
        return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Reset a BillMax user's password or create an admin account."
    )
    parser.add_argument("--email", required=True, help="Email address of the user.")
    parser.add_argument("--password", required=True, help="New password to set.")
    parser.add_argument(
        "--create",
        action="store_true",
        help="Create an active admin user if the email does not exist.",
    )
    args = parser.parse_args(argv)

    try:
        return asyncio.run(
            reset_password(args.email, args.password, create=args.create)
        )
    except Exception as exc:  # noqa: BLE001 - surface any DB failure as non-zero
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
