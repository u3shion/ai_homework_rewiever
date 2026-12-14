from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.demo.seed import (
    DEMO_COURSE_TITLE,
    DEMO_STUDENT_EMAIL,
    DEMO_TEACHER_EMAIL,
    seed_demo_data,
)
from app.models.academic import Course
from app.models.assignments import Assignment
from app.models.user import User
from app.services.dashboard import DashboardService
from app.services.mastery import MasteryService


async def test_demo_seed_is_complete_and_idempotent(db: AsyncSession) -> None:
    password = "DemoTest123!"
    first = await seed_demo_data(db, password=password)
    second = await seed_demo_data(db, password=password)

    assert first.created is True
    assert second.created is False
    assert second.teacher_id == first.teacher_id
    assert second.student_id == first.student_id
    assert second.course_id == first.course_id
    assert second.lesson_id == first.lesson_id
    assert second.active_assignment_id == first.active_assignment_id
    assert second.learning_plan_id == first.learning_plan_id
    assert second.board_id == first.board_id

    course_count = await db.scalar(
        select(func.count(Course.id)).where(Course.title == DEMO_COURSE_TITLE)
    )
    assert course_count == 1
    teacher = await db.scalar(select(User).where(User.email == DEMO_TEACHER_EMAIL))
    student = await db.scalar(select(User).where(User.email == DEMO_STUDENT_EMAIL))
    assert teacher is not None
    assert student is not None
    assert verify_password(password, teacher.password_hash)
    assert verify_password(password, student.password_hash)
    teacher_course_count = await db.scalar(
        select(func.count(Course.id)).where(Course.teacher_id == teacher.id)
    )
    assignment_count = await db.scalar(
        select(func.count(Assignment.id)).where(Assignment.created_by_id == teacher.id)
    )
    assert teacher_course_count == 3
    assert assignment_count == 8

    student_dashboard = await DashboardService(db).for_student(student.id)
    assert student_dashboard.summary.course_count == 3
    assert student_dashboard.summary.upcoming_lesson_count == 5
    assert student_dashboard.summary.pending_assignment_count == 3
    assert student_dashboard.summary.learning_plan_item_count == 2
    assert sum(course.board_count for course in student_dashboard.courses) == 1

    teacher_dashboard = await DashboardService(db).for_teacher(teacher.id)
    assert teacher_dashboard.summary.course_count == 3
    assert teacher_dashboard.summary.student_count == 1
    assert teacher_dashboard.summary.upcoming_lesson_count == 5

    mastery = await MasteryService(db).get_student_profile(
        first.course_id, first.student_id, teacher
    )
    assert mastery.overall_score is not None
    assert len(mastery.topics) == 2
    assert sum(topic.evidence_count for topic in mastery.topics) == 3
