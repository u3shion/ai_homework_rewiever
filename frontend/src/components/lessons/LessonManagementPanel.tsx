import { FormEvent, useEffect, useMemo, useState } from "react";

import { apiRequest } from "../../api/client";
import type { Course, LessonDetails, LessonParticipant, Topic } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { Badge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

function toLocalDateTime(value: string): string {
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

const attendanceLabels: Record<LessonParticipant["attendance_status"], string> = {
  planned: "Ожидается",
  present: "Присутствовал",
  absent: "Отсутствовал",
  late: "Опоздал",
};

const goalLabels = {
  introduce: "Знакомство",
  practice: "Практика",
  review: "Повторение",
  assess: "Проверка",
} as const;

export function LessonManagementPanel({ lesson, course, onChanged }: { lesson: LessonDetails; course: Course | undefined; onChanged: () => Promise<void> }) {
  const topicsQuery = useApiQuery(
    () => course ? apiRequest<Topic[]>(`/subjects/${course.subject_id}/topics`) : Promise.resolve([]),
    [course?.subject_id],
  );
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ title: lesson.title, description: lesson.description ?? "", start: toLocalDateTime(lesson.scheduled_start_at), end: toLocalDateTime(lesson.scheduled_end_at) });
  const [newPlanItem, setNewPlanItem] = useState("");
  const [planTitles, setPlanTitles] = useState<Record<string, string>>({});
  const [topicId, setTopicId] = useState("");
  const [topicGoal, setTopicGoal] = useState<keyof typeof goalLabels>("practice");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);

  useEffect(() => {
    setDraft({ title: lesson.title, description: lesson.description ?? "", start: toLocalDateTime(lesson.scheduled_start_at), end: toLocalDateTime(lesson.scheduled_end_at) });
    setPlanTitles(Object.fromEntries(lesson.plan_items.map((item) => [item.id, item.title])));
  }, [lesson]);

  const linkedTopicIds = useMemo(() => new Set(lesson.topics.map(({ topic }) => topic.id)), [lesson.topics]);
  const availableTopics = topicsQuery.data?.filter((topic) => !linkedTopicIds.has(topic.id)) ?? [];
  const studentParticipants = useMemo(
    () => lesson.participants.filter((participant) => participant.role === "student"),
    [lesson.participants],
  );
  const change = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true);
    setToast(null);
    try {
      await action();
      await onChanged();
      setToast({ id: Date.now(), tone: "success", message: success });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить изменения" });
    } finally {
      setBusy(false);
    }
  };

  const saveLesson = async (event: FormEvent) => {
    event.preventDefault();
    await change(() => apiRequest(`/lessons/${lesson.id}`, { method: "PATCH", body: JSON.stringify({ title: draft.title, description: draft.description || null, scheduled_start_at: new Date(draft.start).toISOString(), scheduled_end_at: new Date(draft.end).toISOString() }) }), "Параметры занятия сохранены");
    setEditing(false);
  };

  const addPlanItem = async (event: FormEvent) => {
    event.preventDefault();
    if (!newPlanItem.trim()) return;
    await change(() => apiRequest(`/lessons/${lesson.id}/plan-items`, { method: "POST", body: JSON.stringify({ title: newPlanItem.trim(), position: lesson.plan_items.length }) }), "Пункт добавлен в план");
    setNewPlanItem("");
  };

  const updatePlanItem = (itemId: string, patch: Record<string, unknown>) => change(
    () => apiRequest(`/lessons/${lesson.id}/plan-items/${itemId}`, { method: "PATCH", body: JSON.stringify(patch) }),
    "План занятия обновлён",
  );

  const linkTopic = async () => {
    if (!topicId) return;
    await change(() => apiRequest(`/lessons/${lesson.id}/topics/${topicId}`, { method: "PUT", body: JSON.stringify({ goal: topicGoal }) }), "Тема добавлена к занятию");
    setTopicId("");
  };

  const cancelLesson = () => {
    if (!window.confirm("Отменить занятие? Вернуть его в расписание через интерфейс будет нельзя.")) return;
    void change(() => apiRequest(`/lessons/${lesson.id}/cancel`, { method: "POST" }), "Занятие отменено");
  };

  return <>
    <Toast notice={toast} onClose={() => setToast(null)} />
    <Card id="plan" className="lesson-management anchored-section">
    <CardHeader title="Управление занятием" subtitle="Расписание, план, темы и посещаемость" action={<div className="lesson-management__header-actions">{lesson.status === "scheduled" ? <button className="button button--ghost" onClick={() => setEditing((value) => !value)}>{editing ? "Скрыть" : "Редактировать"}</button> : null}{lesson.status === "scheduled" || lesson.status === "in_progress" ? <button className="button button--danger" disabled={busy} onClick={cancelLesson}>Отменить занятие</button> : null}</div>} />
    <CardBody className="lesson-management__body">
      {editing ? <form className="lesson-settings-form" onSubmit={saveLesson}>
        <label><span>Название</span><input value={draft.title} minLength={2} required onChange={(event) => setDraft({ ...draft, title: event.target.value })} /></label>
        <label><span>Начало</span><input type="datetime-local" value={draft.start} required onChange={(event) => setDraft({ ...draft, start: event.target.value })} /></label>
        <label><span>Окончание</span><input type="datetime-local" min={draft.start} value={draft.end} required onChange={(event) => setDraft({ ...draft, end: event.target.value })} /></label>
        <label className="lesson-settings-form__wide"><span>Описание</span><textarea value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} /></label>
        <div className="lesson-settings-form__wide"><button className="button button--primary" disabled={busy}>Сохранить</button></div>
      </form> : null}

      <div className="lesson-management__grid">
        <section>
          <div className="lesson-section-heading"><div><span className="eyebrow">Ход занятия</span><h3>План</h3></div><Badge tone="neutral">{lesson.plan_items.filter((item) => item.is_completed).length}/{lesson.plan_items.length}</Badge></div>
          {lesson.plan_items.length ? <div className="lesson-plan-list lesson-plan-list--editable">{[...lesson.plan_items].sort((a, b) => a.position - b.position).map((item) => <div className={item.is_completed ? "is-complete" : ""} key={item.id}><input type="checkbox" checked={item.is_completed} disabled={busy} onChange={(event) => void updatePlanItem(item.id, { is_completed: event.target.checked })} /><input type="text" value={planTitles[item.id] ?? item.title} disabled={busy || lesson.status === "cancelled"} aria-label="Название пункта плана" onChange={(event) => setPlanTitles((current) => ({ ...current, [item.id]: event.target.value }))} onBlur={(event) => { const title = event.target.value.trim(); if (!title) { setPlanTitles((current) => ({ ...current, [item.id]: item.title })); return; } if (title !== item.title) void updatePlanItem(item.id, { title }); }} /></div>)}</div> : <EmptyState title="План пока пуст" text="Добавьте первый этап занятия ниже." />}
          {lesson.status !== "cancelled" ? <form className="lesson-inline-form" onSubmit={addPlanItem}><input value={newPlanItem} onChange={(event) => setNewPlanItem(event.target.value)} placeholder="Новый пункт плана" /><button className="button button--secondary" disabled={busy || !newPlanItem.trim()}>Добавить</button></form> : null}
        </section>

        <section>
          <div className="lesson-section-heading"><div><span className="eyebrow">Содержание</span><h3>Темы</h3></div></div>
          {lesson.topics.length ? <div className="lesson-topic-manager">{lesson.topics.map(({ topic, goal }) => <div key={topic.id}><span><strong>{topic.title}</strong><small>{goalLabels[goal]}</small></span><button className="icon-button" disabled={busy || lesson.status === "cancelled"} onClick={() => void change(() => apiRequest(`/lessons/${lesson.id}/topics/${topic.id}`, { method: "DELETE" }), "Тема удалена из занятия")} aria-label={`Убрать тему ${topic.title}`}><Icon name="close" size={16} /></button></div>)}</div> : <p className="section-note">Темы ещё не назначены.</p>}
          {topicsQuery.loading ? <PageLoader /> : topicsQuery.error ? <ErrorState message={topicsQuery.error} onRetry={() => void topicsQuery.refetch()} /> : availableTopics.length && lesson.status !== "cancelled" ? <div className="lesson-topic-form"><select value={topicId} onChange={(event) => setTopicId(event.target.value)}><option value="">Выберите тему</option>{availableTopics.map((topic) => <option value={topic.id} key={topic.id}>{topic.title}</option>)}</select><select value={topicGoal} onChange={(event) => setTopicGoal(event.target.value as keyof typeof goalLabels)}>{Object.entries(goalLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select><button className="button button--secondary" disabled={!topicId || busy} onClick={() => void linkTopic()}>Добавить</button></div> : null}
        </section>
      </div>

      <section className="lesson-attendance">
        <div className="lesson-section-heading"><div><span className="eyebrow">Группа</span><h3>Посещаемость</h3></div></div>
        <div className="lesson-attendance__list">{studentParticipants.map((participant) => <article key={participant.user.id}><div><strong>{participant.user.full_name}</strong><span>Ученик</span></div><select value={participant.attendance_status} disabled={busy} aria-label={`Посещаемость: ${participant.user.full_name}`} onChange={(event) => void change(() => apiRequest(`/lessons/${lesson.id}/participants/${participant.user.id}/attendance`, { method: "PATCH", body: JSON.stringify({ attendance_status: event.target.value }) }), "Посещаемость обновлена")}>{Object.entries(attendanceLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></article>)}</div>
      </section>
    </CardBody>
    </Card>
  </>;
}
