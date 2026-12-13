import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password, normalize_email
from app.models.academic import (
    Course,
    CourseEnrollment,
    CourseStatus,
    EnrollmentStatus,
    Lesson,
    LessonParticipant,
    LessonPlanItem,
    LessonTopic,
    LessonTopicGoal,
    ParticipantRole,
    Subject,
    Topic,
)
from app.models.assignments import (
    Assignment,
    AssignmentItem,
    AssignmentItemType,
    AssignmentRecipient,
    AssignmentStatus,
    AssignmentTopic,
    CriterionScore,
    RecipientStatus,
    Review,
    ReviewStatus,
    RubricCriterion,
    Submission,
    SubmissionAnswer,
    SubmissionStatus,
)
from app.models.boards import Board, BoardRevision
from app.models.learning_plans import (
    LearningPlan,
    LearningPlanItem,
    LearningPlanItemKind,
    LearningPlanItemSource,
    LearningPlanItemStatus,
    LearningPlanPriority,
    LearningPlanStatus,
)
from app.models.student_teacher import StudentTeacher
from app.models.user import User, UserRole

DEMO_TEACHER_EMAIL = "demo.teacher@example.com"
DEMO_STUDENT_EMAIL = "demo.student@example.com"
LEGACY_DEMO_TEACHER_EMAIL = "demo.teacher@edulens.local"
LEGACY_DEMO_STUDENT_EMAIL = "demo.student@edulens.local"
DEMO_COURSE_TITLE = "Алгебра · 8 класс — демо"


@dataclass(frozen=True)
class DemoSeedResult:
    created: bool
    teacher_id: uuid.UUID
    student_id: uuid.UUID
    course_id: uuid.UUID
    lesson_id: uuid.UUID | None
    active_assignment_id: uuid.UUID | None
    learning_plan_id: uuid.UUID | None
    board_id: uuid.UUID | None
    teacher_password_set: bool
    student_password_set: bool


