import argparse
import asyncio
import os

from app.db.session import AsyncSessionFactory
from app.demo.seed import (
    DEMO_STUDENT_EMAIL,
    DEMO_TEACHER_EMAIL,
    seed_demo_data,
)

DEFAULT_DEMO_PASSWORD = "Demo12345!"


async def run(password: str) -> None:
    async with AsyncSessionFactory() as db:
        result = await seed_demo_data(db, password=password)

    action = "Created" if result.created else "Reused"
    print(f"{action} Edulens demo scenario")
    print(f"Teacher: {DEMO_TEACHER_EMAIL} ({result.teacher_id})")
    print(f"Student: {DEMO_STUDENT_EMAIL} ({result.student_id})")
    print("Password for both demo accounts: " + password)
    print(f"Course ID: {result.course_id}")
    print(f"Lesson ID: {result.lesson_id}")
    print(f"Active assignment ID: {result.active_assignment_id}")
    print(f"Learning plan ID: {result.learning_plan_id}")
    print(f"Board ID: {result.board_id}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create an idempotent development demo scenario"
    )
    parser.add_argument(
        "--password",
        default=os.getenv("EDULENS_DEMO_PASSWORD", DEFAULT_DEMO_PASSWORD),
        help="Password for newly created demo accounts",
    )
    args = parser.parse_args()
    asyncio.run(run(args.password))


if __name__ == "__main__":
    main()
