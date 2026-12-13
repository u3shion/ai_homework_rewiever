import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, apiRequest } from "../../api/client";
import type { BackgroundJob, LearningPlan, LearningPlanItem } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { useBackgroundJob } from "../../hooks/useBackgroundJob";
import { formatDateTime } from "../../lib/format";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { Badge, StatusBadge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

interface ItemDraft {
  title: string;
  description: string;
  expected_outcome: string;
  priority: LearningPlanItem["priority"];
  estimated_minutes: number;
}

export function LearningPlanPanel({ courseId, studentId }: { courseId: string; studentId: string }) {
  const planQuery = useApiQuery(async () => {
    if (!courseId || !studentId) return null;
    try {
      return await apiRequest<LearningPlan>(`/courses/${courseId}/students/${studentId}/learning-plan`);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  }, [courseId, studentId]);
  const [generationJobId, setGenerationJobId] = useState<string | null>(null);
  const generationJob = useBackgroundJob(generationJobId);
  const [practiceJobId, setPracticeJobId] = useState<string | null>(null);
  const practiceJob = useBackgroundJob(practiceJobId);
  const [practiceItemId, setPracticeItemId] = useState<string | null>(null);
  const [editingPlan, setEditingPlan] = useState(false);
  const [planDraft, setPlanDraft] = useState({ title: "", summary: "", objective: "" });
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [itemDraft, setItemDraft] = useState<ItemDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);

  useEffect(() => {
    if (generationJob.data?.status !== "succeeded") return;
    void planQuery.refetch();
    setGenerationJobId(null);
  }, [generationJob.data?.status, planQuery.refetch]);

  useEffect(() => {
    if (generationJob.data?.status === "failed") {
      setToast({ id: Date.now(), tone: "error", message: generationJob.data.last_error ?? "Генерация завершилась ошибкой" });
    }
  }, [generationJob.data?.last_error, generationJob.data?.status]);

  useEffect(() => {
    if (practiceJob.data?.status === "failed") {
      setToast({ id: Date.now(), tone: "error", message: practiceJob.data.last_error ?? "Генерация задания завершилась ошибкой" });
    }
  }, [practiceJob.data?.last_error, practiceJob.data?.status]);

  const generate = async () => {
    try {
      const job = await apiRequest<BackgroundJob>(`/courses/${courseId}/students/${studentId}/learning-plan/generate`, { method: "POST" });
      setGenerationJobId(job.id);
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось запустить генерацию" });
    }
  };

  const startPlanEdit = (plan: LearningPlan) => {
    setPlanDraft({ title: plan.title, summary: plan.summary, objective: plan.objective });
    setEditingPlan(true);
  };

  const savePlan = async (event: FormEvent) => {
    event.preventDefault();
    if (!planQuery.data) return;
    setSaving(true);
    try {
      await apiRequest(`/learning-plans/${planQuery.data.id}`, { method: "PATCH", body: JSON.stringify(planDraft) });
      setEditingPlan(false);
      await planQuery.refetch();
      setToast({ id: Date.now(), tone: "success", message: "План сохранён" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить план" });
    } finally {
      setSaving(false);
    }
  };

  const startItemEdit = (item: LearningPlanItem) => {
    setEditingItemId(item.id);
    setItemDraft({ title: item.title, description: item.description, expected_outcome: item.expected_outcome, priority: item.priority, estimated_minutes: item.estimated_minutes });
  };

  const saveItem = async (event: FormEvent, itemId: string) => {
    event.preventDefault();
    if (!planQuery.data || !itemDraft) return;
    setSaving(true);
    try {
      await apiRequest(`/learning-plans/${planQuery.data.id}/items/${itemId}`, { method: "PATCH", body: JSON.stringify(itemDraft) });
      setEditingItemId(null);
      setItemDraft(null);
      await planQuery.refetch();
      setToast({ id: Date.now(), tone: "success", message: "Пункт плана сохранён" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить пункт" });
    } finally {
      setSaving(false);
    }
  };

  const publish = async () => {
    if (!planQuery.data || !window.confirm("Опубликовать план ученику? После публикации редактирование будет недоступно.")) return;
    setSaving(true);
    try {
      await apiRequest(`/learning-plans/${planQuery.data.id}/publish`, { method: "POST" });
      await planQuery.refetch();
      setToast({ id: Date.now(), tone: "success", message: "План опубликован" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось опубликовать план" });
    } finally {
      setSaving(false);
    }
  };

  const generateAssignment = async (itemId: string) => {
    if (!planQuery.data) return;
    setPracticeItemId(itemId);
    try {
      const job = await apiRequest<BackgroundJob>(`/learning-plans/${planQuery.data.id}/items/${itemId}/generate-assignment`, { method: "POST" });
      setPracticeJobId(job.id);
    } catch (reason) {
      setPracticeItemId(null);
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось запустить генерацию задания" });
    }
  };

  if (planQuery.loading) return <PageLoader />;
  if (planQuery.error) return <ErrorState message={planQuery.error} onRetry={() => void planQuery.refetch()} />;
  const plan = planQuery.data;
  const generating = generationJobId !== null && ["queued", "running"].includes(generationJob.data?.status ?? "queued");
  const generatedAssignmentId = practiceJob.data?.status === "succeeded" ? String(practiceJob.data.result?.assignment_id ?? "") : "";

  if (!plan) {
    return <div className="learning-plan-empty"><Toast notice={toast} onClose={() => setToast(null)} /><EmptyState title="План ещё не создан" text="ИИ соберёт черновик по подтверждённым проверкам и анализам занятий." action={<button className="button button--primary" disabled={generating} onClick={() => void generate()}>{generating ? "Формируем план…" : "Сформировать AI-план"}</button>} /></div>;
  }

  return (
    <Card className="learning-plan-panel">
      <CardHeader title={plan.title} subtitle={`Версия ${plan.version} · обновлено ${formatDateTime(plan.updated_at)}`} action={<div className="learning-plan-panel__actions"><StatusBadge status={plan.status} />{plan.status === "draft" ? <><button className="button button--ghost" onClick={() => startPlanEdit(plan)}>Редактировать</button><button className="button button--primary" disabled={saving} onClick={() => void publish()}>Опубликовать</button></> : <button className="button button--ghost" disabled={generating} onClick={() => void generate()}>{generating ? "Обновляем…" : "Новый AI-план"}</button>}</div>} />
      <CardBody>
        <Toast notice={toast} onClose={() => setToast(null)} />
        {editingPlan ? <form className="plan-edit-form" onSubmit={savePlan}><label><span>Название</span><input value={planDraft.title} onChange={(event) => setPlanDraft({ ...planDraft, title: event.target.value })} required minLength={3} /></label><label><span>Цель</span><textarea value={planDraft.objective} onChange={(event) => setPlanDraft({ ...planDraft, objective: event.target.value })} required minLength={3} /></label><label><span>Пояснение ученику</span><textarea value={planDraft.summary} onChange={(event) => setPlanDraft({ ...planDraft, summary: event.target.value })} required minLength={3} /></label><div><button className="button button--primary" disabled={saving}>Сохранить</button><button type="button" className="button button--ghost" onClick={() => setEditingPlan(false)}>Отмена</button></div></form> : <div className="learning-plan-intro"><div><span className="eyebrow">Цель</span><p>{plan.objective}</p></div></div>}

        <div className="learning-plan-items">
          {[...plan.items].sort((a, b) => a.position - b.position).map((item, index) => editingItemId === item.id && itemDraft ? (
            <form className="plan-item-edit" onSubmit={(event) => void saveItem(event, item.id)} key={item.id}>
              <div className="plan-item-edit__heading"><strong>Шаг {index + 1}</strong><Badge tone="violet">Редактирование</Badge></div>
              <label><span>Название</span><input value={itemDraft.title} onChange={(event) => setItemDraft({ ...itemDraft, title: event.target.value })} required minLength={3} /></label>
              <label><span>Что сделать</span><textarea value={itemDraft.description} onChange={(event) => setItemDraft({ ...itemDraft, description: event.target.value })} required minLength={3} /></label>
              <label><span>Ожидаемый результат</span><textarea value={itemDraft.expected_outcome} onChange={(event) => setItemDraft({ ...itemDraft, expected_outcome: event.target.value })} required minLength={3} /></label>
              <div className="plan-item-edit__row"><label><span>Приоритет</span><select value={itemDraft.priority} onChange={(event) => setItemDraft({ ...itemDraft, priority: event.target.value as LearningPlanItem["priority"] })}><option value="high">Высокий</option><option value="medium">Средний</option><option value="low">Низкий</option></select></label><label><span>Минут</span><input type="number" min={5} max={240} value={itemDraft.estimated_minutes} onChange={(event) => setItemDraft({ ...itemDraft, estimated_minutes: Number(event.target.value) })} /></label></div>
              <div><button className="button button--primary" disabled={saving}>Сохранить</button><button type="button" className="button button--ghost" onClick={() => setEditingItemId(null)}>Отмена</button></div>
            </form>
          ) : (
            <article className="learning-plan-item" key={item.id}>
              <div className="learning-plan-item__number">{index + 1}</div>
              <div className="learning-plan-item__copy"><div><Badge tone={item.priority === "high" ? "danger" : item.priority === "medium" ? "warning" : "neutral"}>{item.priority === "high" ? "Высокий" : item.priority === "medium" ? "Средний" : "Низкий"}</Badge><Badge tone={item.source === "ai" ? "violet" : "info"}>{item.source === "ai" ? "AI" : "Преподаватель"}</Badge></div><h3>{item.title}</h3><p>{item.description}</p><small>Результат: {item.expected_outcome}</small><span><Icon name="clock" size={15} />{item.estimated_minutes} минут · {formatDateTime(item.due_at)}</span></div>
              <div className="learning-plan-item__controls"><StatusBadge status={item.status} />{plan.status === "draft" ? <button className="button button--ghost" onClick={() => startItemEdit(item)}>Изменить</button> : <button className="button button--ghost" disabled={practiceJobId !== null && practiceJob.data?.status !== "failed" && !generatedAssignmentId} onClick={() => void generateAssignment(item.id)}>{practiceItemId === item.id && !generatedAssignmentId ? "Генерируем…" : "Создать ДЗ"}</button>}</div>
              {practiceItemId === item.id && generatedAssignmentId ? <Link className="plan-assignment-link" to={`/assignments/${generatedAssignmentId}`}>Черновик задания готов</Link> : null}
            </article>
          ))}
        </div>
      </CardBody>
    </Card>
  );
}
