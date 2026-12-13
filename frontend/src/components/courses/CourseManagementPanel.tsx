import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../../api/client";
import type { Course, CourseStudent, User } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { StudentSearch } from "../students/StudentSearch";
import { Avatar } from "../ui/Avatar";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { StatusBadge } from "../ui/Badge";
import { Card, CardBody } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

export function CourseManagementPanel({ course, enrollments, editing, onEditingChange, onChanged }: { course: Course; enrollments: CourseStudent[]; editing: boolean; onEditingChange: (editing: boolean) => void; onChanged: () => Promise<void> }) {
  const studentsQuery = useApiQuery(() => apiRequest<User[]>("/teachers/me/students"), []);
  const [draft, setDraft] = useState({ title: course.title, description: course.description ?? "", starts_on: course.starts_on ?? "", ends_on: course.ends_on ?? "", status: course.status });
  const [studentId, setStudentId] = useState("");
  const [addingStudent, setAddingStudent] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const enrolledIds = useMemo(() => new Set(enrollments.filter((item) => item.status !== "removed").map((item) => item.student.id)), [enrollments]);
  const candidates = studentsQuery.data?.filter((student) => !enrolledIds.has(student.id)) ?? [];

  useEffect(() => {
    setDraft({ title: course.title, description: course.description ?? "", starts_on: course.starts_on ?? "", ends_on: course.ends_on ?? "", status: course.status });
  }, [course]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await apiRequest(`/courses/${course.id}`, { method: "PATCH", body: JSON.stringify({ ...draft, description: draft.description || null, starts_on: draft.starts_on || null, ends_on: draft.ends_on || null }) });
      await onChanged();
      onEditingChange(false);
      setToast({ id: Date.now(), tone: "success", message: "Настройки курса сохранены" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить курс" });
    } finally {
      setSaving(false);
    }
  };

  const enroll = async () => {
    if (!studentId) return;
    setSaving(true);
    try {
      await apiRequest(`/courses/${course.id}/students/${studentId}`, { method: "POST" });
      setStudentId("");
      await onChanged();
      setAddingStudent(false);
      setToast({ id: Date.now(), tone: "success", message: "Ученик добавлен в курс" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось добавить ученика" });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (student: User) => {
    if (!window.confirm(`Удалить ${student.full_name} из курса?`)) return;
    setSaving(true);
    try {
      await apiRequest(`/courses/${course.id}/students/${student.id}`, { method: "DELETE" });
      await onChanged();
      setToast({ id: Date.now(), tone: "success", message: "Ученик удалён из курса" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось удалить ученика" });
    } finally {
      setSaving(false);
    }
  };

  return <Card className="course-management-panel"><CardBody>
    <Toast notice={toast} onClose={() => setToast(null)} />
    {editing ? <form className="course-settings-form" onSubmit={save}>
      <label><span>Название</span><input value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} required minLength={2} /></label>
      <label><span>Статус</span><select value={draft.status} onChange={(event) => setDraft({ ...draft, status: event.target.value as Course["status"] })}><option value="draft">Черновик</option><option value="active">Активен</option><option value="completed">Завершён</option><option value="archived">В архиве</option></select></label>
      <label><span>Начало</span><input type="date" value={draft.starts_on} onChange={(event) => setDraft({ ...draft, starts_on: event.target.value })} /></label>
      <label><span>Окончание</span><input type="date" min={draft.starts_on || undefined} value={draft.ends_on} onChange={(event) => setDraft({ ...draft, ends_on: event.target.value })} /></label>
      <label className="course-settings-form__wide"><span>Описание</span><textarea value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} /></label>
      <div className="course-settings-form__wide"><button className="button button--primary" disabled={saving}>Сохранить</button></div>
    </form> : null}
    <section className={editing ? "course-enrollment-manager" : "course-enrollment-manager course-enrollment-manager--standalone"}>
      <div className="course-enrollment-manager__heading"><div><span className="eyebrow">Состав группы</span><h3>Ученики курса</h3></div><button className="icon-button" type="button" aria-label={addingStudent ? "Закрыть добавление ученика" : "Добавить ученика"} aria-expanded={addingStudent} title={addingStudent ? "Закрыть" : "Добавить ученика"} disabled={studentsQuery.loading || !candidates.length} onClick={() => setAddingStudent((value) => !value)}><Icon name="plus" size={19} /></button></div>
      {studentsQuery.loading ? <PageLoader /> : studentsQuery.error ? <ErrorState message={studentsQuery.error} onRetry={() => void studentsQuery.refetch()} /> : addingStudent && candidates.length ? <div className="course-enroll-form"><StudentSearch students={candidates} value={studentId} onChange={setStudentId} ariaLabel="Ученик для добавления в курс" /><button className="button button--secondary" disabled={!studentId || saving} onClick={() => void enroll()}>Добавить в курс</button></div> : !candidates.length ? <p className="course-enrollment-manager__note">Все связанные ученики уже добавлены в курс.</p> : null}
      {enrollments.filter((item) => item.status !== "removed").length ? <div className="course-enrollment-list">{enrollments.filter((item) => item.status !== "removed").map(({ student, status }, index) => <article key={student.id}><Link className="course-enrollment-list__profile" to={`/students/${student.id}?course=${course.id}`}><Avatar name={student.full_name} tone={index % 2 ? "violet" : "orange"} /><div><strong>{student.full_name}</strong><span>{student.email}</span></div><StatusBadge status={status} /></Link><button className="icon-button" disabled={saving} onClick={() => void remove(student)} aria-label={`Удалить ${student.full_name}`}><Icon name="trash" size={17} /></button></article>)}</div> : <EmptyState title="В курсе пока нет учеников" text="Нажмите плюс, чтобы добавить первого ученика." />}
    </section>
  </CardBody></Card>;
}
