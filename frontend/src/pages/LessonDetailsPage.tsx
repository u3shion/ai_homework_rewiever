import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { Course, LessonDetails, LessonRecording } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { LessonManagementPanel } from "../components/lessons/LessonManagementPanel";
import { LessonRecordingWorkspace } from "../components/lessons/LessonRecordingWorkspace";
import { LessonVideoRoom } from "../components/lessons/LessonVideoRoom";
import { BackButton } from "../components/routing/BackButton";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

const attendancePresentation = {
  planned: { label: "Ожидается", icon: "clock" },
  present: { label: "Присутствует", icon: "check" },
  absent: { label: "Отсутствует", icon: "close" },
  late: { label: "Опоздал", icon: "alert" },
} as const;

export function LessonDetailsPage() {
  const { lessonId = "" } = useParams();
  const { user } = useAuth();
  const lessonQuery = useApiQuery(() => apiRequest<LessonDetails>(`/lessons/${lessonId}`), [lessonId]);
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const recordingsQuery = useApiQuery(() => apiRequest<LessonRecording[]>(`/lessons/${lessonId}/recordings`), [lessonId]);
  const [changingStatus, setChangingStatus] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);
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
    try {
      await apiRequest(`/lessons/${lesson.id}/${action}`, { method: "POST" });
      await lessonQuery.refetch();
      setToast({ id: Date.now(), tone: "success", message: action === "start" ? "Занятие начато" : "Занятие завершено" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось изменить статус занятия" });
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
      <BackButton fallback="/lessons" />
      <PageHeader
        eyebrow={selectedCourse?.title ?? "Занятие"}
        title={lesson.title}
        description={`${formatDateTime(lesson.scheduled_start_at)} · ${lesson.description ?? "Без описания"}`}
        actions={<>{lesson.status === "in_progress" ? <Badge tone="warning">Идет</Badge> : <StatusBadge status={lesson.status} />}{statusAction}</>}
      />
      <Toast notice={toast} onClose={() => setToast(null)} />

      <section id="call" className="lesson-room anchored-section">
        <LessonVideoRoom lesson={lesson} isTeacher={isTeacher} onLessonChanged={lessonQuery.refetch} />
        <aside className="lesson-room__aside">
          <span className="eyebrow">Участники</span>
          <div className="participant-summary">
            {lesson.participants.map((participant) => {
              const attendance = attendancePresentation[participant.attendance_status];
              return <div key={participant.user.id}><span>{participant.user.full_name}</span>{participant.role === "student" ? <span className={`participant-attendance-icon participant-attendance-icon--${participant.attendance_status}`} title={attendance.label} aria-label={attendance.label}><Icon name={attendance.icon} size={16} /></span> : null}</div>;
            })}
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
