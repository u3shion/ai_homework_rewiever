import uuid
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.ai_review.base import SubmissionAIReviewContext
from app.ai_review.schemas import (
    AICriterionAssessmentOutput,
    AIReviewFindingOutput,
    SubmissionAIReviewOutput,
)
from app.analysis.base import LessonAnalysisContext
from app.analysis.schemas import (
    Difficulty,
    LearningPlanItem,
    LessonAnalysisOutput,
    TimeAllocation,
    TopicAssessmentOutput,
)
from app.api.deps import get_job_broker, get_object_storage, get_video_call_gateway
from app.db.base import Base
from app.db.session import get_db
from app.diarization.base import DiarizationResult, SpeakerTurn
from app.learning_plan.base import LearningPlanContext
from app.learning_plan.schemas import LearningPlanItemOutput, LearningPlanOutput
from app.main import app
from app.models.assignments import ReviewCommentKind
from app.practice_assignment.base import PracticeAssignmentContext
from app.practice_assignment.schemas import (
    PracticeAssignmentOutput,
    PracticeCriterionOutput,
    PracticeItemOutput,
)
from app.speaker_resolution.base import SpeakerResolutionContext
from app.speaker_resolution.schemas import SpeakerResolutionOutput
from app.transcription.base import TranscriptionResult, TranscriptSegment
from app.video_calls.base import VideoRecordingResult


class InMemoryObjectStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def ensure_ready(self) -> None:
        return None

    async def put_file(
        self,
        object_key: str,
        file: BinaryIO,
        *,
        content_type: str,
        checksum_sha256: str,
    ) -> None:
        del content_type, checksum_sha256
        file.seek(0)
        self.objects[object_key] = file.read()

    def iter_object(self, object_key: str, *, chunk_size: int = 1024 * 1024):
        stream = BytesIO(self.objects[object_key])
        while chunk := stream.read(chunk_size):
            yield chunk

    async def delete_object(self, object_key: str) -> None:
        self.objects.pop(object_key, None)


class InMemoryJobBroker:
    def __init__(self) -> None:
        self.job_ids: list[uuid.UUID] = []

    async def enqueue(self, job_id: uuid.UUID) -> None:
        self.job_ids.append(job_id)

    async def dequeue(self, *, timeout_seconds: int) -> uuid.UUID | None:
        del timeout_seconds
        return self.job_ids.pop(0) if self.job_ids else None

    async def close(self) -> None:
        return None


class FakeVideoCallGateway:
    provider = "livekit"
    server_url = "ws://livekit.test:7880"

    def __init__(self) -> None:
        self.token_count = 0
        self.rooms: set[str] = set()
        self.recording_object_key: str | None = None
        self.egress_id = "egress-test-1"

    def room_name(self, lesson_id: uuid.UUID) -> str:
        return f"lesson-{lesson_id}"

    async def ensure_room(self, room_name: str) -> None:
        self.rooms.add(room_name)

    async def start_recording(self, *, room_name: str, object_key: str) -> str:
        await self.ensure_room(room_name)
        self.recording_object_key = object_key
        return self.egress_id

    async def stop_recording(
        self, *, egress_id: str, object_key: str
    ) -> VideoRecordingResult:
        assert egress_id == self.egress_id
        assert object_key == self.recording_object_key
        return VideoRecordingResult(
            egress_id=egress_id,
            object_key=object_key,
            size_bytes=128,
            duration_seconds=60,
        )

    def create_join_token(
        self,
        *,
        room_name: str,
        identity: str,
        display_name: str,
    ) -> str:
        self.token_count += 1
        return f"token:{room_name}:{identity}:{display_name}"


class FakeTranscriber:
    def __init__(self) -> None:
        self.received_audio: bytes | None = None

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        self.received_audio = audio_path.read_bytes()
        return TranscriptionResult(
            text="Сегодня решаем квадратные уравнения. Сначала найду дискриминант.",
            segments=[
                TranscriptSegment(
                    start=0.0,
                    end=1.5,
                    text="Сегодня решаем квадратные уравнения.",
                    avg_logprob=-0.2,
                    no_speech_probability=0.01,
                ),
                TranscriptSegment(
                    start=1.5,
                    end=3.5,
                    text="Сначала найду дискриминант.",
                    avg_logprob=-0.15,
                    no_speech_probability=0.01,
                ),
            ],
            language="ru",
            language_probability=0.99,
            duration_seconds=3.5,
            provider="fake-whisper",
            model_name="test-model",
        )


