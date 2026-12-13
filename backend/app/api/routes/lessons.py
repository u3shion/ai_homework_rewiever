import uuid
from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import (
    Broker,
    CurrentUser,
    DbSession,
    Storage,
    TeacherOrAdminUser,
    VideoCalls,
)
from app.schemas.academic import (
    AttendanceUpdate,
    LessonDetails,
    LessonPlanItemCreate,
    LessonPlanItemRead,
    LessonPlanItemUpdate,
    LessonRead,
    LessonTopicLink,
    LessonUpdate,
    LessonVideoCallRead,
    LessonVideoCallTokenRead,
)
from app.schemas.analyses import LessonAnalysisRead
from app.schemas.auth import Message
from app.schemas.jobs import BackgroundJobRead
from app.schemas.recordings import LessonRecordingRead
from app.schemas.transcripts import (
    LessonTranscriptRead,
    TranscriptSpeakerAssignment,
)
from app.services.analyses import LessonAnalysisService
from app.services.jobs import JobService
from app.services.recordings import RecordingService
from app.services.teaching import TeachingService
from app.services.transcripts import TranscriptService

router = APIRouter()


@router.get("", response_model=list[LessonRead])
async def list_lessons(
    actor: CurrentUser,
    db: DbSession,
    starts_from: datetime | None = None,
    starts_to: datetime | None = None,
) -> list[LessonRead]:
    return await TeachingService(db).list_lessons(
        actor, starts_from=starts_from, starts_to=starts_to
    )


