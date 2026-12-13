import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { TextareaHTMLAttributes } from "react";

import { ApiError, apiRequest } from "../../api/client";
import type { AIReviewDraft, AssignmentAuthoringDetails, BackgroundJob, ReviewDetails, Submission, SubmissionDetails } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { formatDateTime } from "../../lib/format";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { Badge, StatusBadge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";
import { AnswerPreview } from "./AnswerPreview";

async function optionalRequest<T>(path: string): Promise<T | null> {
  try {
    return await apiRequest<T>(path);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

function getAIJobErrorMessage(lastError: string | null) {
  const normalized = lastError?.toLowerCase() ?? "";
  if (normalized.includes("ollama") || normalized.includes("connection refused") || normalized.includes("unavailable")) {
    return "Сервис ИИ сейчас недоступен. Проверьте, что Ollama запущена, и повторите проверку.";
  }
  if (normalized.includes("timeout") || normalized.includes("timed out")) {
    return "Сервис ИИ не ответил вовремя. Попробуйте запустить проверку ещё раз.";
  }
  return "ИИ-проверку не удалось завершить. Попробуйте запустить её снова.";
}

function AutoGrowTextarea({ value, onChange, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const ref = useRef<HTMLTextAreaElement>(null);

  useLayoutEffect(() => {
    const textarea = ref.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${textarea.scrollHeight}px`;
  }, [value]);

  return <textarea
    {...props}
    ref={ref}
    rows={1}
    value={value}
    onChange={(event) => {
      event.currentTarget.style.height = "auto";
      event.currentTarget.style.height = `${event.currentTarget.scrollHeight}px`;
      onChange?.(event);
    }}
  />;
}

export function TeacherReviewPanel({
  assignment,
  submissions,
  selectedId,
  onSelect,
  onQueueChanged,
}: {
  assignment: AssignmentAuthoringDetails;
  submissions: Submission[];
  selectedId: string | null;
  onSelect: (submissionId: string) => void;
  onQueueChanged: () => Promise<void>;
}) {
  const submissionQuery = useApiQuery<SubmissionDetails | null>(
    () => selectedId ? apiRequest(`/submissions/${selectedId}`) : Promise.resolve(null),
    [selectedId],
  );
  const reviewQuery = useApiQuery<ReviewDetails | null>(
    () => selectedId ? optionalRequest(`/submissions/${selectedId}/review`) : Promise.resolve(null),
    [selectedId],
  );
  const [aiJobState, setAIJobState] = useState<{ id: string; submissionId: string } | null>(null);
  const aiJobId = aiJobState?.submissionId === selectedId ? aiJobState.id : null;
  const aiQuery = useApiQuery<AIReviewDraft | null>(
    () => selectedId ? optionalRequest(`/submissions/${selectedId}/ai-review`) : Promise.resolve(null),
    [selectedId],
  );
  const aiJobQuery = useApiQuery<BackgroundJob | null>(
    () => aiJobId ? apiRequest(`/jobs/${aiJobId}`) : Promise.resolve(null),
    [aiJobId],
  );
  const [summary, setSummary] = useState("");
  const [scores, setScores] = useState<Record<string, { score: string; comment: string }>>({});
  const [comment, setComment] = useState("");
  const [savedSummary, setSavedSummary] = useState("");
  const [savedScores, setSavedScores] = useState<Record<string, { score: string; comment: string }>>({});
  const [isEditing, setIsEditing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);

  const recipients = useMemo(() => new Map(assignment.recipients.map((recipient) => [recipient.student.id, recipient])), [assignment.recipients]);
  useEffect(() => {
    const nextSummary = reviewQuery.data?.summary ?? "";
    const existing = new Map(reviewQuery.data?.scores.map((score) => [score.criterion_id, score]) ?? []);
    const nextScores = Object.fromEntries(assignment.criteria.map((criterion) => {
      const score = existing.get(criterion.id);
      return [criterion.id, { score: score?.score ?? "", comment: score?.comment ?? "" }];
    }));
    setSummary(nextSummary);
    setScores(nextScores);
    setSavedSummary(nextSummary);
    setSavedScores(nextScores);
    setComment("");
    setIsEditing(false);
  }, [assignment.criteria, reviewQuery.data]);

  const hasUnsavedChanges = useMemo(() => (
    summary !== savedSummary
    || comment.trim().length > 0
    || JSON.stringify(scores) !== JSON.stringify(savedScores)
  ), [comment, savedScores, savedSummary, scores, summary]);
  const groupedComments = useMemo(() => {
    const comments = [...(reviewQuery.data?.comments ?? [])].sort((left, right) => (
      left.created_at.localeCompare(right.created_at) || left.id.localeCompare(right.id)
    ));
    return {
      teacher: comments.filter((item) => item.source === "teacher"),
      ai: comments.filter((item) => item.source === "ai"),
    };
  }, [reviewQuery.data?.comments]);

  useEffect(() => {
    if (!aiJobId || !["queued", "running"].includes(aiJobQuery.data?.status ?? "")) return;
    const timer = window.setInterval(() => void aiJobQuery.refetch({ silent: true }), 1800);
    return () => window.clearInterval(timer);
  }, [aiJobId, aiJobQuery.data?.status, aiJobQuery.refetch]);

  useEffect(() => {
    if (!selectedId || aiJobQuery.data?.status !== "succeeded") return;
    setMessage("ИИ-проверка готова");
    void aiQuery.refetch({ silent: true });
  }, [aiJobQuery.data?.status, aiQuery.refetch, selectedId]);

  useEffect(() => {
    if (!aiJobQuery.data || !["failed", "cancelled"].includes(aiJobQuery.data.status)) return;
    const errorMessage = aiJobQuery.data.status === "cancelled"
      ? "ИИ-проверка была отменена. Запустите её ещё раз."
      : getAIJobErrorMessage(aiJobQuery.data.last_error);
    setMessage(null);
    setToast({ id: Date.now(), tone: "error", message: errorMessage });
  }, [aiJobQuery.data]);

  const runAction = async (key: string, action: () => Promise<unknown>, success: string) => {
    setBusy(key);
    setMessage(null);
    try {
      await action();
      setMessage(success);
      await Promise.all([reviewQuery.refetch({ silent: true }), aiQuery.refetch({ silent: true }), onQueueChanged()]);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Не удалось выполнить действие");
    } finally {
      setBusy(null);
    }
  };

  const createReview = () => selectedId && runAction("review", () => apiRequest(`/submissions/${selectedId}/review`, { method: "POST" }), "Черновик проверки создан");
  const queueAI = async () => {
    if (!selectedId) return;
    setBusy("ai");
    setMessage(null);
    try {
      const job = await apiRequest<BackgroundJob>(`/submissions/${selectedId}/ai-review`, { method: "POST" });
      setAIJobState({ id: job.id, submissionId: selectedId });
      if (job.status === "succeeded") {
        setMessage("ИИ-проверка уже готова");
        await aiQuery.refetch({ silent: true });
      } else {
        setMessage("ИИ-проверка запущена. Статус обновляется автоматически.");
      }
    } catch (reason) {
      const errorMessage = reason instanceof Error ? reason.message : "Не удалось запустить ИИ-проверку";
      setMessage(null);
      setToast({ id: Date.now(), tone: "error", message: `Не удалось запустить ИИ-проверку. ${errorMessage}` });
    } finally {
      setBusy(null);
    }
  };
  const applyAI = () => selectedId && runAction("apply", () => apiRequest(`/submissions/${selectedId}/ai-review/apply`, { method: "POST" }), "Предложения ИИ перенесены в черновик проверки");
  const notifyUnsaved = () => setToast({ id: Date.now(), tone: "warning", message: "Сначала сохраните изменения проверки." });
  const saveAll = async () => {
    if (!reviewQuery.data || reviewQuery.data.status === "published") return;
    setBusy("save-all");
    setMessage(null);
    try {
      await apiRequest(`/reviews/${reviewQuery.data.id}`, { method: "PATCH", body: JSON.stringify({ summary }) });
      for (const criterion of assignment.criteria) {
        await apiRequest(`/reviews/${reviewQuery.data.id}/criteria/${criterion.id}`, {
          method: "PUT",
          body: JSON.stringify({ score: scores[criterion.id]?.score || "0", comment: scores[criterion.id]?.comment || null }),
        });
      }
      if (comment.trim()) {
        await apiRequest(`/reviews/${reviewQuery.data.id}/comments`, {
          method: "POST",
          body: JSON.stringify({ kind: "suggestion", body: comment.trim() }),
        });
      }
      setComment("");
      setMessage("Изменения проверки сохранены");
      setToast({ id: Date.now(), tone: "success", message: "Изменения проверки сохранены." });
      await Promise.all([reviewQuery.refetch({ silent: true }), onQueueChanged()]);
    } catch (reason) {
      const errorMessage = reason instanceof Error ? reason.message : "Не удалось сохранить проверку";
      setMessage(errorMessage);
      setToast({ id: Date.now(), tone: "error", message: errorMessage });
    } finally {
      setBusy(null);
    }
  };
  const publish = () => {
    if (hasUnsavedChanges) return notifyUnsaved();
    return reviewQuery.data && runAction("publish", () => apiRequest(`/reviews/${reviewQuery.data!.id}/publish`, { method: "POST" }), "Проверка опубликована и доступна ученику");
  };
  const requestChanges = () => {
    if (hasUnsavedChanges) return notifyUnsaved();
    return reviewQuery.data && runAction("changes", () => apiRequest(`/reviews/${reviewQuery.data!.id}/request-changes`, { method: "POST" }), "Работа возвращена ученику на доработку");
  };
  const setCommentStatus = (commentId: string, status: "accepted" | "rejected") => reviewQuery.data && runAction(`comment-${commentId}`, () => apiRequest(`/reviews/${reviewQuery.data!.id}/comments/${commentId}`, { method: "PATCH", body: JSON.stringify({ status }) }), status === "accepted" ? "Комментарий принят" : "Комментарий скрыт");
  const resetDraft = () => {
    setSummary(savedSummary);
    setScores(savedScores);
    setComment("");
    setIsEditing(false);
  };
  const aiJobPending = Boolean(aiJobId && (!aiJobQuery.data || ["queued", "running"].includes(aiJobQuery.data.status)));
  const aiReviewCompleted = Boolean(aiQuery.data || aiJobQuery.data?.status === "succeeded");

  return <>
    <Toast notice={toast} onClose={() => setToast(null)} />
    <div className="teacher-review-layout">
    <Card className="submission-queue">
      <CardHeader title="Работы учеников" subtitle={`${submissions.length} попыток`} />
      <CardBody className="card__body--flush">
        {submissions.length ? <div className="submission-list">{submissions.map((submission) => {
          const recipient = recipients.get(submission.student_id);
          return <button className={selectedId === submission.id ? "is-active" : ""} key={submission.id} onClick={() => onSelect(submission.id)}>
            <span className="avatar avatar--small avatar--orange">{recipient?.student.full_name.split(" ").map((part) => part[0]).slice(0, 2).join("") ?? "?"}</span>
            <span><strong>{recipient?.student.full_name ?? "Ученик"}</strong><small>Попытка {submission.attempt_number} · {formatDateTime(submission.submitted_at ?? submission.created_at)}</small></span>
            <StatusBadge status={recipient?.status ?? submission.status} />
          </button>;
        })}</div> : <div className="empty-inline"><strong>Отправленных работ нет</strong><span>Здесь появятся попытки учеников.</span></div>}
      </CardBody>
    </Card>

    <div className="review-workspace">
      {!selectedId ? <EmptyState title="Выберите работу" text="Откройте попытку ученика из списка слева." /> : submissionQuery.loading ? <PageLoader /> : submissionQuery.error || !submissionQuery.data ? <ErrorState message={submissionQuery.error ?? "Работа не найдена"} onRetry={() => void submissionQuery.refetch()} /> : <>
        <section className="anchored-section">
          <div className="section-heading"><div><span className="eyebrow">Ответы ученика</span><h2>Попытка {submissionQuery.data.attempt_number}</h2></div><StatusBadge status={submissionQuery.data.status} /></div>
          <div className="review-answer-list">{assignment.items.sort((a, b) => a.position - b.position).map((item) => <Card key={item.id}><CardHeader title={item.title} subtitle={`${item.max_score} баллов`} /><CardBody><p className="assignment-prompt">{item.prompt}</p><AnswerPreview item={item} answer={submissionQuery.data?.answers.find((answer) => answer.item_id === item.id)} />{submissionQuery.data?.attachments.filter((attachment) => attachment.answer_id === submissionQuery.data?.answers.find((answer) => answer.item_id === item.id)?.id).map((attachment) => <a className="attachment-chip" key={attachment.id} href={`/api/v1/submissions/${submissionQuery.data!.id}/attachments/${attachment.id}/download`}><Icon name="assignment" size={16} />{attachment.original_filename}</a>)}</CardBody></Card>)}</div>
        </section>

        <section id="feedback" className="anchored-section review-panel">
          <Card>
            <CardHeader title="Проверка преподавателя" subtitle="ИИ создаёт черновик — решение остаётся за человеком" action={reviewQuery.data ? <StatusBadge status={reviewQuery.data.status} /> : null} />
            <CardBody>
              {message ? <div className="board-editor__message">{message}</div> : null}
              <div className="review-actions">
                {!reviewQuery.data ? <button className="button button--secondary" disabled={busy !== null} onClick={() => void createReview()}>Создать проверку</button> : null}
                {!aiQuery.loading && !aiReviewCompleted ? <button className="button button--secondary" disabled={busy !== null || submissionQuery.data.status !== "submitted" || reviewQuery.data?.status === "published" || aiJobPending} onClick={() => void queueAI()}>{busy === "ai" ? "Запускаем…" : aiJobPending ? "ИИ проверяет работу…" : "Запустить ИИ-проверку"}</button> : null}
              </div>

              {aiQuery.loading ? <PageLoader /> : aiQuery.error ? <ErrorState message={aiQuery.error} onRetry={() => void aiQuery.refetch()} /> : aiQuery.data ? <div className="ai-review-card">
                <header><div><span className="ai-mark">AI</span><div><strong>Предварительная проверка</strong><small>{aiQuery.data.model_name}</small></div></div><Badge tone={aiQuery.data.status === "applied" ? "success" : "violet"}>{aiQuery.data.status === "applied" ? "Применена" : "Черновик"}</Badge></header>
                <p>{aiQuery.data.summary}</p>
                <div className="ai-review-metrics"><div><strong>{aiQuery.data.suggested_total_score ?? "—"}</strong><span>предложено баллов</span></div><div><strong>{aiQuery.data.findings.length}</strong><span>замечаний</span></div><div><strong>{aiQuery.data.criterion_assessments.filter((item) => item.needs_review).length}</strong><span>нужно проверить</span></div></div>
                {aiQuery.data.strengths.length ? <div className="compact-list"><strong>Сильные стороны</strong>{aiQuery.data.strengths.map((value) => <p key={value}>✓ {value}</p>)}</div> : null}
                {aiQuery.data.status === "draft" ? <button className="button button--primary" disabled={busy !== null} onClick={() => void applyAI()}>Перенести в проверку</button> : null}
              </div> : <div className="ai-placeholder"><span className="ai-mark">AI</span><div><strong>Черновика ИИ пока нет</strong><p>Запустите анализ — результат появится автоматически.</p></div></div>}

              {reviewQuery.data ? <div className="manual-review">
                <div className="manual-review__toolbar">
                  <div><strong>Ручная проверка</strong><span>{isEditing ? "Внесите изменения и сохраните их одной кнопкой" : "Откройте редактирование, чтобы изменить оценку"}</span></div>
                  {reviewQuery.data.status !== "published" ? <div>
                    <button className="review-icon-button review-icon-button--save" type="button" title="Сохранить все изменения" aria-label="Сохранить все изменения" disabled={!isEditing || !hasUnsavedChanges || busy !== null} onClick={() => void saveAll()}><Icon name="check" size={21} /></button>
                    <button className="review-icon-button" type="button" title={isEditing ? "Отменить несохранённые изменения" : "Редактировать проверку"} aria-label={isEditing ? "Отменить несохранённые изменения" : "Редактировать проверку"} disabled={busy !== null} onClick={() => isEditing ? resetDraft() : setIsEditing(true)}><Icon name={isEditing ? "undo" : "edit"} size={20} /></button>
                  </div> : null}
                </div>
                <label><span>Итоговый комментарий</span><AutoGrowTextarea value={summary} disabled={!isEditing || reviewQuery.data.status === "published"} onChange={(event) => setSummary(event.target.value)} /></label>
                <div className="criteria-editor">{assignment.criteria.sort((a, b) => a.position - b.position).map((criterion) => <article key={criterion.id}><div><strong>{criterion.title}</strong><p>{criterion.description}</p></div><label><input type="number" min="0" max={criterion.max_score} step="0.5" disabled={!isEditing || reviewQuery.data?.status === "published"} value={scores[criterion.id]?.score ?? ""} onChange={(event) => setScores((value) => ({ ...value, [criterion.id]: { ...value[criterion.id], score: event.target.value } }))} /><span>из {criterion.max_score}</span></label><AutoGrowTextarea className="criterion-comment" placeholder="Комментарий к критерию" disabled={!isEditing || reviewQuery.data?.status === "published"} value={scores[criterion.id]?.comment ?? ""} onChange={(event) => setScores((value) => ({ ...value, [criterion.id]: { ...value[criterion.id], comment: event.target.value } }))} /></article>)}</div>
                {groupedComments.teacher.length || reviewQuery.data.status !== "published" ? <div className="review-comments review-comments--teacher"><h3>Замечания преподавателя</h3>{groupedComments.teacher.map((item) => <article key={item.id}><div><StatusBadge status={item.status} /></div><p>{item.body}</p></article>)}{reviewQuery.data.status !== "published" ? <div className="add-review-comment"><AutoGrowTextarea placeholder="Добавить комментарий ученику" value={comment} disabled={!isEditing} onChange={(event) => setComment(event.target.value)} /></div> : null}</div> : null}
                {groupedComments.ai.length ? <div className="review-comments review-comments--ai"><h3>Замечания от ИИ</h3>{groupedComments.ai.map((item) => <article key={item.id}><div><Badge tone={item.kind === "strength" ? "success" : item.kind === "error" ? "danger" : "info"}>ИИ · {item.kind}</Badge><StatusBadge status={item.status} /></div><p>{item.body}</p>{reviewQuery.data?.status !== "published" && item.status === "draft" ? <footer><button onClick={() => void setCommentStatus(item.id, "accepted")}>Принять</button><button onClick={() => void setCommentStatus(item.id, "rejected")}>Скрыть</button></footer> : null}</article>)}</div> : null}
                <footer className="review-publish-bar"><div><strong>{reviewQuery.data.total_score}</strong><span>из {assignment.max_score} баллов</span></div>{reviewQuery.data.status !== "published" ? <div><button className="button button--secondary" disabled={busy !== null} onClick={() => void requestChanges()}>Вернуть на доработку</button><button className="button button--primary" disabled={busy !== null} onClick={() => void publish()}>Опубликовать оценку</button></div> : <Badge tone="success">Опубликовано</Badge>}</footer>
              </div> : null}
            </CardBody>
          </Card>
        </section>
      </>}
    </div>
    </div>
  </>;
}
