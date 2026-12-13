import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { Assignment, AssignmentItemAuthor, Course, CourseCriterion, Topic } from "../api/types";
import { AssignmentItemCriteriaEditor, type BuilderCriterionDraft } from "../components/assignments/AssignmentItemCriteriaEditor";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";

type BuilderItem = {
  key: string;
  type: "text" | "test";
  title: string;
  prompt: string;
  maxScore: number;
  options: string;
  correctOption: number;
  referenceAnswer: string;
};

const newItem = (): BuilderItem => ({ key: crypto.randomUUID(), type: "text", title: "", prompt: "", maxScore: 5, options: "", correctOption: 0, referenceAnswer: "" });

function defaultDueDate(): string {
  const date = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);
  date.setHours(23, 59, 0, 0);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

export function CreateAssignmentPage() {
  const navigate = useNavigate();
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const [courseId, setCourseId] = useState("");
  const selectedCourse = coursesQuery.data?.find((course) => course.id === courseId);
  const topicsQuery = useApiQuery(() => selectedCourse ? apiRequest<Topic[]>(`/subjects/${selectedCourse.subject_id}/topics`) : Promise.resolve([]), [selectedCourse?.subject_id]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [instructions, setInstructions] = useState("");
  const [dueAt, setDueAt] = useState(defaultDueDate);
  const [maxAttempts, setMaxAttempts] = useState(2);
  const [topicIds, setTopicIds] = useState<string[]>([]);
  const [items, setItems] = useState<BuilderItem[]>([newItem()]);
  const [criteria, setCriteria] = useState<BuilderCriterionDraft[]>([]);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const syncingCriterionKeys = useRef(new Set<string>());

  useEffect(() => {
    if (!courseId && coursesQuery.data?.[0]) setCourseId(coursesQuery.data[0].id);
  }, [courseId, coursesQuery.data]);
  useEffect(() => setTopicIds([]), [courseId]);
  useEffect(() => {
    if (!courseId) return;
    criteria.filter((criterion) => !criterion.libraryCriterionId && !syncingCriterionKeys.current.has(criterion.key)).forEach((criterion) => {
      syncingCriterionKeys.current.add(criterion.key);
      void apiRequest<CourseCriterion>(`/courses/${courseId}/criteria`, {
        method: "POST",
        body: JSON.stringify({ title: criterion.title.trim(), description: criterion.description.trim() || null, guidance: criterion.guidance.trim() || null, max_score: criterion.maxScore }),
      }).then((created) => {
        setCriteria((values) => values.map((value) => value.key === criterion.key ? { ...value, libraryCriterionId: created.id } : value));
      }).catch((reason) => {
        setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить критерий в библиотеку курса" });
      }).finally(() => {
        syncingCriterionKeys.current.delete(criterion.key);
      });
    });
  }, [courseId, criteria]);

  const itemTotal = useMemo(() => items.reduce((sum, item) => sum + Number(item.maxScore || 0), 0), [items]);
  const criteriaTotal = useMemo(() => criteria.reduce((sum, criterion) => sum + Number(criterion.maxScore || 0), 0), [criteria]);
  const totalScore = Math.max(itemTotal, criteriaTotal);
  const updateItem = (key: string, patch: Partial<BuilderItem>) => setItems((values) => values.map((item) => item.key === key ? { ...item, ...patch } : item));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!courseId || !items.length) return;
    const invalidTest = items.find((item) => item.type === "test" && item.options.split("\n").map((value) => value.trim()).filter(Boolean).length < 2);
    if (invalidTest) {
      setToast({ id: Date.now(), tone: "warning", message: `В тесте «${invalidTest.title || "Без названия"}» должно быть минимум два варианта ответа` });
      return;
    }
    setSaving(true);
    try {
      const assignment = await apiRequest<Assignment>("/assignments", {
        method: "POST",
        body: JSON.stringify({ course_id: courseId, title: title.trim(), description: description.trim() || null, instructions: instructions.trim() || null, due_at: dueAt ? new Date(dueAt).toISOString() : null, max_score: totalScore, max_attempts: maxAttempts, topic_ids: topicIds }),
      });
      const createdItems = await Promise.all(items.map(async (item, position) => {
        const options = item.options.split("\n").map((value) => value.trim()).filter(Boolean);
        const created = await apiRequest<AssignmentItemAuthor>(`/assignments/${assignment.id}/items`, {
          method: "POST",
          body: JSON.stringify({
            item_type: item.type,
            title: item.title.trim(),
            prompt: item.prompt.trim(),
            position,
            max_score: item.maxScore,
            config: item.type === "test" ? { options } : {},
            reference_answer: item.type === "test" ? { text: options[item.correctOption] ?? "", correct_option_index: item.correctOption } : { text: item.referenceAnswer.trim() || "Ответ проверяется преподавателем" },
          }),
        });
        return [item.key, created.id] as const;
      }));
      const itemIdByKey = new Map(createdItems);
      await Promise.all(criteria.map(async (criterion, position) => {
        let libraryCriterionId = criterion.libraryCriterionId;
        if (!libraryCriterionId) {
          const libraryCriterion = await apiRequest<CourseCriterion>(`/courses/${courseId}/criteria`, {
            method: "POST",
            body: JSON.stringify({ title: criterion.title.trim(), description: criterion.description.trim() || null, guidance: criterion.guidance.trim() || null, max_score: criterion.maxScore }),
          });
          libraryCriterionId = libraryCriterion.id;
        }
        return apiRequest(`/assignments/${assignment.id}/criteria`, {
          method: "POST",
          body: JSON.stringify({ item_id: itemIdByKey.get(criterion.itemKey), library_criterion_id: libraryCriterionId, title: criterion.title.trim(), description: criterion.description.trim() || null, guidance: criterion.guidance.trim() || null, position, max_score: criterion.maxScore }),
        });
      }));
      navigate(`/assignments/${assignment.id}`);
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось создать задание" });
    } finally {
      setSaving(false);
    }
  };

  if (coursesQuery.loading) return <PageLoader />;
  if (coursesQuery.error) return <ErrorState message={coursesQuery.error} onRetry={() => void coursesQuery.refetch()} />;
  if (!coursesQuery.data?.length) return <EmptyState title="Сначала создайте курс" text="Домашняя работа должна принадлежать учебному курсу." action={<Link className="button button--primary" to="/courses">Перейти к курсам</Link>} />;

  return <div className="page-enter assignment-builder-page">
    <Link className="back-link" to="/assignments">← Все задания</Link>
    <PageHeader title="Новое домашнее задание" actions={<Badge tone="neutral">Черновик</Badge>} />
    <Toast notice={toast} onClose={() => setToast(null)} />
    <form className="assignment-builder" onSubmit={submit}>
      <Card id="assignment-main"><CardHeader title="Основные данные" subtitle="Курс, сроки и инструкция" /><CardBody className="assignment-builder__meta">
        <label><span>Курс</span><select value={courseId} onChange={(event) => setCourseId(event.target.value)}>{coursesQuery.data.map((course) => <option value={course.id} key={course.id}>{course.title}</option>)}</select></label>
        <label className="assignment-builder__title"><span>Название</span><input value={title} onChange={(event) => setTitle(event.target.value)} required minLength={2} placeholder="Контрольная по квадратным уравнениям" /></label>
        <label><span>Попытки</span><input type="number" min={1} max={20} value={maxAttempts} onChange={(event) => setMaxAttempts(Number(event.target.value))} /></label>
        <label className="assignment-builder__due"><span>Срок сдачи</span><input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} /></label>
        <label className="assignment-builder__wide"><span>Описание</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} /></label>
        <label className="assignment-builder__wide"><span>Инструкция</span><textarea value={instructions} onChange={(event) => setInstructions(event.target.value)} placeholder="Общие правила выполнения работы" /></label>
        <div className="assignment-builder__wide assignment-builder__topics"><span>Темы</span>{topicsQuery.loading ? <PageLoader /> : topicsQuery.data?.length ? <div>{topicsQuery.data.map((topic) => <label key={topic.id}><input type="checkbox" checked={topicIds.includes(topic.id)} onChange={() => setTopicIds((values) => values.includes(topic.id) ? values.filter((id) => id !== topic.id) : [...values, topic.id])} /><Badge tone={topicIds.includes(topic.id) ? "violet" : "neutral"}>{topic.title}</Badge></label>)}</div> : <p>Темы для предмета пока не созданы.</p>}</div>
      </CardBody></Card>

      <section id="assignment-items" className="assignment-builder__section"><div className="section-heading"><div><span className="eyebrow">Содержание</span><h2>Задания</h2></div></div>
        {items.map((item, index) => <Card className="assignment-builder-item" key={item.key}><CardHeader title={`${index + 1}. ${item.title || "Новый вопрос"}`} subtitle={`${item.maxScore} баллов`} action={items.length > 1 ? <button type="button" className="icon-button" onClick={() => { setItems((values) => values.filter((value) => value.key !== item.key)); setCriteria((values) => values.filter((criterion) => criterion.itemKey !== item.key)); }} aria-label="Удалить вопрос"><Icon name="trash" /></button> : null} /><CardBody className="assignment-builder-item__form">
          <label><span>Тип ответа</span><select value={item.type} onChange={(event) => updateItem(item.key, { type: event.target.value as BuilderItem["type"] })}><option value="text">Развёрнутый ответ</option><option value="test">Тест</option></select></label>
          <label><span>Название</span><input value={item.title} onChange={(event) => updateItem(item.key, { title: event.target.value })} required /></label>
          <label><span>Баллы</span><input type="number" min={1} max={20} value={item.maxScore} onChange={(event) => updateItem(item.key, { maxScore: Number(event.target.value) })} /></label>
          <label className="assignment-builder__wide"><span>Текст задания</span><textarea value={item.prompt} onChange={(event) => updateItem(item.key, { prompt: event.target.value })} required /></label>
          {item.type === "test" ? <><label className="assignment-builder__wide"><span>Варианты ответа — каждый с новой строки</span><textarea value={item.options} onChange={(event) => updateItem(item.key, { options: event.target.value })} required /></label><label><span>Номер правильного ответа</span><input type="number" min={1} max={Math.max(1, item.options.split("\n").filter(Boolean).length)} value={item.correctOption + 1} onChange={(event) => updateItem(item.key, { correctOption: Math.max(0, Number(event.target.value) - 1) })} /></label></> : <label className="assignment-builder__wide"><span>Эталонный ответ для проверяющего</span><textarea value={item.referenceAnswer} onChange={(event) => updateItem(item.key, { referenceAnswer: event.target.value })} /></label>}
          <AssignmentItemCriteriaEditor
            courseId={courseId}
            itemKey={item.key}
            criteria={criteria.filter((criterion) => criterion.itemKey === item.key)}
            onAdd={(criterion) => setCriteria((values) => [...values, criterion])}
            onRemove={(criterionKey) => setCriteria((values) => values.filter((criterion) => criterion.key !== criterionKey))}
          />
        </CardBody></Card>)}
        <div className="assignment-builder__add-action"><button type="button" className="button button--secondary" onClick={() => setItems((values) => [...values, newItem()])}>Добавить вопрос</button></div>
      </section>

      <div className="assignment-builder__publish"><div><span>Максимальная оценка</span><strong>{totalScore} баллов</strong><small>После создания откроется черновик для финальной проверки.</small></div><button className="button button--primary button--large" disabled={saving}>{saving ? "Создаём черновик…" : "Создать черновик"}</button></div>
    </form>
  </div>;
}
