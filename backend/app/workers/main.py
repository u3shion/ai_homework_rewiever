import asyncio
import logging

from redis.exceptions import RedisError

from app.ai_review.ollama import OllamaSubmissionAIReviewer
from app.analysis.ollama import OllamaLessonAnalyzer
from app.core.config import settings
from app.db.session import AsyncSessionFactory, engine
from app.diarization.pyannote import PyannoteSpeakerDiarizer
from app.learning_plan.ollama import OllamaLearningPlanGenerator
from app.practice_assignment.ollama import OllamaPracticeAssignmentGenerator
from app.queue.redis import RedisJobBroker
from app.repositories.jobs import JobRepository
from app.services.job_runner import JobRunner
from app.speaker_resolution.ollama import OllamaSpeakerRoleResolver
from app.storage.s3 import S3ObjectStorage
from app.transcription.faster_whisper import FasterWhisperTranscriber

logger = logging.getLogger(__name__)


async def recover_queued_jobs(broker: RedisJobBroker) -> int:
    async with AsyncSessionFactory() as db:
        job_ids = await JobRepository(db).list_queued_ids()
    for job_id in job_ids:
        await broker.enqueue(job_id)
    return len(job_ids)


async def run_worker() -> None:
    broker = RedisJobBroker(settings.redis_url, settings.job_queue_name)
    storage = S3ObjectStorage.from_settings(settings)
    transcriber = FasterWhisperTranscriber(
        model_name=settings.transcription_model_name,
        device=settings.transcription_device,
        compute_type=settings.transcription_compute_type,
        language=settings.transcription_language,
        beam_size=settings.transcription_beam_size,
    )
    analyzer = OllamaLessonAnalyzer(
        base_url=settings.ollama_base_url,
        model_name=settings.ollama_model_name,
        timeout_seconds=settings.ollama_timeout_seconds,
        keep_alive=settings.ollama_keep_alive,
        context_length=settings.ollama_context_length,
        max_output_tokens=settings.ollama_max_output_tokens,
    )
    ai_reviewer = OllamaSubmissionAIReviewer(
        base_url=settings.ollama_base_url,
        model_name=settings.ollama_model_name,
        timeout_seconds=settings.ollama_timeout_seconds,
        keep_alive=settings.ollama_keep_alive,
        context_length=settings.ollama_context_length,
        max_output_tokens=settings.ollama_max_output_tokens,
    )
    learning_plan_generator = OllamaLearningPlanGenerator(
        base_url=settings.ollama_base_url,
        model_name=settings.ollama_model_name,
        timeout_seconds=settings.ollama_timeout_seconds,
        keep_alive=settings.ollama_keep_alive,
        context_length=settings.ollama_context_length,
        max_output_tokens=settings.ollama_max_output_tokens,
    )
    practice_assignment_generator = OllamaPracticeAssignmentGenerator(
        base_url=settings.ollama_base_url,
        model_name=settings.ollama_model_name,
        timeout_seconds=settings.ollama_timeout_seconds,
        keep_alive=settings.ollama_keep_alive,
        context_length=settings.ollama_context_length,
        max_output_tokens=settings.ollama_max_output_tokens,
    )
    speaker_role_resolver = OllamaSpeakerRoleResolver(
        base_url=settings.ollama_base_url,
        model_name=settings.ollama_model_name,
        timeout_seconds=settings.ollama_timeout_seconds,
        keep_alive=settings.ollama_keep_alive,
        context_length=settings.ollama_context_length,
        max_output_tokens=settings.ollama_max_output_tokens,
    )
    diarizer = PyannoteSpeakerDiarizer(
        model_name=settings.diarization_model_name,
        token=settings.huggingface_token,
        device=settings.diarization_device,
        min_speakers=settings.diarization_min_speakers,
        max_speakers=settings.diarization_max_speakers,
    )
    try:
        recovered = await recover_queued_jobs(broker)
        logger.info("Background worker started; recovered %s queued jobs", recovered)
        while True:
            try:
                job_id = await broker.dequeue(timeout_seconds=settings.job_poll_timeout_seconds)
            except RedisError:
                logger.exception("Redis dequeue failed; retrying")
                await asyncio.sleep(2)
                continue
            if job_id is None:
                continue
            try:
                async with AsyncSessionFactory() as db:
                    job = await JobRunner(
                        db,
                        storage,
                        broker,
                        transcriber,
                        analyzer,
                        settings.analysis_max_transcript_chars,
                        diarizer,
                        ai_reviewer,
                        learning_plan_generator,
                        practice_assignment_generator,
                        speaker_role_resolver,
                    ).run(job_id)
                    if job:
                        logger.info(
                            "Processed job %s with status %s",
                            job.id,
                            job.status.value,
                        )
            except Exception:
                logger.exception("Unexpected worker failure for job %s", job_id)
    finally:
        await broker.close()
        await engine.dispose()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
