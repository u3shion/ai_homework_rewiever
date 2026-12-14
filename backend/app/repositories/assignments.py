import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import Course, Topic
from app.models.assignments import (
    Assignment,
    AssignmentItem,
    AssignmentRecipient,
    AssignmentTopic,
    CourseCriterion,
    CriterionScore,
    RecipientStatus,
    Review,
    ReviewComment,
    RubricCriterion,
    Submission,
    SubmissionAnswer,
    SubmissionAttachment,
    SubmissionStatus,
)
from app.models.user import User, UserRole


class AssignmentRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_assignment(self, assignment_id: uuid.UUID) -> Assignment | None:
        return await self.db.get(Assignment, assignment_id)

    async def get_by_source_learning_plan_item(
        self, item_id: uuid.UUID
    ) -> Assignment | None:
        return await self.db.scalar(
            select(Assignment).where(
                Assignment.source_learning_plan_item_id == item_id
            )
        )

    async def list_assignments_for_user(self, user: User) -> list[tuple[Assignment, str]]:
        query = select(Assignment, Course.title).join(
            Course, Course.id == Assignment.course_id
        )
        if user.role is UserRole.TEACHER:
            query = query.where(Course.teacher_id == user.id)
        elif user.role is UserRole.STUDENT:
            query = query.join(
                AssignmentRecipient,
                AssignmentRecipient.assignment_id == Assignment.id,
            ).where(AssignmentRecipient.student_id == user.id)
        rows = (await self.db.execute(query.order_by(Assignment.created_at.desc()))).unique().all()
        return [(assignment, course_title) for assignment, course_title in rows]

    async def list_items(self, assignment_id: uuid.UUID) -> list[AssignmentItem]:
        result = await self.db.scalars(
            select(AssignmentItem)
            .where(AssignmentItem.assignment_id == assignment_id)
            .order_by(AssignmentItem.position, AssignmentItem.created_at)
        )
        return list(result)

    async def get_item(self, item_id: uuid.UUID) -> AssignmentItem | None:
        return await self.db.get(AssignmentItem, item_id)

    async def list_criteria(self, assignment_id: uuid.UUID) -> list[RubricCriterion]:
        result = await self.db.scalars(
            select(RubricCriterion)
            .where(RubricCriterion.assignment_id == assignment_id)
            .order_by(RubricCriterion.position, RubricCriterion.created_at)
        )
        return list(result)

    async def get_criterion(self, criterion_id: uuid.UUID) -> RubricCriterion | None:
        return await self.db.get(RubricCriterion, criterion_id)

    async def get_course_criterion(
        self, criterion_id: uuid.UUID
    ) -> CourseCriterion | None:
        return await self.db.get(CourseCriterion, criterion_id)

    async def list_course_criteria(
        self,
        course_id: uuid.UUID,
        *,
        query: str | None,
        limit: int,
    ) -> list[CourseCriterion]:
        statement = select(CourseCriterion).where(CourseCriterion.course_id == course_id)
        if query:
            statement = statement.where(CourseCriterion.title.ilike(f"%{query}%"))
        result = await self.db.scalars(
            statement.order_by(
                CourseCriterion.usage_count.desc(),
                CourseCriterion.updated_at.desc(),
                CourseCriterion.title,
            ).limit(limit)
        )
        return list(result)

    async def list_topics(self, assignment_id: uuid.UUID) -> list[Topic]:
        result = await self.db.scalars(
            select(Topic)
            .join(AssignmentTopic, AssignmentTopic.topic_id == Topic.id)
            .where(AssignmentTopic.assignment_id == assignment_id)
            .order_by(Topic.position, Topic.title)
        )
        return list(result)

    async def get_recipient(
        self, assignment_id: uuid.UUID, student_id: uuid.UUID
    ) -> AssignmentRecipient | None:
        return await self.db.get(AssignmentRecipient, (assignment_id, student_id))

    async def list_recipients(
        self, assignment_id: uuid.UUID
    ) -> list[tuple[AssignmentRecipient, User]]:
        rows = (
            await self.db.execute(
                select(AssignmentRecipient, User)
                .join(User, User.id == AssignmentRecipient.student_id)
                .where(AssignmentRecipient.assignment_id == assignment_id)
                .order_by(User.full_name)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def get_submission(self, submission_id: uuid.UUID) -> Submission | None:
        return await self.db.get(Submission, submission_id)

    async def list_student_submissions(
        self, assignment_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[Submission]:
        result = await self.db.scalars(
            select(Submission)
            .where(
                Submission.assignment_id == assignment_id,
                Submission.student_id == student_id,
            )
            .order_by(Submission.attempt_number)
        )
        return list(result)

    async def list_assignment_submissions(self, assignment_id: uuid.UUID) -> list[Submission]:
        result = await self.db.scalars(
            select(Submission)
            .where(Submission.assignment_id == assignment_id)
            .order_by(Submission.submitted_at.desc(), Submission.created_at.desc())
        )
        return list(result)

    async def get_draft_submission(
        self, assignment_id: uuid.UUID, student_id: uuid.UUID
    ) -> Submission | None:
        return await self.db.scalar(
            select(Submission).where(
                Submission.assignment_id == assignment_id,
                Submission.student_id == student_id,
                Submission.status == SubmissionStatus.DRAFT,
            )
        )

    async def count_attempts(self, assignment_id: uuid.UUID, student_id: uuid.UUID) -> int:
        count = await self.db.scalar(
            select(func.count(Submission.id)).where(
                Submission.assignment_id == assignment_id,
                Submission.student_id == student_id,
            )
        )
        return int(count or 0)

    async def list_answers(self, submission_id: uuid.UUID) -> list[SubmissionAnswer]:
        result = await self.db.scalars(
            select(SubmissionAnswer)
            .join(AssignmentItem, AssignmentItem.id == SubmissionAnswer.item_id)
            .where(SubmissionAnswer.submission_id == submission_id)
            .order_by(AssignmentItem.position)
        )
        return list(result)

    async def get_answer(
        self, submission_id: uuid.UUID, item_id: uuid.UUID
    ) -> SubmissionAnswer | None:
        return await self.db.scalar(
            select(SubmissionAnswer).where(
                SubmissionAnswer.submission_id == submission_id,
                SubmissionAnswer.item_id == item_id,
            )
        )

    async def get_answer_by_id(self, answer_id: uuid.UUID) -> SubmissionAnswer | None:
        return await self.db.get(SubmissionAnswer, answer_id)

    async def list_attachments(self, submission_id: uuid.UUID) -> list[SubmissionAttachment]:
        result = await self.db.scalars(
            select(SubmissionAttachment)
            .where(SubmissionAttachment.submission_id == submission_id)
            .order_by(SubmissionAttachment.created_at)
        )
        return list(result)

    async def get_attachment(self, attachment_id: uuid.UUID) -> SubmissionAttachment | None:
        return await self.db.get(SubmissionAttachment, attachment_id)

    async def get_review(self, review_id: uuid.UUID) -> Review | None:
        return await self.db.get(Review, review_id)

    async def get_review_by_submission(self, submission_id: uuid.UUID) -> Review | None:
        return await self.db.scalar(select(Review).where(Review.submission_id == submission_id))

    async def list_scores(self, review_id: uuid.UUID) -> list[CriterionScore]:
        result = await self.db.scalars(
            select(CriterionScore)
            .join(RubricCriterion, RubricCriterion.id == CriterionScore.criterion_id)
            .where(CriterionScore.review_id == review_id)
            .order_by(RubricCriterion.position)
        )
        return list(result)

    async def list_comments(self, review_id: uuid.UUID) -> list[ReviewComment]:
        result = await self.db.scalars(
            select(ReviewComment)
            .where(ReviewComment.review_id == review_id)
            .order_by(ReviewComment.created_at, ReviewComment.id)
        )
        return list(result)

    async def get_comment(self, comment_id: uuid.UUID) -> ReviewComment | None:
        return await self.db.get(ReviewComment, comment_id)

    async def recipient_has_submitted(self, assignment_id: uuid.UUID) -> bool:
        count = await self.db.scalar(
            select(func.count(AssignmentRecipient.student_id)).where(
                AssignmentRecipient.assignment_id == assignment_id,
                AssignmentRecipient.status.in_(
                    {
                        RecipientStatus.SUBMITTED,
                        RecipientStatus.IN_REVIEW,
                        RecipientStatus.CHANGES_REQUESTED,
                        RecipientStatus.GRADED,
                    }
                ),
            )
        )
        return bool(count)