async def seed_demo_data(db: AsyncSession, *, password: str) -> DemoSeedResult:
    if settings.is_production:
        raise RuntimeError("Demo data cannot be created in production")
    if len(password) < 10:
        raise ValueError("Demo password must contain at least 10 characters")

    teacher, teacher_created = await _get_or_create_user(
        db,
        email=DEMO_TEACHER_EMAIL,
        full_name="Анна Смирнова",
        role=UserRole.TEACHER,
        password=password,
        legacy_email=LEGACY_DEMO_TEACHER_EMAIL,
    )
    student, student_created = await _get_or_create_user(
        db,
        email=DEMO_STUDENT_EMAIL,
        full_name="Михаил Соколов",
        role=UserRole.STUDENT,
        password=password,
        legacy_email=LEGACY_DEMO_STUDENT_EMAIL,
    )
    existing_course = await db.scalar(
        select(Course).where(
            Course.teacher_id == teacher.id,
            Course.title == DEMO_COURSE_TITLE,
        )
    )
    if existing_course:
        if teacher_created or student_created:
            await db.rollback()
            raise RuntimeError(
                "Existing demo course is missing one of its demo accounts"
            )
        result = await _existing_result(
            db,
            teacher,
            student,
            existing_course,
            teacher_password_set=True,
            student_password_set=True,
        )
        await db.commit()
        return result

    now = datetime.now(UTC)
    try:
        if not await db.get(StudentTeacher, (teacher.id, student.id)):
            db.add(
                StudentTeacher(
                    teacher_id=teacher.id,
                    student_id=student.id,
                    created_by_id=teacher.id,
                )
            )

        subject = Subject(
            owner_id=teacher.id,
            name="Демо: Алгебра",
            description="Демонстрационный предмет Edulens.",
            color="#6366F1",
        )
        db.add(subject)
        await db.flush()
        quadratic_topic = Topic(
            subject_id=subject.id,
            title="Квадратные уравнения",
            description="Дискриминант, корни и проверка решения.",
            position=1,
        )
        vieta_topic = Topic(
            subject_id=subject.id,
            title="Теорема Виета",
            description="Связь корней квадратного уравнения с коэффициентами.",
            position=2,
        )
        db.add_all([quadratic_topic, vieta_topic])
        await db.flush()

        course = Course(
            subject_id=subject.id,
            teacher_id=teacher.id,
            created_by_id=teacher.id,
            title=DEMO_COURSE_TITLE,
            description="Готовый демонстрационный курс для проверки MVP.",
            status=CourseStatus.ACTIVE,
            starts_on=now.date(),
        )
        db.add(course)
        await db.flush()
        db.add(
            CourseEnrollment(
                course_id=course.id,
                student_id=student.id,
                created_by_id=teacher.id,
                status=EnrollmentStatus.ACTIVE,
            )
        )
        await db.flush()

        lesson = await _add_upcoming_lesson(
            db,
            course=course,
            teacher=teacher,
            student=student,
            topics=[quadratic_topic, vieta_topic],
            now=now,
        )
        await _add_graded_assignment(
            db,
            course=course,
            teacher=teacher,
            student=student,
            topic=quadratic_topic,
            title="Диагностика: квадратные уравнения",
            score=Decimal("4.50"),
            occurred_at=now - timedelta(days=35),
        )
        await _add_graded_assignment(
            db,
            course=course,
            teacher=teacher,
            student=student,
            topic=quadratic_topic,
            title="Повторная работа: дискриминант",
            score=Decimal("6.50"),
            occurred_at=now - timedelta(days=14),
        )
        await _add_graded_assignment(
            db,
            course=course,
            teacher=teacher,
            student=student,
            topic=vieta_topic,
            title="Проверочная: теорема Виета",
            score=Decimal("8.50"),
            occurred_at=now - timedelta(days=7),
        )
        active_assignment = await _add_active_assignment(
            db,
            course=course,
            teacher=teacher,
            student=student,
            topic=quadratic_topic,
            now=now,
        )
        plan = await _add_learning_plan(
            db,
            course=course,
            teacher=teacher,
            student=student,
            quadratic_topic=quadratic_topic,
            vieta_topic=vieta_topic,
            now=now,
        )
        board = await _add_board(
            db,
            course=course,
            teacher=teacher,
            student=student,
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return DemoSeedResult(
        created=True,
        teacher_id=teacher.id,
        student_id=student.id,
        course_id=course.id,
        lesson_id=lesson.id,
        active_assignment_id=active_assignment.id,
        learning_plan_id=plan.id,
        board_id=board.id,
        teacher_password_set=True,
        student_password_set=True,
    )


async def _get_or_create_user(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    password: str,
    legacy_email: str,
) -> tuple[User, bool]:
    normalized_email = normalize_email(email)
    user = await db.scalar(select(User).where(User.email == normalized_email))
    if not user:
        user = await db.scalar(
            select(User).where(User.email == normalize_email(legacy_email))
        )
        if user:
            user.email = normalized_email
            await db.flush()
    if user:
        if user.role is not role:
            raise RuntimeError(f"Existing demo account {email} has an unexpected role")
        if not user.is_active:
            raise RuntimeError(f"Existing demo account {email} is inactive")
        user.password_hash = hash_password(password)
        await db.flush()
        return user, False
    user = User(
        email=normalized_email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user, True


async def _existing_result(
    db: AsyncSession,
    teacher: User,
    student: User,
    course: Course,
    *,
    teacher_password_set: bool,
    student_password_set: bool,
) -> DemoSeedResult:
    lesson_id = await db.scalar(
        select(Lesson.id)
        .where(Lesson.course_id == course.id)
        .order_by(Lesson.scheduled_start_at.desc())
        .limit(1)
    )
    active_assignment_id = await db.scalar(
        select(Assignment.id)
        .join(
            AssignmentRecipient,
            AssignmentRecipient.assignment_id == Assignment.id,
        )
        .where(
            Assignment.course_id == course.id,
            AssignmentRecipient.student_id == student.id,
            AssignmentRecipient.status != RecipientStatus.GRADED,
        )
        .order_by(Assignment.created_at.desc())
        .limit(1)
    )
    plan_id = await db.scalar(
        select(LearningPlan.id)
        .where(
            LearningPlan.course_id == course.id,
            LearningPlan.student_id == student.id,
            LearningPlan.status == LearningPlanStatus.PUBLISHED,
        )
        .order_by(LearningPlan.version.desc())
        .limit(1)
    )
    board_id = await db.scalar(
        select(Board.id)
        .where(Board.course_id == course.id, Board.student_id == student.id)
        .order_by(Board.created_at)
        .limit(1)
    )
    return DemoSeedResult(
        created=False,
        teacher_id=teacher.id,
        student_id=student.id,
        course_id=course.id,
        lesson_id=lesson_id,
        active_assignment_id=active_assignment_id,
        learning_plan_id=plan_id,
        board_id=board_id,
        teacher_password_set=teacher_password_set,
        student_password_set=student_password_set,
    )


async def _add_upcoming_lesson(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    topics: list[Topic],
    now: datetime,
) -> Lesson:
    start = now + timedelta(days=1)
    lesson = Lesson(
        course_id=course.id,
        created_by_id=teacher.id,
        title="Разбор ошибок и практика",
        description="Дискриминант, знаки и теорема Виета.",
        scheduled_start_at=start,
        scheduled_end_at=start + timedelta(hours=1),
    )
    db.add(lesson)
    await db.flush()
    db.add_all(
        [
            LessonParticipant(
                lesson_id=lesson.id,
                user_id=teacher.id,
                role=ParticipantRole.TEACHER,
            ),
            LessonParticipant(
                lesson_id=lesson.id,
                user_id=student.id,
                role=ParticipantRole.STUDENT,
            ),
            LessonPlanItem(
                lesson_id=lesson.id,
                title="Повторить формулу дискриминанта",
                position=1,
            ),
            LessonPlanItem(
                lesson_id=lesson.id,
                title="Решить задачи с проверкой корней",
                position=2,
            ),
        ]
    )
    for topic in topics:
        db.add(
            LessonTopic(
                lesson_id=lesson.id,
                topic_id=topic.id,
                goal=LessonTopicGoal.PRACTICE,
            )
        )
    return lesson


async def _add_graded_assignment(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    topic: Topic,
    title: str,
    score: Decimal,
    occurred_at: datetime,
) -> None:
    assignment = Assignment(
        course_id=course.id,
        created_by_id=teacher.id,
        title=title,
        description="Демонстрационная проверенная работа.",
        status=AssignmentStatus.PUBLISHED,
        due_at=occurred_at,
        max_score=Decimal("10.00"),
        max_attempts=1,
        published_at=occurred_at - timedelta(days=2),
    )
    db.add(assignment)
    await db.flush()
    item = AssignmentItem(
        assignment_id=assignment.id,
        item_type=AssignmentItemType.TEXT,
        title="Решение задачи",
        prompt="Решите квадратное уравнение и объясните ход решения.",
        position=1,
        max_score=Decimal("10.00"),
        reference_answer={"text": "Использовать дискриминант или теорему Виета."},
    )
    db.add(item)
    await db.flush()
    criterion = RubricCriterion(
        assignment_id=assignment.id,
        item_id=item.id,
        title="Корректность решения",
        description="Верный метод, вычисления и ответ.",
        guidance="Проверить формулу, знаки и оба корня.",
        position=1,
        max_score=Decimal("10.00"),
    )
    db.add(criterion)
    db.add(AssignmentTopic(assignment_id=assignment.id, topic_id=topic.id))
    db.add(
        AssignmentRecipient(
            assignment_id=assignment.id,
            student_id=student.id,
            status=RecipientStatus.GRADED,
            last_activity_at=occurred_at,
            completed_at=occurred_at,
        )
    )
    await db.flush()
    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        attempt_number=1,
        status=SubmissionStatus.SUBMITTED,
        submitted_at=occurred_at - timedelta(hours=2),
    )
    db.add(submission)
    await db.flush()
    db.add(
        SubmissionAnswer(
            submission_id=submission.id,
            item_id=item.id,
            content={"text": "Решение ученика сохранено для демонстрации."},
        )
    )
    review = Review(
        submission_id=submission.id,
        reviewer_id=teacher.id,
        status=ReviewStatus.PUBLISHED,
        total_score=score,
        summary=f"Результат: {score} из 10. Есть понятные точки роста.",
        published_at=occurred_at,
    )
    db.add(review)
    await db.flush()
    db.add(
        CriterionScore(
            review_id=review.id,
            criterion_id=criterion.id,
            score=score,
            comment="Оценка добавлена демонстрационным сценарием.",
        )
    )


async def _add_active_assignment(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    topic: Topic,
    now: datetime,
) -> Assignment:
    assignment = Assignment(
        course_id=course.id,
        created_by_id=teacher.id,
        title="Практика: квадратные уравнения",
        description="Решить уравнение и подробно показать вычисления.",
        instructions="Обязательно выполните проверку найденных корней.",
        status=AssignmentStatus.PUBLISHED,
        due_at=now + timedelta(days=3),
        max_score=Decimal("10.00"),
        max_attempts=2,
        published_at=now,
    )
    db.add(assignment)
    await db.flush()
    item = AssignmentItem(
        assignment_id=assignment.id,
        item_type=AssignmentItemType.TEXT,
        title="Решите x² − 7x + 12 = 0",
        prompt="Найдите корни и выполните проверку.",
        position=1,
        max_score=Decimal("10.00"),
        reference_answer={"text": "x = 3 и x = 4"},
    )
    db.add(item)
    await db.flush()
    db.add_all(
        [
            AssignmentTopic(assignment_id=assignment.id, topic_id=topic.id),
            RubricCriterion(
                assignment_id=assignment.id,
                item_id=item.id,
                title="Метод и ответ",
                description="Корректно вычислены дискриминант и корни.",
                guidance="Ожидаются корни 3 и 4 с проверкой.",
                position=1,
                max_score=Decimal("10.00"),
            ),
            AssignmentRecipient(
                assignment_id=assignment.id,
                student_id=student.id,
                status=RecipientStatus.ASSIGNED,
            ),
        ]
    )
    return assignment


async def _add_learning_plan(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    quadratic_topic: Topic,
    vieta_topic: Topic,
    now: datetime,
) -> LearningPlan:
    plan = LearningPlan(
        course_id=course.id,
        student_id=student.id,
        version=1,
        status=LearningPlanStatus.PUBLISHED,
        title="План закрепления квадратных уравнений",
        summary="Сначала устранить ошибки со знаками, затем закрепить теорему Виета.",
        objective="Стабильно решать квадратные уравнения разными способами.",
        provider="demo-seed",
        model_name="static-demo",
        prompt_version="demo-v1",
        source_snapshot={"kind": "demo"},
        limitations=["Демонстрационные данные, не результат реального анализа."],
        published_at=now,
        published_by_id=teacher.id,
    )
    db.add(plan)
    await db.flush()
    db.add_all(
        [
            LearningPlanItem(
                plan_id=plan.id,
                topic_id=quadratic_topic.id,
                kind=LearningPlanItemKind.REVIEW,
                source=LearningPlanItemSource.TEACHER,
                title="Повторить правила знаков",
                description="Разобрать ошибки в вычислении дискриминанта.",
                expected_outcome="Три решения подряд без ошибок со знаками.",
                priority=LearningPlanPriority.HIGH,
                estimated_minutes=20,
                due_at=now + timedelta(days=2),
                position=1,
                status=LearningPlanItemStatus.IN_PROGRESS,
            ),
            LearningPlanItem(
                plan_id=plan.id,
                topic_id=vieta_topic.id,
                kind=LearningPlanItemKind.PRACTICE,
                source=LearningPlanItemSource.TEACHER,
                title="Практика по теореме Виета",
                description="Решить пять уравнений подбором корней.",
                expected_outcome="Не менее четырёх верных решений.",
                priority=LearningPlanPriority.MEDIUM,
                estimated_minutes=25,
                due_at=now + timedelta(days=5),
                position=2,
            ),
        ]
    )
    return plan


async def _add_board(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
) -> Board:
    state = {
        "type": "excalidraw",
        "version": 2,
        "elements": [
            {
                "id": "formula-discriminant",
                "type": "text",
                "x": 120,
                "y": 100,
                "text": "D = b² − 4ac",
                "fontSize": 28,
            },
            {
                "id": "formula-roots",
                "type": "text",
                "x": 120,
                "y": 180,
                "text": "x₁,₂ = (−b ± √D) / 2a",
                "fontSize": 24,
            },
        ],
        "appState": {"viewBackgroundColor": "#ffffff", "zoom": 1},
    }
    board = Board(
        course_id=course.id,
        student_id=student.id,
        created_by_id=teacher.id,
        updated_by_id=teacher.id,
        title="Формулы и разбор ошибок",
        state=state,
        state_version=1,
    )
    db.add(board)
    await db.flush()
    db.add(
        BoardRevision(
            board_id=board.id,
            version=1,
            state=state,
            saved_by_id=teacher.id,
        )
    )
    return board
