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
from app.analysis.base import LessonAnalysisContext
from app.analysis.schemas import (
    Difficulty,
    LearningPlanItem,
    LessonAnalysisOutput,
    TimeAllocation,
    TopicAssessmentOutput,
)
from app.api.deps import get_job_broker, get_object_storage
from app.db.base import Base
from app.db.session import get_db
from app.diarization.base import DiarizationResult, SpeakerTurn
from app.main import app
from app.transcription.base import TranscriptionResult, TranscriptSegment


class InMemoryObjectStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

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


@pytest_asyncio.fixture
async def client(
    storage: InMemoryObjectStorage,
    broker: InMemoryJobBroker,
) -> AsyncIterator[AsyncClient]:
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with TestSessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_object_storage] = lambda: storage
    app.dependency_overrides[get_job_broker] = lambda: broker
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as test_client:
        yield test_client
    app.dependency_overrides.clear()
