import argparse
import asyncio
import getpass

from app.db.session import AsyncSessionFactory
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.identity import IdentityService


async def create_admin(email: str, full_name: str, password: str) -> None:
    async with AsyncSessionFactory() as db:
        user = await IdentityService(db).create_user(
            UserCreate(
                email=email,
                full_name=full_name,
                password=password,
                role=UserRole.ADMIN,
            ),
            actor_user_id=None,
        )
        print(f"Created administrator {user.email} ({user.id})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the first Edulens administrator")
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Password (at least 10 characters): ")
    asyncio.run(create_admin(args.email, args.full_name, password))


if __name__ == "__main__":
    main()
