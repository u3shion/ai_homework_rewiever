import { FormEvent, useEffect, useState } from "react";

import { apiRequest } from "../../api/client";
import type { AssignmentAuthoringDetails, AssignmentCriterionAuthor, AssignmentItemAuthor, CourseStudent } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { Badge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

function toLocalDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

interface ItemDraft {
  id: string;
  title: string;
  prompt: string;
  max_score: string;
  options: string;
}

interface CriterionDraft {
  id: string;
  title: string;
  description: string;
  guidance: string;
  max_score: string;
}

function mapItem(item: AssignmentItemAuthor): ItemDraft {
  return {
    id: item.id,
    title: item.title,
    prompt: item.prompt,
    max_score: item.max_score,
    options: Array.isArray(item.config.options) ? item.config.options.map(String).join("\n") : "",
  };
}

function mapCriterion(criterion: AssignmentCriterionAuthor): CriterionDraft {
  return {
    id: criterion.id,
    title: criterion.title,
    description: criterion.description ?? "",
    guidance: criterion.guidance ?? "",
    max_score: criterion.max_score,
  };
}

export function AssignmentDraftEditor({
  assignment,
  onChanged,
}: {
  assignment: AssignmentAuthoringDetails;
  onChanged: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [meta, setMeta] = useState({ title: "", description: "", instructions: "", due_at: "", max_attempts: 1 });
  const [items, setItems] = useState<ItemDraft[]>([]);
  const [criteria, setCriteria] = useState<CriterionDraft[]>([]);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [selectedStudentIds, setSelectedStudentIds] = useState<string[]>([]);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const studentsQuery = useApiQuery(
    () => assignment.target_student_id
      ? Promise.resolve([] as CourseStudent[])
      : apiRequest<CourseStudent[]>(`/courses/${assignment.course_id}/students`),
    [assignment.course_id, assignment.target_student_id],
  );

  useEffect(() => {
    setMeta({
      title: assignment.title,
      description: assignment.description ?? "",
      instructions: assignment.instructions ?? "",
      due_at: toLocalDateTime(assignment.due_at),
      max_attempts: assignment.max_attempts,
    });
    setItems([...assignment.items].sort((a, b) => a.position - b.position).map(mapItem));
    setCriteria([...assignment.criteria].sort((a, b) => a.position - b.position).map(mapCriterion));
  }, [assignment]);

  useEffect(() => {
    const students = studentsQuery.data;
    if (assignment.target_student_id || !students) return;
    setSelectedStudentIds((current) => current.length
      ? current.filter((id) => students.some(({ student, status }) => student.id === id && status === "active"))
      : students.filter(({ status }) => status === "active").map(({ student }) => student.id));
  }, [assignment.target_student_id, studentsQuery.data]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await apiRequest(`/assignments/${assignment.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: meta.title,
          description: meta.description || null,
          instructions: meta.instructions || null,
          due_at: meta.due_at ? new Date(meta.due_at).toISOString() : null,
          max_attempts: meta.max_attempts,
        }),
      });
      await Promise.all(items.map((item) => {
        const original = assignment.items.find((value) => value.id === item.id);
        const config = original?.item_type === "test"
          ? { ...original.config, options: item.options.split("\n").map((value) => value.trim()).filter(Boolean) }
          : original?.config ?? {};
        return apiRequest(`/assignments/${assignment.id}/items/${item.id}`, {
          method: "PATCH",
          body: JSON.stringify({ title: item.title, prompt: item.prompt, max_score: item.max_score, config }),
        });
      }));
      await Promise.all(criteria.map((criterion) => apiRequest(`/assignments/${assignment.id}/criteria/${criterion.id}`, {
        method: "PATCH",
        body: JSON.stringify({ title: criterion.title, description: criterion.description || null, guidance: criterion.guidance || null, max_score: criterion.max_score }),
      })));
      await onChanged();
      setToast({ id: Date.now(), tone: "success", message: "Изменения черновика сохранены" });
      setOpen(false);
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить черновик" });
    } finally {
      setSaving(false);
    }
  };

  const publish = async () => {
    if (!assignment.target_student_id && !selectedStudentIds.length) {
      setToast({ id: Date.now(), tone: "warning", message: "Выберите хотя бы одного ученика" });
      return;
    }
    if (!window.confirm(assignment.target_student_id ? "Опубликовать задание выбранному ученику?" : `Опубликовать задание выбранным ученикам (${selectedStudentIds.length})?`)) return;
    setPublishing(true);
    try {
      await apiRequest(`/assignments/${assignment.id}/publish`, {
        method: "POST",
        body: JSON.stringify(assignment.target_student_id ? {} : { student_ids: selectedStudentIds }),
      });
      await onChanged();
      setToast({ id: Date.now(), tone: "success", message: "Задание опубликовано и появилось у ученика" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось опубликовать задание" });
    } finally {
      setPublishing(false);
    }
  };

  const changeItem = (id: string, patch: Partial<ItemDraft>) => setItems((values) => values.map((item) => item.id === id ? { ...item, ...patch } : item));
  const changeCriterion = (id: string, patch: Partial<CriterionDraft>) => setCriteria((values) => values.map((item) => item.id === id ? { ...item, ...patch } : item));
  const activeStudents = studentsQuery.data?.filter(({ status }) => status === "active") ?? [];
  const toggleStudent = (studentId: string) => setSelectedStudentIds((current) => current.includes(studentId) ? current.filter((id) => id !== studentId) : [...current, studentId]);

  return (
    <Card className="assignment-draft-editor">
      <CardHeader title="Управление черновиком" subtitle={assignment.target_student_id ? "Персональное задание для ученика" : "Задание для группы"} action={<div className="assignment-draft-editor__actions"><button className="button button--ghost" onClick={() => setOpen((value) => !value)}>{open ? "Свернуть редактор" : "Редактировать"}</button><button className="button button--primary" disabled={publishing || saving || studentsQuery.loading} onClick={() => void publish()}>{publishing ? "Публикуем…" : "Опубликовать"}</button></div>} />
      <CardBody>
        <Toast notice={toast} onClose={() => setToast(null)} />
        {!assignment.target_student_id ? <section className="assignment-recipients">
          <div className="assignment-recipients__heading"><div><span className="eyebrow">Получатели</span><h3>Кому назначить задание</h3></div>{activeStudents.length ? <button type="button" className="button button--ghost" onClick={() => setSelectedStudentIds(selectedStudentIds.length === activeStudents.length ? [] : activeStudents.map(({ student }) => student.id))}>{selectedStudentIds.length === activeStudents.length ? "Снять выбор" : "Выбрать всех"}</button> : null}</div>
          {studentsQuery.loading ? <p className="assignment-draft-editor__hint">Загружаем учеников курса…</p> : studentsQuery.error ? <div className="form-error"><Icon name="alert" />{studentsQuery.error}</div> : activeStudents.length ? <div className="assignment-recipient-grid">{activeStudents.map(({ student }) => <label key={student.id} className={selectedStudentIds.includes(student.id) ? "is-selected" : ""}><input type="checkbox" checked={selectedStudentIds.includes(student.id)} onChange={() => toggleStudent(student.id)} /><span><strong>{student.full_name}</strong><small>{student.email}</small></span></label>)}</div> : <p className="assignment-draft-editor__hint">В курсе нет активных учеников. Добавьте их в настройках курса.</p>}
        </section> : null}
        {open ? <form className="assignment-draft-form" onSubmit={save}>
          <div className="assignment-draft-form__meta">
            <label><span>Название</span><input value={meta.title} onChange={(event) => setMeta({ ...meta, title: event.target.value })} required minLength={2} /></label>
            <label><span>Срок сдачи</span><input type="datetime-local" value={meta.due_at} onChange={(event) => setMeta({ ...meta, due_at: event.target.value })} /></label>
            <label><span>Попытки</span><input type="number" min={1} max={20} value={meta.max_attempts} onChange={(event) => setMeta({ ...meta, max_attempts: Number(event.target.value) })} /></label>
            <label className="assignment-draft-form__wide"><span>Описание</span><textarea value={meta.description} onChange={(event) => setMeta({ ...meta, description: event.target.value })} /></label>
            <label className="assignment-draft-form__wide"><span>Общая инструкция</span><textarea value={meta.instructions} onChange={(event) => setMeta({ ...meta, instructions: event.target.value })} /></label>
          </div>
          <div className="assignment-draft-form__section"><div><span className="eyebrow">Содержание</span><h3>Задания</h3></div>{items.map((item, index) => {
            const original = assignment.items.find((value) => value.id === item.id);
            return <fieldset key={item.id}><legend><span>{index + 1}</span>{original?.item_type ?? "text"}<Badge tone="neutral">до {item.max_score}</Badge></legend><label><span>Заголовок</span><input value={item.title} onChange={(event) => changeItem(item.id, { title: event.target.value })} required /></label><label><span>Текст задания</span><textarea value={item.prompt} onChange={(event) => changeItem(item.id, { prompt: event.target.value })} required /></label>{original?.item_type === "test" ? <label><span>Варианты ответа — каждый с новой строки</span><textarea value={item.options} onChange={(event) => changeItem(item.id, { options: event.target.value })} required /></label> : null}<label className="score-field"><span>Баллы</span><input type="number" min={0} step="0.01" value={item.max_score} onChange={(event) => changeItem(item.id, { max_score: event.target.value })} /></label></fieldset>;
          })}</div>
          <div className="assignment-draft-form__section"><div><span className="eyebrow">Оценивание</span><h3>Критерии</h3></div>{criteria.map((criterion, index) => <fieldset key={criterion.id}><legend><span>{index + 1}</span>критерий<Badge tone="neutral">до {criterion.max_score}</Badge></legend><label><span>Название</span><input value={criterion.title} onChange={(event) => changeCriterion(criterion.id, { title: event.target.value })} required /></label><label><span>Описание для ученика</span><textarea value={criterion.description} onChange={(event) => changeCriterion(criterion.id, { description: event.target.value })} /></label><label><span>Подсказка проверяющему</span><textarea value={criterion.guidance} onChange={(event) => changeCriterion(criterion.id, { guidance: event.target.value })} /></label><label className="score-field"><span>Баллы</span><input type="number" min={0} step="0.01" value={criterion.max_score} onChange={(event) => changeCriterion(criterion.id, { max_score: event.target.value })} /></label></fieldset>)}</div>
          <div className="assignment-draft-form__footer"><button className="button button--primary" disabled={saving}>{saving ? "Сохраняем…" : "Сохранить изменения"}</button><button type="button" className="button button--ghost" onClick={() => setOpen(false)}>Отмена</button></div>
        </form> : <p className="assignment-draft-editor__hint">Проверьте формулировки и критерии. После публикации изменить задание будет нельзя.</p>}
      </CardBody>
    </Card>
  );
}
