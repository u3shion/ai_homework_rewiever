import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { Course, LessonDetails, LessonRecording } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { LessonManagementPanel } from "../components/lessons/LessonManagementPanel";
import { LessonRecordingWorkspace } from "../components/lessons/LessonRecordingWorkspace";
import { LessonVideoRoom } from "../components/lessons/LessonVideoRoom";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

const topicGoalLabels = {
  introduce: "знакомство",
  practice: "практика",
  review: "повторение",
  assess: "проверка",
} as const;

export function LessonDetailsPage() {
  const { lessonId = "" } = useParams();
  const { user } = useAuth();
  const lessonQuery = useApiQuery(() => apiRequest<LessonDetails>(`/lessons/${lessonId}`), [lessonId]);
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const recordingsQuery = useApiQuery(() => apiRequest<LessonRecording[]>(`/lessons/${lessonId}/recordings`), [lessonId]);
  const [changingStatus, setChangingStatus] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const isTeacher = user?.role === "teacher" || user?.role === "admin";

  useEffect(() => {
    if (isTeacher || lessonQuery.data?.status !== "scheduled") return;
    const timerId = window.setInterval(() => {
      void lessonQuery.refetch();
    }, 3_000);
    return () => window.clearInterval(timerId);
  }, [isTeacher, lessonQuery.data?.status, lessonQuery.refetch]);

  useEffect(() => {
    const lessonStatus = lessonQuery.data?.status;
    const recordingStatus = recordingsQuery.data?.[0]?.status;
    const isProcessing = !recordingStatus || !["ready", "failed"].includes(recordingStatus);
    if (!isProcessing || !["in_progress", "completed"].includes(lessonStatus ?? "")) return;
    const timerId = window.setInterval(() => {
      void recordingsQuery.refetch();
    }, 3_000);
    return () => window.clearInterval(timerId);
  }, [lessonQuery.data?.status, recordingsQuery.data?.[0]?.status, recordingsQuery.refetch]);

  const selectedCourse = useMemo(
    () => coursesQuery.data?.find((course) => course.id === lessonQuery.data?.course_id),
    [coursesQuery.data, lessonQuery.data?.course_id],
  );

  if (lessonQuery.loading && !lessonQuery.data) return <PageLoader />;
  if (!lessonQuery.data) {
    return <ErrorState message={lessonQuery.error ?? "Занятие не найдено"} onRetry={() => void lessonQuery.refetch()} />;
  }
  const lesson = lessonQuery.data;

  const transition = async (action: "start" | "complete") => {
    setChangingStatus(true);
    setActionError(null);
    try {
      await apiRequest(`/lessons/${lesson.id}/${action}`, { method: "POST" });
      await lessonQuery.refetch();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : "Не удалось изменить статус занятия");
    } finally {
      setChangingStatus(false);
    }
  };

  const statusAction = isTeacher && lesson.status === "scheduled"
    ? <button className="button button--primary" disabled={changingStatus} onClick={() => void transition("start")}>Начать занятие</button>
    : isTeacher && lesson.status === "in_progress"
      ? <button className="button button--primary" disabled={changingStatus} onClick={() => void transition("complete")}>Завершить занятие</button>
      : null;

  return (
    <div className="page-enter lesson-details-page">
      <Link className="back-link" to="/lessons">← Все занятия</Link>
      <PageHeader
        eyebrow={selectedCourse?.title ?? "Занятие"}
        title={lesson.title}
        description={`${formatDateTime(lesson.scheduled_start_at)} · ${lesson.description ?? "Без описания"}`}
        actions={<>{lesson.status === "in_progress" ? <Badge tone="warning">Идет</Badge> : <StatusBadge status={lesson.status} />}{statusAction}</>}
      />
      {actionError ? <div className="form-error"><Icon name="alert" />{actionError}</div> : null}

      <section id="call" className="lesson-room anchored-section">
        <LessonVideoRoom lesson={lesson} isTeacher={isTeacher} onLessonChanged={lessonQuery.refetch} />
        <aside className="lesson-room__aside">
          <span className="eyebrow">В этом занятии</span>
          <h2>Фокус и участники</h2>
          <div className="topic-chips">
            {lesson.topics.length ? lesson.topics.map(({ topic, goal }) => <Badge key={topic.id} tone="violet">{topic.title} · {topicGoalLabels[goal]}</Badge>) : <p>Темы пока не назначены.</p>}
          </div>
          <div className="participant-summary">
            {lesson.participants.map((participant) => <div key={participant.user.id}><span>{participant.user.full_name}</span>{participant.role === "student" ? <StatusBadge status={participant.attendance_status} /> : <Badge tone="neutral">Преподаватель</Badge>}</div>)}
          </div>
        </aside>
      </section>

      <div className="lesson-detail-grid">
        {isTeacher ? <LessonManagementPanel lesson={lesson} course={selectedCourse} onChanged={lessonQuery.refetch} /> : <Card id="plan" className="anchored-section">
          <CardHeader title="План занятия" subtitle="Отмечайте пройденные этапы по ходу урока" />
          <CardBody>
            {lesson.plan_items.length ? <div className="lesson-plan-list">{lesson.plan_items.sort((a, b) => a.position - b.position).map((item) => (
              <label className={item.is_completed ? "is-complete" : ""} key={item.id}>
                <input type="checkbox" checked={item.is_completed} disabled readOnly />
                <span>{item.title}</span>
              </label>
            ))}</div> : <EmptyState title="План пока пуст" text="Преподаватель добавит этапы занятия, когда подготовит урок." />}
          </CardBody>
        </Card>}

        <Card id="materials" className="anchored-section">
          <CardHeader title="Материалы занятия" subtitle="Запись, транскрипт и анализ" action={<span className="counter">{recordingsQuery.data?.length ?? 0}</span>} />
          <CardBody>
            {recordingsQuery.loading && !recordingsQuery.data ? <PageLoader /> : recordingsQuery.error && !recordingsQuery.data ? <ErrorState message={recordingsQuery.error} onRetry={() => void recordingsQuery.refetch()} /> : <LessonRecordingWorkspace lesson={lesson} recordings={recordingsQuery.data ?? []} isTeacher={isTeacher} />}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
