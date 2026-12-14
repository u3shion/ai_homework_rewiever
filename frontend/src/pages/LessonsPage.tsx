import { useLayoutEffect, useMemo, useRef, useState } from "react";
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
  const [historyExpanded, setHistoryExpanded] = useState(false);
  const historyAnchorRef = useRef<HTMLDivElement | null>(null);
  const pendingAnchorTopRef = useRef<number | null>(null);
  const lessonsQuery = useApiQuery(() => apiRequest<Lesson[]>("/lessons"), []);
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const courseNames = useMemo(() => new Map(coursesQuery.data?.map((course) => [course.id, course.title]) ?? []), [coursesQuery.data]);
  useLayoutEffect(() => {
    const before = pendingAnchorTopRef.current;
    const after = historyAnchorRef.current?.getBoundingClientRect().top;
    if (before === null || after === undefined) return;
    const root = document.documentElement;
    const previousScrollBehavior = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    window.scrollBy(0, after - before);
    root.style.scrollBehavior = previousScrollBehavior;
    pendingAnchorTopRef.current = null;
  }, [historyExpanded]);

  const toggleHistory = () => {
    pendingAnchorTopRef.current = historyAnchorRef.current?.getBoundingClientRect().top ?? null;
    setHistoryExpanded((value) => !value);
  };

  if (lessonsQuery.loading || coursesQuery.loading) return <PageLoader />;
  if (lessonsQuery.error || coursesQuery.error || !lessonsQuery.data || !coursesQuery.data) return <ErrorState message={lessonsQuery.error ?? coursesQuery.error ?? "Нет данных"} onRetry={() => void Promise.all([lessonsQuery.refetch(), coursesQuery.refetch()])} />;
  const now = Date.now();
  const upcoming = lessonsQuery.data.filter((lesson) => new Date(lesson.scheduled_end_at).getTime() >= now && !["completed", "cancelled"].includes(lesson.status));
  const history = lessonsQuery.data.filter((lesson) => !upcoming.includes(lesson));

  const list = (lessons: Lesson[], highlightFirst = false) => lessons.length ? (
    <div className="timeline-list">
      {lessons.map((lesson, index) => (
        <article className={`lesson-row${highlightFirst && index === 0 ? " lesson-row--next" : ""}`} key={lesson.id}>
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
    <div className={`page-enter lessons-page${historyExpanded ? " lessons-page--history-expanded" : ""}`}>
      <PageHeader title="Занятия" actions={(user?.role === "teacher" || user?.role === "admin") && !creating ? <button className="button button--primary" onClick={() => setCreating(true)}>Новое занятие</button> : null} />
      {creating ? <CreateLessonForm courses={coursesQuery.data} onCancel={() => setCreating(false)} /> : null}
      <Card className="section-block" >
        <CardBody>
          {historyExpanded ? <section id="history" className="anchored-section lessons-history-section"><div className="section-heading"><span className="eyebrow">Прошедшие</span><span className="counter">{history.length}</span></div>{list(history)}</section> : null}
          <div className="section-heading lessons-schedule-heading" ref={historyAnchorRef}>
            <span className="eyebrow">Расписание</span>
            <div className="lessons-schedule-heading__actions">
              {history.length ? <button type="button" className="button button--ghost lessons-history-toggle" aria-expanded={historyExpanded} onClick={toggleHistory}>{historyExpanded ? "Скрыть прошедшие ↓" : `Прошедшие (${history.length}) ↑`}</button> : null}
              <span className="counter">{upcoming.length}</span>
            </div>
          </div>
          <section id="upcoming" className="anchored-section lessons-upcoming-section">{list(upcoming, true)}</section>
        </CardBody>
      </Card>
    </div>
  );
}
