import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { Course, Lesson } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CreateLessonForm } from "../components/lessons/CreateLessonForm";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { StatusBadge } from "../components/ui/Badge";
import { Card, CardBody } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime, formatTime } from "../lib/format";

export function LessonsPage() {
  const { user } = useAuth();
  const [creating, setCreating] = useState(false);
  const lessonsQuery = useApiQuery(() => apiRequest<Lesson[]>("/lessons"), []);
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const courseNames = useMemo(() => new Map(coursesQuery.data?.map((course) => [course.id, course.title]) ?? []), [coursesQuery.data]);
  if (lessonsQuery.loading || coursesQuery.loading) return <PageLoader />;
  if (lessonsQuery.error || coursesQuery.error || !lessonsQuery.data || !coursesQuery.data) return <ErrorState message={lessonsQuery.error ?? coursesQuery.error ?? "Нет данных"} onRetry={() => void Promise.all([lessonsQuery.refetch(), coursesQuery.refetch()])} />;
  const now = Date.now();
  const upcoming = lessonsQuery.data.filter((lesson) => new Date(lesson.scheduled_end_at).getTime() >= now && !["completed", "cancelled"].includes(lesson.status));
  const history = lessonsQuery.data.filter((lesson) => !upcoming.includes(lesson));

  const list = (lessons: Lesson[]) => lessons.length ? (
    <div className="timeline-list">
      {lessons.map((lesson) => (
        <article className="lesson-row" key={lesson.id}>
          <div className="lesson-row__date"><strong>{formatTime(lesson.scheduled_start_at)}</strong><span>{formatDateTime(lesson.scheduled_start_at).split(",")[0]}</span></div>
          <div className="lesson-row__line"><span /></div>
          <div className="lesson-row__content">
            <Link className="lesson-row__title" to={`/lessons/${lesson.id}`}><div className="entity-row__icon"><Icon name="calendar" size={19} /></div><div><h3>{lesson.title}</h3><p>{courseNames.get(lesson.course_id) ?? "Курс"} · {lesson.description ?? "Без описания"}</p></div></Link>
            <StatusBadge status={lesson.status} />
          </div>
        </article>
      ))}
    </div>
  ) : <EmptyState title="Здесь пока пусто" text="Занятия этой группы появятся после планирования." />;

  return (
    <div className="page-enter">
      <PageHeader title="Занятия" description="Расписание, статусы и доступ к материалам уроков." actions={(user?.role === "teacher" || user?.role === "admin") && !creating ? <button className="button button--primary" onClick={() => setCreating(true)}>Новое занятие</button> : null} />
      {creating ? <CreateLessonForm courses={coursesQuery.data} onCancel={() => setCreating(false)} /> : null}
      <Card className="section-block" >
        <CardBody>
          <section id="upcoming" className="anchored-section"><div className="section-heading"><div><span className="eyebrow">Расписание</span><h2>Ближайшие занятия</h2></div><span className="counter">{upcoming.length}</span></div>{list(upcoming)}</section>
          <section id="history" className="anchored-section"><div className="section-heading"><div><span className="eyebrow">Архив</span><h2>История занятий</h2></div><span className="counter">{history.length}</span></div>{list(history)}</section>
        </CardBody>
      </Card>
    </div>
  );
}