class FakeSpeakerDiarizer:
    def __init__(self) -> None:
        self.received_audio: bytes | None = None

    def diarize(self, audio_path: Path) -> DiarizationResult:
        self.received_audio = audio_path.read_bytes()
        return DiarizationResult(
            turns=[
                SpeakerTurn(start=0.0, end=1.5, speaker_label="SPEAKER_00"),
                SpeakerTurn(start=1.5, end=3.5, speaker_label="SPEAKER_01"),
            ],
            provider="fake-diarizer",
            model_name="test-speakers",
        )


class FakeLessonAnalyzer:
    provider = "fake-llm"
    model_name = "test-analysis-model"
    prompt_version = "test-v1"

    def __init__(self) -> None:
        self.context: LessonAnalysisContext | None = None

    async def analyze(self, context: LessonAnalysisContext) -> LessonAnalysisOutput:
        self.context = context
        topic = context.topics[0] if context.topics else None
        return LessonAnalysisOutput(
            summary="Ученик тренировался решать квадратные уравнения.",
            key_points=["Формула дискриминанта"],
            strengths=["Верно применяет формулу"],
            difficulties=[
                Difficulty(
                    title="Знаки в вычислениях",
                    description="Допускает ошибки со знаками.",
                    evidence="Ошибка обсуждалась в начале занятия.",
                    start_seconds=0,
                    end_seconds=3.5,
                    severity=3,
                )
            ],
            time_allocation=[
                TimeAllocation(
                    activity="Разбор формулы",
                    minutes=0.05,
                    evidence="Первый сегмент транскрипта.",
                )
            ],
            topic_assessments=[
                TopicAssessmentOutput(
                    topic_id=topic.id if topic else None,
                    topic_title=topic.title if topic else "Квадратные уравнения",
                    mastery_score=72,
                    confidence=0.5,
                    evidence=["Верно применяет формулу"],
                    needs_review=True,
                )
            ],
            recommendations=["Повторить правила знаков"],
            learning_plan=[
                LearningPlanItem(
                    title="Практика дискриминанта",
                    description="Решить пять уравнений.",
                    priority="high",
                    estimated_minutes=25,
                    topic_id=topic.id if topic else None,
                )
            ],
            limitations=["В транскрипте нет меток говорящих."],
        )


class FakeSubmissionAIReviewer:
    provider = "fake-llm"
    model_name = "test-review-model"
    prompt_version = "submission-ai-review-test-v1"

    def __init__(self) -> None:
        self.context: SubmissionAIReviewContext | None = None

    async def analyze(
        self, context: SubmissionAIReviewContext
    ) -> SubmissionAIReviewOutput:
        self.context = context
        criterion = context.criteria[0]
        item = context.items[0]
        return SubmissionAIReviewOutput(
            summary="Решение в целом верное, но объяснение можно дополнить.",
            strengths=["Получены правильные корни."],
            criterion_assessments=[
                AICriterionAssessmentOutput(
                    criterion_id=criterion.id,
                    suggested_score=8.5,
                    confidence=0.82,
                    rationale="Корни верны, но проверка подстановкой не показана.",
                    evidence=["x = 2 and x = 3"],
                    needs_review=True,
                )
            ],
            findings=[
                AIReviewFindingOutput(
                    item_id=item.id,
                    answer_id=item.answer_id,
                    kind=ReviewCommentKind.SUGGESTION,
                    body="Добавь проверку корней подстановкой.",
                    evidence="В ответе нет подстановки.",
                    confidence=0.8,
                )
            ],
            recommendations=["Проверять найденные корни."],
            limitations=["Это предварительная AI-проверка."],
        )


class FakeLearningPlanGenerator:
    provider = "fake-llm"
    model_name = "test-learning-plan-model"
    prompt_version = "learning-plan-test-v1"

    def __init__(self) -> None:
        self.context: LearningPlanContext | None = None

    async def generate(self, context: LearningPlanContext) -> LearningPlanOutput:
        self.context = context
        topic = min(context.topics, key=lambda item: item.mastery_score)
        return LearningPlanOutput(
            title="План по алгебре",
            summary="Сначала закрепим слабую тему, затем проведём самопроверку.",
            objective="Повысить устойчивость решения квадратных уравнений.",
            items=[
                LearningPlanItemOutput(
                    topic_id=topic.id,
                    kind="practice",
                    title="Практика квадратных уравнений",
                    description="Решить пять уравнений с проверкой каждого корня.",
                    expected_outcome="Не менее четырёх верных решений из пяти.",
                    priority="high",
                    estimated_minutes=30,
                    target_days=3,
                ),
                LearningPlanItemOutput(
                    topic_id=topic.id,
                    kind="assessment",
                    title="Короткая самопроверка",
                    description="Решить два новых уравнения без подсказок.",
                    expected_outcome="Оба решения содержат проверку подстановкой.",
                    priority="medium",
                    estimated_minutes=15,
                    target_days=5,
                ),
            ],
            limitations=[],
        )


