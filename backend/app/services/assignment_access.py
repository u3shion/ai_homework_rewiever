import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError
from app.models.academic import Course
from app.models.assignments import Assignment, AssignmentStatus, Review, Submission
from app.models.user import User, UserRole
from app.repositories.academic import AcademicRepository
from app.repositories.assignments import AssignmentRepository


class AssignmentAccess:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.academic_repo = AcademicRepository(db)
        self.repo = AssignmentRepository(db)

    async def get_assignment(self, assignment_id: uuid.UUID) -> Assignment:
        assignment = await self.repo.get_assignment(assignment_id)
        if not assignment:
            raise ResourceNotFoundError("Assignment not found")
        return assignment

    async def get_course(self, assignment: Assignment) -> Course:
        course = await self.academic_repo.get_course(assignment.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        return course

    async def require_manage_assignment(self, assignment_id: uuid.UUID, actor: User) -> Assignment:
        assignment = await self.get_assignment(assignment_id)
        course = await self.get_course(assignment)
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("Only the course teacher can change this assignment")
        return assignment

    async def require_view_assignment(self, assignment_id: uuid.UUID, actor: User) -> Assignment:
        assignment = await self.get_assignment(assignment_id)
        course = await self.get_course(assignment)
        if actor.role is UserRole.ADMIN or course.teacher_id == actor.id:
            return assignment
        recipient = await self.repo.get_recipient(assignment.id, actor.id)
        if (
            actor.role is UserRole.STUDENT
            and recipient
            and assignment.status in {
                AssignmentStatus.PUBLISHED,
                AssignmentStatus.CLOSED,
                AssignmentStatus.ARCHIVED,
            }
        ):
            return assignment
        raise PermissionDeniedError("You do not have access to this assignment")

    async def get_submission(self, submission_id: uuid.UUID) -> Submission:
        submission = await self.repo.get_submission(submission_id)
        if not submission:
            raise ResourceNotFoundError("Submission not found")
        return submission

    async def require_view_submission(
        self, submission_id: uuid.UUID, actor: User
    ) -> tuple[Submission, Assignment]:
        submission = await self.get_submission(submission_id)
        assignment = await self.get_assignment(submission.assignment_id)
        course = await self.get_course(assignment)
        if (
            actor.role is UserRole.ADMIN
            or course.teacher_id == actor.id
            or submission.student_id == actor.id
        ):
            return submission, assignment
        raise PermissionDeniedError("You do not have access to this submission")

    async def require_manage_submission(
        self, submission_id: uuid.UUID, actor: User
    ) -> tuple[Submission, Assignment]:
        submission = await self.get_submission(submission_id)
        assignment = await self.require_manage_assignment(submission.assignment_id, actor)
        return submission, assignment

    async def get_review(self, review_id: uuid.UUID) -> Review:
        review = await self.repo.get_review(review_id)
        if not review:
            raise ResourceNotFoundError("Review not found")
        return review

    async def require_manage_review(
        self, review_id: uuid.UUID, actor: User
    ) -> tuple[Review, Submission, Assignment]:
        review = await self.get_review(review_id)
        submission, assignment = await self.require_manage_submission(review.submission_id, actor)
        return review, submission, assignment
