from fastapi import APIRouter

from app.api.deps import DbSession, StudentUser, TeacherUser
from app.schemas.dashboard import StudentDashboard, TeacherDashboard
from app.services.dashboard import DashboardService

router = APIRouter()


@router.get("/student", response_model=StudentDashboard)
async def student_dashboard(
    student: StudentUser, db: DbSession
) -> StudentDashboard:
    return await DashboardService(db).for_student(student.id)


@router.get("/teacher", response_model=TeacherDashboard)
async def teacher_dashboard(
    teacher: TeacherUser, db: DbSession
) -> TeacherDashboard:
    return await DashboardService(db).for_teacher(teacher.id)
