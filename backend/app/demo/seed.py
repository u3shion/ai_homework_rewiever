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
    LessonStatus,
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
from app.models.boards import Board, BoardRevision, BoardStudent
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
DEMO_BIOLOGY_COURSE_TITLE = "Биология · 9 класс — демо"
DEMO_GEOMETRY_COURSE_TITLE = "Геометрия · 8 класс — демо"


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
    now = datetime.now(UTC)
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
        await _ensure_assignment_showcase(
            db,
            teacher=teacher,
            student=student,
            now=now,
        )
        await _ensure_lesson_showcase(
            db,
            teacher=teacher,
            student=student,
            now=now,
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
        await _ensure_assignment_showcase(
            db,
            teacher=teacher,
            student=student,
            now=now,
        )
        lesson = await _ensure_lesson_showcase(
            db,
            teacher=teacher,
            student=student,
            now=now,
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
        .where(
            Lesson.course_id == course.id,
            Lesson.title == "Практика по квадратным уравнениям",
        )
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


async def _ensure_assignment_showcase(
    db: AsyncSession,
    *,
    teacher: User,
    student: User,
    now: datetime,
) -> None:
    biology_course, biology_topic = await _ensure_demo_course(
        db,
        teacher=teacher,
        student=student,
        subject_name="Демо: Биология",
        subject_description="Строение организма и основы общей биологии.",
        subject_color="#16A085",
        course_title=DEMO_BIOLOGY_COURSE_TITLE,
        course_description="Демонстрационный курс с домашними работами по биологии.",
        topic_title="Клетка и ткани организма",
        topic_description="Органоиды клетки, ткани и их функции.",
    )
    geometry_course, geometry_topic = await _ensure_demo_course(
        db,
        teacher=teacher,
        student=student,
        subject_name="Демо: Геометрия",
        subject_description="Планиметрия, углы, треугольники и площади.",
        subject_color="#8B5CF6",
        course_title=DEMO_GEOMETRY_COURSE_TITLE,
        course_description="Демонстрационный курс с домашними работами по геометрии.",
        topic_title="Треугольники и параллельные прямые",
        topic_description="Свойства углов, треугольников и вычисление площадей.",
    )

    await _ensure_active_assignment(
        db,
        course=biology_course,
        teacher=teacher,
        student=student,
        topic=biology_topic,
        title="Клетка: органоиды и функции",
        description="Сопоставить органоиды клетки с их основными функциями.",
        instructions="Для каждого ответа добавьте короткое объяснение.",
        prompt="Опишите функции ядра, митохондрий и рибосом.",
        reference_answer=(
            "Ядро хранит ДНК, митохондрии производят энергию, "
            "рибосомы синтезируют белок."
        ),
        due_at=now + timedelta(days=4),
    )
    await _ensure_active_assignment(
        db,
        course=geometry_course,
        teacher=teacher,
        student=student,
        topic=geometry_topic,
        title="Площади треугольников",
        description="Решить задачи на вычисление площади разными способами.",
        instructions="Запишите формулу и все промежуточные вычисления.",
        prompt="Найдите площадь треугольника с основанием 12 см и высотой 7 см.",
        reference_answer="S = 12 × 7 / 2 = 42 см².",
        due_at=now + timedelta(days=6),
    )
    await _ensure_graded_assignment(
        db,
        course=biology_course,
        teacher=teacher,
        student=student,
        topic=biology_topic,
        title="Проверочная: ткани организма",
        description="Демонстрационная проверенная работа по биологии.",
        prompt="Назовите основные типы тканей человека и приведите примеры.",
        reference_answer="Эпителиальная, соединительная, мышечная и нервная ткани.",
        score=Decimal("8.50"),
        occurred_at=now - timedelta(days=5),
    )
    await _ensure_graded_assignment(
        db,
        course=geometry_course,
        teacher=teacher,
        student=student,
        topic=geometry_topic,
        title="Проверочная: углы при параллельных прямых",
        description="Демонстрационная проверенная работа по геометрии.",
        prompt="Найдите неизвестные углы при пересечении двух параллельных прямых секущей.",
        reference_answer="Использовать равенство соответственных и накрест лежащих углов.",
        score=Decimal("9.00"),
        occurred_at=now - timedelta(days=9),
    )


async def _ensure_lesson_showcase(
    db: AsyncSession,
    *,
    teacher: User,
    student: User,
    now: datetime,
) -> Lesson:
    specs = (
        (
            DEMO_COURSE_TITLE,
            "Практика по квадратным уравнениям",
            "Разберём дискриминант и потренируемся находить корни.",
            1,
            11,
            0,
            ("Повторить формулу дискриминанта", "Решить уравнения с проверкой"),
        ),
        (
            DEMO_BIOLOGY_COURSE_TITLE,
            "Клетка и ткани организма",
            "Органоиды клетки, типы тканей и их основные функции.",
            2,
            12,
            30,
            ("Повторить строение клетки", "Сравнить основные типы тканей"),
        ),
        (
            DEMO_BIOLOGY_COURSE_TITLE,
            "Лабораторная: строение клетки",
            "Закрепим строение клетки на схеме и разберём функции органоидов.",
            3,
            10,
            0,
            ("Подписать органоиды на схеме", "Объяснить функции органоидов"),
        ),
        (
            DEMO_GEOMETRY_COURSE_TITLE,
            "Площади и треугольники",
            "Формулы площади и практические задачи на треугольники.",
            4,
            9,
            0,
            ("Повторить формулы площади", "Разобрать задачи с высотой"),
        ),
    )
    result_lesson: Lesson | None = None
    for (
        course_title,
        title,
        description,
        days_ahead,
        hour,
        minute,
        plan_titles,
    ) in specs:
        course = await db.scalar(
            select(Course).where(
                Course.teacher_id == teacher.id,
                Course.title == course_title,
            )
        )
        if not course:
            continue
        start = (now + timedelta(days=days_ahead)).replace(
            hour=hour,
            minute=minute,
            second=0,
            microsecond=0,
        )
        lesson = await db.scalar(
            select(Lesson).where(
                Lesson.course_id == course.id,
                Lesson.title == title,
            )
        )
        if not lesson:
            lesson = Lesson(
                course_id=course.id,
                created_by_id=teacher.id,
                title=title,
                description=description,
                scheduled_start_at=start,
                scheduled_end_at=start + timedelta(hours=1),
            )
            db.add(lesson)
            await db.flush()
        else:
            scheduled_end = lesson.scheduled_end_at
            if scheduled_end.tzinfo is None:
                scheduled_end = scheduled_end.replace(tzinfo=UTC)
            if scheduled_end <= now:
                lesson.scheduled_start_at = start
                lesson.scheduled_end_at = start + timedelta(hours=1)
                lesson.status = LessonStatus.SCHEDULED
                lesson.actual_started_at = None
                lesson.actual_ended_at = None

        for user, role in (
            (teacher, ParticipantRole.TEACHER),
            (student, ParticipantRole.STUDENT),
        ):
            if not await db.get(LessonParticipant, (lesson.id, user.id)):
                db.add(
                    LessonParticipant(
                        lesson_id=lesson.id,
                        user_id=user.id,
                        role=role,
                    )
                )

        existing_plan_title = await db.scalar(
            select(LessonPlanItem.title)
            .where(LessonPlanItem.lesson_id == lesson.id)
            .limit(1)
        )
        if not existing_plan_title:
            db.add_all(
                [
                    LessonPlanItem(
                        lesson_id=lesson.id,
                        title=plan_title,
                        position=position,
                    )
                    for position, plan_title in enumerate(plan_titles, start=1)
                ]
            )

        topic = await db.scalar(
            select(Topic)
            .where(Topic.subject_id == course.subject_id)
            .order_by(Topic.position, Topic.id)
            .limit(1)
        )
        if topic and not await db.get(LessonTopic, (lesson.id, topic.id)):
            db.add(
                LessonTopic(
                    lesson_id=lesson.id,
                    topic_id=topic.id,
                    goal=LessonTopicGoal.PRACTICE,
                )
            )
        if course_title == DEMO_COURSE_TITLE:
            result_lesson = lesson
        await db.flush()

    if result_lesson is None:
        raise RuntimeError("Demo lesson courses were not created")
    return result_lesson


async def _ensure_demo_course(
    db: AsyncSession,
    *,
    teacher: User,
    student: User,
    subject_name: str,
    subject_description: str,
    subject_color: str,
    course_title: str,
    course_description: str,
    topic_title: str,
    topic_description: str,
) -> tuple[Course, Topic]:
    subject = await db.scalar(
        select(Subject).where(
            Subject.owner_id == teacher.id,
            Subject.name == subject_name,
        )
    )
    if not subject:
        subject = Subject(
            owner_id=teacher.id,
            name=subject_name,
            description=subject_description,
            color=subject_color,
        )
        db.add(subject)
        await db.flush()

    topic = await db.scalar(
        select(Topic).where(
            Topic.subject_id == subject.id,
            Topic.title == topic_title,
        )
    )
    if not topic:
        topic = Topic(
            subject_id=subject.id,
            title=topic_title,
            description=topic_description,
            position=1,
        )
        db.add(topic)
        await db.flush()

    course = await db.scalar(
        select(Course).where(
            Course.teacher_id == teacher.id,
            Course.title == course_title,
        )
    )
    if not course:
        course = Course(
            subject_id=subject.id,
            teacher_id=teacher.id,
            created_by_id=teacher.id,
            title=course_title,
            description=course_description,
            status=CourseStatus.ACTIVE,
            starts_on=datetime.now(UTC).date(),
        )
        db.add(course)
        await db.flush()

    enrollment = await db.get(CourseEnrollment, (course.id, student.id))
    if not enrollment:
        db.add(
            CourseEnrollment(
                course_id=course.id,
                student_id=student.id,
                created_by_id=teacher.id,
                status=EnrollmentStatus.ACTIVE,
            )
        )
    elif enrollment.status is EnrollmentStatus.REMOVED:
        enrollment.status = EnrollmentStatus.ACTIVE
    await db.flush()
    return course, topic


async def _ensure_active_assignment(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    topic: Topic,
    title: str,
    description: str,
    instructions: str,
    prompt: str,
    reference_answer: str,
    due_at: datetime,
) -> Assignment:
    existing = await db.scalar(
        select(Assignment).where(
            Assignment.course_id == course.id,
            Assignment.title == title,
        )
    )
    if existing:
        return existing
    return await _add_showcase_active_assignment(
        db,
        course=course,
        teacher=teacher,
        student=student,
        topic=topic,
        title=title,
        description=description,
        instructions=instructions,
        prompt=prompt,
        reference_answer=reference_answer,
        due_at=due_at,
    )


async def _ensure_graded_assignment(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    topic: Topic,
    title: str,
    description: str,
    prompt: str,
    reference_answer: str,
    score: Decimal,
    occurred_at: datetime,
) -> None:
    existing = await db.scalar(
        select(Assignment).where(
            Assignment.course_id == course.id,
            Assignment.title == title,
        )
    )
    if existing:
        return
    await _add_graded_assignment(
        db,
        course=course,
        teacher=teacher,
        student=student,
        topic=topic,
        title=title,
        description=description,
        prompt=prompt,
        reference_answer=reference_answer,
        score=score,
        occurred_at=occurred_at,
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
    description: str = "Демонстрационная проверенная работа.",
    prompt: str = "Решите квадратное уравнение и объясните ход решения.",
    reference_answer: str = "Использовать дискриминант или теорему Виета.",
) -> None:
    assignment = Assignment(
        course_id=course.id,
        created_by_id=teacher.id,
        title=title,
        description=description,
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
        prompt=prompt,
        position=1,
        max_score=Decimal("10.00"),
        reference_answer={"text": reference_answer},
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


async def _add_showcase_active_assignment(
    db: AsyncSession,
    *,
    course: Course,
    teacher: User,
    student: User,
    topic: Topic,
    title: str,
    description: str,
    instructions: str,
    prompt: str,
    reference_answer: str,
    due_at: datetime,
) -> Assignment:
    assignment = Assignment(
        course_id=course.id,
        created_by_id=teacher.id,
        title=title,
        description=description,
        instructions=instructions,
        status=AssignmentStatus.PUBLISHED,
        due_at=due_at,
        max_score=Decimal("10.00"),
        max_attempts=2,
        published_at=due_at - timedelta(days=7),
    )
    db.add(assignment)
    await db.flush()
    item = AssignmentItem(
        assignment_id=assignment.id,
        item_type=AssignmentItemType.TEXT,
        title="Развёрнутый ответ",
        prompt=prompt,
        position=1,
        max_score=Decimal("10.00"),
        reference_answer={"text": reference_answer},
    )
    db.add(item)
    await db.flush()
    db.add_all(
        [
            AssignmentTopic(assignment_id=assignment.id, topic_id=topic.id),
            RubricCriterion(
                assignment_id=assignment.id,
                item_id=item.id,
                title="Корректность и полнота ответа",
                description="Ответ верный, полный и содержит необходимые пояснения.",
                guidance=f"Ориентир для проверки: {reference_answer}",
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
    db.add(BoardStudent(board_id=board.id, student_id=student.id))
    return board
