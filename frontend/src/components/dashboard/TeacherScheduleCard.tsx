import { memo, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../../api/client";
import type { DashboardLesson, Lesson } from "../../api/types";
import { Card, CardBody } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { LessonList } from "./LessonList";

function startOfDay(date: Date): Date {
  const result = new Date(date);
  result.setHours(0, 0, 0, 0);
  return result;
}

function addDays(date: Date, amount: number): Date {
  const result = new Date(date);
  result.setDate(result.getDate() + amount);
  return startOfDay(result);
}

function isSameDay(left: Date, right: Date): boolean {
  return left.getFullYear() === right.getFullYear()
    && left.getMonth() === right.getMonth()
    && left.getDate() === right.getDate();
}

function lessonWord(count: number): string {
  const lastTwo = count % 100;
  const last = count % 10;
  if (lastTwo >= 11 && lastTwo <= 14) return "занятий";
  if (last === 1) return "занятие";
  if (last >= 2 && last <= 4) return "занятия";
  return "занятий";
}

type ScheduleCourse = { id: string; title: string };

export const DashboardScheduleCard = memo(function DashboardScheduleCard({ courses, initialLessons }: { courses: ScheduleCourse[]; initialLessons: DashboardLesson[] }) {
  const [selectedDate, setSelectedDate] = useState(() => startOfDay(new Date()));
  const [lessons, setLessons] = useState<DashboardLesson[]>(() => initialLessons.filter((lesson) => isSameDay(new Date(lesson.scheduled_start_at), new Date())));
  const [loaded, setLoaded] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const requestId = useRef(0);
  const courseTitles = useMemo(() => new Map(courses.map((course) => [course.id, course.title])), [courses]);

  const loadDate = async (date: Date) => {
    const currentRequest = ++requestId.current;
    const dayEnd = addDays(date, 1);
    setPending(true);
    setError(null);
    try {
      const result = await apiRequest<Lesson[]>(`/lessons?starts_from=${encodeURIComponent(date.toISOString())}&starts_to=${encodeURIComponent(dayEnd.toISOString())}`);
      if (currentRequest !== requestId.current) return;
      setLessons(result
        .slice()
        .sort((left, right) => new Date(left.scheduled_start_at).getTime() - new Date(right.scheduled_start_at).getTime())
        .map((lesson) => ({ ...lesson, course_title: courseTitles.get(lesson.course_id) ?? "Курс" })));
      setSelectedDate(date);
      setExpanded(false);
      setLoaded(true);
    } catch (reason) {
      if (currentRequest === requestId.current) setError(reason instanceof Error ? reason.message : "Не удалось загрузить расписание");
    } finally {
      if (currentRequest === requestId.current) setPending(false);
    }
  };

  useEffect(() => {
    void loadDate(startOfDay(new Date()));
    // The course set is fixed for the lifetime of the dashboard response.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const today = startOfDay(new Date());
  const selectedIsToday = isSameDay(selectedDate, today);
  const dateLabel = selectedIsToday
    ? "Сегодня"
    : new Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "long" }).format(selectedDate);

  return <Card className="dashboard-schedule-card dashboard-card--header-link">
    <header className="card__header">
      <Link className="dashboard-card-header-link schedule-header-link" to="/lessons" aria-label="Открыть все занятия"><h2>Расписание</h2><p>{dateLabel} · {lessons.length} {lessonWord(lessons.length)}</p></Link>
      <div className="schedule-date-navigation" aria-label="Навигация по датам"><button type="button" aria-label="Предыдущий день" title="Предыдущий день" disabled={pending} onClick={() => void loadDate(addDays(selectedDate, -1))}><Icon className="schedule-date-navigation__previous" name="chevron" size={18} /></button><button type="button" disabled={pending} className={selectedIsToday ? "is-active" : ""} onClick={() => void loadDate(today)}>Сегодня</button><button type="button" aria-label="Следующий день" title="Следующий день" disabled={pending} onClick={() => void loadDate(addDays(selectedDate, 1))}><Icon name="chevron" size={18} /></button></div>
    </header>
    <CardBody className="card__body--flush">
      {!loaded ? <div className="empty-inline dashboard-widget-state"><span className="spinner" /><span>Загружаем расписание…</span></div> : error ? <div className="empty-inline dashboard-widget-state dashboard-widget-state--error"><strong>Не удалось загрузить расписание</strong><span>{error}</span><button className="button button--secondary" onClick={() => void loadDate(selectedDate)}>Повторить</button></div> : <><div className={`schedule-lessons ${expanded ? "is-expanded" : ""}`}><LessonList lessons={expanded ? lessons : lessons.slice(0, 3)} compact /></div>{lessons.length > 3 ? <button key={expanded ? "collapse" : "expand"} type="button" className="schedule-expand-button" aria-expanded={expanded} onClick={() => setExpanded((value) => !value)}>{expanded ? "Свернуть" : "Показать больше"}</button> : null}</>}
    </CardBody>
  </Card>;
});