@router.get("/{lesson_id}", response_model=LessonDetails)
async def get_lesson(lesson_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> LessonDetails:
    return await TeachingService(db).get_lesson_details(lesson_id, actor)


@router.patch("/{lesson_id}", response_model=LessonRead)
async def update_lesson(
    lesson_id: uuid.UUID,
    payload: LessonUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonRead:
    return await TeachingService(db).update_lesson(lesson_id, payload, actor)


@router.post("/{lesson_id}/start", response_model=LessonRead)
async def start_lesson(
    lesson_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    gateway: VideoCalls,
    storage: Storage,
) -> LessonRead:
    return await TeachingService(db).start_lesson(lesson_id, actor, gateway, storage)


@router.post("/{lesson_id}/complete", response_model=LessonRead)
async def complete_lesson(
    lesson_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    gateway: VideoCalls,
    storage: Storage,
    broker: Broker,
) -> LessonRead:
    return await TeachingService(db).complete_lesson(
        lesson_id, actor, gateway, storage, broker
    )


@router.post("/{lesson_id}/cancel", response_model=LessonRead)
async def cancel_lesson(
    lesson_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    gateway: VideoCalls,
    storage: Storage,
) -> LessonRead:
    return await TeachingService(db).cancel_lesson(
        lesson_id, actor, gateway, storage
    )


@router.post(
    "/{lesson_id}/video-call",
    response_model=LessonVideoCallRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_video_call(
    lesson_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    gateway: VideoCalls,
) -> LessonVideoCallRead:
    return await TeachingService(db).create_video_call(lesson_id, actor, gateway)


@router.post(
    "/{lesson_id}/video-call/token",
    response_model=LessonVideoCallTokenRead,
)
async def create_video_call_token(
    lesson_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    gateway: VideoCalls,
) -> LessonVideoCallTokenRead:
    return await TeachingService(db).create_video_call_token(lesson_id, actor, gateway)


@router.post(
    "/{lesson_id}/plan-items",
    response_model=LessonPlanItemRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_plan_item(
    lesson_id: uuid.UUID,
    payload: LessonPlanItemCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonPlanItemRead:
    return await TeachingService(db).add_plan_item(lesson_id, payload, actor)


@router.patch("/{lesson_id}/plan-items/{item_id}", response_model=LessonPlanItemRead)
async def update_plan_item(
    lesson_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: LessonPlanItemUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonPlanItemRead:
    return await TeachingService(db).update_plan_item(lesson_id, item_id, payload, actor)


@router.put("/{lesson_id}/topics/{topic_id}", response_model=Message)
async def link_topic(
    lesson_id: uuid.UUID,
    topic_id: uuid.UUID,
    payload: LessonTopicLink,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Message:
    await TeachingService(db).link_topic(lesson_id, topic_id, payload.goal, actor)
    return Message(message="Topic linked")


@router.delete("/{lesson_id}/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_topic(
    lesson_id: uuid.UUID,
    topic_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Response:
    await TeachingService(db).unlink_topic(lesson_id, topic_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{lesson_id}/participants/{user_id}/attendance", response_model=Message)
async def update_attendance(
    lesson_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: AttendanceUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Message:
    await TeachingService(db).update_attendance(
        lesson_id, user_id, payload.attendance_status, actor
    )
    return Message(message="Attendance updated")


@router.post(
    "/{lesson_id}/recordings",
    response_model=LessonRecordingRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_recording(
    lesson_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    storage: Storage,
    file: Annotated[UploadFile, File(description="Audio recording")],
    consent_confirmed: Annotated[bool, Form()],
    duration_seconds: Annotated[int | None, Form(ge=1)] = None,
) -> LessonRecordingRead:
    return await RecordingService(db, storage).upload(
        lesson_id,
        original_filename=file.filename or "recording",
        content_type=file.content_type or "application/octet-stream",
        file=file.file,
        duration_seconds=duration_seconds,
        consent_confirmed=consent_confirmed,
        actor=actor,
    )


@router.get("/{lesson_id}/recordings", response_model=list[LessonRecordingRead])
async def list_recordings(
    lesson_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> list[LessonRecordingRead]:
    return await RecordingService(db).list_for_lesson(lesson_id, actor)


@router.get("/{lesson_id}/recordings/{recording_id}/download")
async def download_recording(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    storage: Storage,
) -> StreamingResponse:
    recording = await RecordingService(db).get_for_view(lesson_id, recording_id, actor)
    encoded_filename = quote(recording.original_filename)
    return StreamingResponse(
        storage.iter_object(recording.object_key),
        media_type=recording.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


@router.delete("/{lesson_id}/recordings/{recording_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recording(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    storage: Storage,
) -> Response:
    await RecordingService(db, storage).delete(lesson_id, recording_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{lesson_id}/recordings/{recording_id}/process",
    response_model=BackgroundJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def queue_recording_processing(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await JobService(db, broker).queue_recording_processing(lesson_id, recording_id, actor)


@router.get(
    "/{lesson_id}/recordings/{recording_id}/transcript",
    response_model=LessonTranscriptRead,
)
async def get_recording_transcript(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
) -> LessonTranscriptRead:
    return await TranscriptService(db).get_for_view(lesson_id, recording_id, actor)


@router.post(
    "/{lesson_id}/recordings/{recording_id}/diarize",
    response_model=BackgroundJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def queue_recording_diarization(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await JobService(db, broker).queue_recording_diarization(
        lesson_id, recording_id, actor
    )


@router.put(
    "/{lesson_id}/recordings/{recording_id}/transcript/speakers/{speaker_label}",
    response_model=LessonTranscriptRead,
)
async def assign_transcript_speaker(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    speaker_label: str,
    payload: TranscriptSpeakerAssignment,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonTranscriptRead:
    return await TranscriptService(db).assign_speaker(
        lesson_id, recording_id, speaker_label, payload, actor
    )


@router.delete(
    "/{lesson_id}/recordings/{recording_id}/transcript/speakers/{speaker_label}",
    response_model=LessonTranscriptRead,
)
async def unassign_transcript_speaker(
    lesson_id: uuid.UUID,
    recording_id: uuid.UUID,
    speaker_label: str,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonTranscriptRead:
    return await TranscriptService(db).unassign_speaker(
        lesson_id, recording_id, speaker_label, actor
    )


@router.post(
    "/{lesson_id}/students/{student_id}/analysis",
    response_model=BackgroundJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def queue_lesson_analysis(
    lesson_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await LessonAnalysisService(db, broker).queue(lesson_id, student_id, actor)


@router.get(
    "/{lesson_id}/students/{student_id}/analysis",
    response_model=LessonAnalysisRead,
)
async def get_lesson_analysis(
    lesson_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
) -> LessonAnalysisRead:
    return await LessonAnalysisService(db).get_for_view(lesson_id, student_id, actor)