class FakeSpeakerRoleResolver:
    provider = "fake-llm"
    model_name = "test-speaker-resolution-model"
    prompt_version = "test-v1"

    def __init__(self) -> None:
        self.context: SpeakerResolutionContext | None = None

    async def resolve(
        self, context: SpeakerResolutionContext
    ) -> SpeakerResolutionOutput:
        self.context = context
        return SpeakerResolutionOutput(
            teacher_speaker_label="SPEAKER_00",
            student_speaker_label="SPEAKER_01",
            confidence=0.9,
            reasoning="Первый говорящий объясняет, второй отвечает.",
        )


class FakePracticeAssignmentGenerator:
    provider = "fake-llm"
    model_name = "test-practice-assignment-model"
    prompt_version = "practice-assignment-test-v1"

    def __init__(self) -> None:
        self.context: PracticeAssignmentContext | None = None

    async def generate(
        self, context: PracticeAssignmentContext
    ) -> PracticeAssignmentOutput:
        self.context = context
        return PracticeAssignmentOutput(
            title="Дополнительная практика по квадратным уравнениям",
            description="Короткая персональная тренировка по слабой теме.",
            instructions="Реши задания и запиши основные шаги.",
            due_in_days=4,
            max_attempts=2,
            items=[
                PracticeItemOutput(
                    item_type="text",
                    title="Решение уравнения",
                    prompt="Реши x² − 7x + 12 = 0 и проверь корни.",
                    max_score=6,
                    reference_answer="D = 1, x = 3 и x = 4; оба корня проходят проверку.",
                    criteria=[
                        PracticeCriterionOutput(
                            title="Метод решения",
                            description="Корректно вычислен дискриминант и найдены корни.",
                            guidance="Проверь вычисления и оба корня.",
                            max_score=4,
                        ),
                        PracticeCriterionOutput(
                            title="Проверка",
                            description="Выполнена проверка подстановкой.",
                            guidance="Проверка должна быть показана явно.",
                            max_score=2,
                        ),
                    ],
                ),
                PracticeItemOutput(
                    item_type="test",
                    title="Дискриминант",
                    prompt="Чему равен дискриминант уравнения x² − 5x + 6 = 0?",
                    max_score=4,
                    options=["1", "5", "6", "25"],
                    correct_option_index=0,
                    reference_answer="D = 1.",
                    criteria=[
                        PracticeCriterionOutput(
                            title="Правильный ответ",
                            description="Выбрано верное значение дискриминанта.",
                            guidance="Проверь вычисление b² − 4ac.",
                            max_score=4,
                        )
                    ],
                ),
            ],
            limitations=[],
        )


test_engine = create_async_engine(
    "sqlite+aiosqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionFactory = async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture(autouse=True)
async def reset_database() -> AsyncIterator[None]:
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with TestSessionFactory() as session:
        yield session


@pytest.fixture
def storage() -> InMemoryObjectStorage:
    return InMemoryObjectStorage()


@pytest.fixture
def broker() -> InMemoryJobBroker:
    return InMemoryJobBroker()


@pytest.fixture
def transcriber() -> FakeTranscriber:
    return FakeTranscriber()


@pytest.fixture
def diarizer() -> FakeSpeakerDiarizer:
    return FakeSpeakerDiarizer()


@pytest.fixture
def analyzer() -> FakeLessonAnalyzer:
    return FakeLessonAnalyzer()


@pytest.fixture
def speaker_role_resolver() -> FakeSpeakerRoleResolver:
    return FakeSpeakerRoleResolver()


@pytest.fixture
def ai_reviewer() -> FakeSubmissionAIReviewer:
    return FakeSubmissionAIReviewer()


@pytest.fixture
def learning_plan_generator() -> FakeLearningPlanGenerator:
    return FakeLearningPlanGenerator()


@pytest.fixture
def practice_assignment_generator() -> FakePracticeAssignmentGenerator:
    return FakePracticeAssignmentGenerator()


@pytest.fixture
def video_call_gateway() -> FakeVideoCallGateway:
    return FakeVideoCallGateway()


@pytest_asyncio.fixture
async def client(
    storage: InMemoryObjectStorage,
    broker: InMemoryJobBroker,
    video_call_gateway: FakeVideoCallGateway,
) -> AsyncIterator[AsyncClient]:
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with TestSessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_object_storage] = lambda: storage
    app.dependency_overrides[get_job_broker] = lambda: broker
    app.dependency_overrides[get_video_call_gateway] = lambda: video_call_gateway
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as test_client:
        yield test_client
    app.dependency_overrides.clear()
