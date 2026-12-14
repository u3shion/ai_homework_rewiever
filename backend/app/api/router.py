from fastapi import APIRouter

from app.api.routes import (
    admin,
    assignments,
    auth,
    boards,
    courses,
    dashboard,
    health,
    jobs,
    learning_plans,
    lessons,
    reviews,
    subjects,
    submissions,
    teachers,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(teachers.router, prefix="/teachers", tags=["teachers"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(subjects.router, prefix="/subjects", tags=["subjects"])
api_router.include_router(courses.router, prefix="/courses", tags=["courses"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(lessons.router, prefix="/lessons", tags=["lessons"])
api_router.include_router(assignments.router, prefix="/assignments", tags=["assignments"])
api_router.include_router(boards.router, prefix="/boards", tags=["boards"])
api_router.include_router(submissions.router, prefix="/submissions", tags=["submissions"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(
    learning_plans.router,
    prefix="/learning-plans",
    tags=["learning-plans"],
)
