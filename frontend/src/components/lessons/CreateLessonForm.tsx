import { FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { apiRequest } from "../../api/client";
import type { Course, Lesson, Topic } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { Badge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Toast, type ToastNotice } from "../ui/Toast";

function dateTimeLocal(date: Date): string {
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function initialSchedule() {
  const start = new Date(Date.now() + 24 * 60 * 60 * 1000);
  start.setMinutes(0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  return { start: dateTimeLocal(start), end: dateTimeLocal(end) };
}

export function CreateLessonForm({ courses, onCancel }: { courses: Course[]; onCancel: () => void }) {
  const navigate = useNavigate();
  const schedule = useMemo(initialSchedule, []);
  const [courseId, setCourseId] = useState(courses[0]?.id ?? "");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [startsAt, setStartsAt] = useState(schedule.start);
  const [endsAt, setEndsAt] = useState(schedule.end);
  const [topicIds, setTopicIds] = useState<string[]>([]);
  const [planText, setPlanText] = useState("");
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const selectedCourse = courses.find((course) => course.id === courseId);
  const topicsQuery = useApiQuery(
    () => selectedCourse ? apiRequest<Topic[]>(`/subjects/${selectedCourse.subject_id}/topics`) : Promise.resolve([]),
    [selectedCourse?.subject_id],
  );

  useEffect(() => setTopicIds([]), [courseId]);

  const toggleTopic = (topicId: string) => setTopicIds((values) => values.includes(topicId) ? values.filter((id) => id !== topicId) : [...values, topicId]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!courseId) return;
    if (new Date(endsAt) <= new Date(startsAt)) {
      setToast({ id: Date.now(), tone: "warning", message: "Время окончания должно быть позже времени начала" });
      return;
    }
    setSaving(true);
    try {
      const lesson = await apiRequest<Lesson>(`/courses/${courseId}/lessons`, {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          description: description.trim() || null,
          scheduled_start_at: new Date(startsAt).toISOString(),
          scheduled_end_at: new Date(endsAt).toISOString(),
          topic_ids: topicIds,
        }),
      });
      const planItems = planText.split("\n").map((item) => item.trim()).filter(Boolean);
      await Promise.all(planItems.map((item, position) => apiRequest(`/lessons/${lesson.id}/plan-items`, {
        method: "POST",
        body: JSON.stringify({ title: item, position }),
      })));
      navigate(`/lessons/${lesson.id}`);
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось создать занятие" });
    } finally {
      setSaving(false);
    }
  };

  if (!courses.length) return <EmptyState title="Сначала создайте курс" text="Занятие должно быть связано хотя бы с одним курсом." />;

  return (
    <Card className="create-lesson-card">
      <CardHeader title="Новое занятие" subtitle="Расписание, темы и план урока" action={<button className="button button--ghost" onClick={onCancel}>Закрыть</button>} />
      <CardBody>
        <Toast notice={toast} onClose={() => setToast(null)} />
        <form className="create-lesson-form" onSubmit={submit}>
          <label><span>Курс</span><select value={courseId} onChange={(event) => setCourseId(event.target.value)}>{courses.map((course) => <option value={course.id} key={course.id}>{course.title}</option>)}</select></label>
          <label><span>Название занятия</span><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Например, Решение квадратных уравнений" required minLength={2} /></label>
          <label><span>Начало</span><input type="datetime-local" value={startsAt} onChange={(event) => setStartsAt(event.target.value)} required /></label>
          <label><span>Окончание</span><input type="datetime-local" value={endsAt} onChange={(event) => setEndsAt(event.target.value)} required /></label>
          <label className="create-lesson-form__wide"><span>Описание</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Цель и контекст занятия" /></label>
          <div className="create-lesson-form__wide create-lesson-topics"><span>Темы занятия</span>{topicsQuery.loading ? <PageLoader /> : topicsQuery.error ? <ErrorState message={topicsQuery.error} onRetry={() => void topicsQuery.refetch()} /> : topicsQuery.data?.length ? <div>{topicsQuery.data.map((topic) => <label className={topicIds.includes(topic.id) ? "is-selected" : ""} key={topic.id}><input type="checkbox" checked={topicIds.includes(topic.id)} onChange={() => toggleTopic(topic.id)} /><Badge tone={topicIds.includes(topic.id) ? "violet" : "neutral"}>{topic.title}</Badge></label>)}</div> : <p>В предмете пока нет тем — занятие можно создать без них.</p>}</div>
          <label className="create-lesson-form__wide"><span>План занятия — один пункт на строку</span><textarea rows={6} value={planText} onChange={(event) => setPlanText(event.target.value)} placeholder={"Проверить домашнее задание\nРазобрать новую тему\nРешить примеры"} /></label>
          <div className="create-lesson-form__footer"><button className="button button--primary" disabled={saving}>{saving ? "Создаём…" : "Создать занятие"}</button><button type="button" className="button button--ghost" onClick={onCancel}>Отмена</button></div>
        </form>
      </CardBody>
    </Card>
  );
}
