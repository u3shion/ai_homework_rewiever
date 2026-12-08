from fastapi import APIRouter

from app.api.deps import DbSession, TeacherUser
from app.repositories.identity import IdentityRepository
from app.schemas.user import UserRead

router = APIRouter()


@router.get("/me/students", response_model=list[UserRead])
async def my_students(teacher: TeacherUser, db: DbSession) -> list[UserRead]:
    return await IdentityRepository(db).list_teacher_students(teacher.id)
