import { ChangeEvent, useEffect, useMemo, useState } from "react";

import { ApiError, apiRequest } from "../../api/client";
import type { AssignmentDetails, AssignmentItem, ReviewDetails, Submission, SubmissionAnswer, SubmissionDetails } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { formatDateTime } from "../../lib/format";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { Badge, StatusBadge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";
import { AnswerPreview } from "./AnswerPreview";

type AnswerDrafts = Record<string, Record<string, unknown>>;

async function optionalReview(submissionId: string): Promise<ReviewDetails | null> {
  try {
    return await apiRequest<ReviewDetails>(`/submissions/${submissionId}/review`);
  } catch (error) {
    if (error instanceof ApiError && [403, 404].includes(error.status)) return null;
    throw error;
  }
}

function initialContent(item: AssignmentItem): Record<string, unknown> {
  if (item.item_type === "test") return { selected: [] };
  if (item.item_type === "code") {
    const languages = Array.isArray(item.config.allowed_languages) ? item.config.allowed_languages.map(String) : [];
    return { language: languages[0] ?? "python", source: "" };
  }
  if (item.item_type === "file") return {};
  return { text: "" };
}

export function StudentSubmissionPanel({ assignment }: { assignment: AssignmentDetails }) {
  const submissionsQuery = useApiQuery<Submission[]>(() => apiRequest(`/assignments/${assignment.id}/my-submissions`), [assignment.id]);
  const current = useMemo(() => {
    const submissions = [...(submissionsQuery.data ?? [])].sort((a, b) => b.attempt_number - a.attempt_number);
    return submissions.find((submission) => submission.status === "draft") ?? submissions[0] ?? null;
  }, [submissionsQuery.data]);
  const submissionQuery = useApiQuery<SubmissionDetails | null>(
    () => current ? apiRequest(`/submissions/${current.id}`) : Promise.resolve(null),
    [current?.id],
  );
  const reviewQuery = useApiQuery<ReviewDetails | null>(
    () => current?.status === "submitted" ? optionalReview(current.id) : Promise.resolve(null),
    [current?.id, current?.status],
  );
  const [drafts, setDrafts] = useState<AnswerDrafts>({});
  const [busyItem, setBusyItem] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);

  useEffect(() => {
    if (!submissionQuery.data) return;
    const existing = new Map(submissionQuery.data.answers.map((answer) => [answer.item_id, answer.content]));
    setDrafts(Object.fromEntries(assignment.items.map((item) => [item.id, existing.get(item.id) ?? initialContent(item)])));
  }, [assignment.items, submissionQuery.data]);

  const createSubmission = async () => {
    try {
      await apiRequest(`/assignments/${assignment.id}/submissions`, { method: "POST" });
      await submissionsQuery.refetch({ silent: true });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось начать выполнение" });
    }
  };

  const saveAnswer = async (item: AssignmentItem): Promise<SubmissionAnswer | null> => {
    if (!current) return null;
    setBusyItem(item.id);
    try {
      const answer = await apiRequest<SubmissionAnswer>(`/submissions/${current.id}/answers/${item.id}`, {
        method: "PUT",
        body: JSON.stringify({ content: drafts[item.id] ?? initialContent(item) }),
      });
      setToast({ id: Date.now(), tone: "success", message: `Ответ «${item.title}» сохранён` });
      await submissionQuery.refetch({ silent: true });
      return answer;
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось сохранить ответ" });
      return null;
    } finally {
      setBusyItem(null);
    }
  };

  const uploadFile = async (item: AssignmentItem, event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file || !current) return;
    setBusyItem(item.id);
    const answer = submissionQuery.data?.answers.find((value) => value.item_id === item.id) ?? await saveAnswer(item);
    if (!answer) return;
    const form = new FormData();
    form.append("file", file);
    form.append("answer_id", answer.id);
    try {
      await apiRequest(`/submissions/${current.id}/attachments`, { method: "POST", body: form });
      setToast({ id: Date.now(), tone: "success", message: `Файл ${file.name} загружен` });
      await submissionQuery.refetch({ silent: true });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось загрузить файл" });
    } finally {
      setBusyItem(null);
      event.target.value = "";
    }
  };

  const submitWork = async () => {
    if (!current || !window.confirm("Отправить работу преподавателю? После отправки ответы нельзя будет изменить.")) return;
    try {
      await apiRequest(`/submissions/${current.id}/submit`, { method: "POST" });
      await Promise.all([submissionsQuery.refetch({ silent: true }), submissionQuery.refetch({ silent: true })]);
      setToast({ id: Date.now(), tone: "success", message: "Работа отправлена преподавателю" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось отправить работу" });
    }
  };

  if (submissionsQuery.loading) return <PageLoader />;
  if (submissionsQuery.error) return <ErrorState message={submissionsQuery.error} onRetry={() => void submissionsQuery.refetch()} />;
  if (!current) return <EmptyState title="Работа ещё не начата" text="Начните выполнение — ответы будут сохраняться в черновике." action={<button className="button button--primary" onClick={() => void createSubmission()}>Начать выполнение</button>} />;
  if (submissionQuery.loading) return <PageLoader />;
  if (submissionQuery.error || !submissionQuery.data) return <ErrorState message={submissionQuery.error ?? "Работа не найдена"} onRetry={() => void submissionQuery.refetch()} />;
  const submission = submissionQuery.data;
  const editable = submission.status === "draft";
  const totalScore = Number(reviewQuery.data?.total_score ?? 0);
  const maxScore = Number(assignment.max_score);
  const scorePercentage = Number.isFinite(totalScore) && Number.isFinite(maxScore) && maxScore > 0
    ? Math.min(100, Math.max(0, totalScore / maxScore * 100))
    : 0;

  return <>
    <Toast notice={toast} onClose={() => setToast(null)} />
    <div className="submission-toolbar">
      <div><StatusBadge status={submission.status} /></div>
      {editable ? <button className="button button--primary" onClick={() => void submitWork()}>Отправить работу</button> : null}
    </div>
    <div className="assignment-work-list">
      {assignment.items.sort((a, b) => a.position - b.position).map((item, index) => {
        const answer = submission.answers.find((value) => value.item_id === item.id);
        const content = drafts[item.id] ?? initialContent(item);
        const options = Array.isArray(item.config.options) ? item.config.options.map(String) : [];
        const selected = Array.isArray(content.selected) ? content.selected.map(String) : [];
        return <Card className="assignment-question" key={item.id}>
          <CardHeader title={`${index + 1}. ${item.title}`} subtitle={`${item.max_score} баллов · ${item.item_type}`} action={answer ? <Badge tone="success">Сохранено</Badge> : null} />
          <CardBody>
            <p className="assignment-prompt">{item.prompt}</p>
            {editable ? <div className="answer-editor">
              {item.item_type === "text" ? <textarea rows={8} value={String(content.text ?? "")} onChange={(event) => setDrafts((value) => ({ ...value, [item.id]: { text: event.target.value } }))} placeholder="Введите решение и пояснения" /> : null}
              {item.item_type === "code" ? <><select value={String(content.language ?? "")} onChange={(event) => setDrafts((value) => ({ ...value, [item.id]: { ...content, language: event.target.value } }))}>{(Array.isArray(item.config.allowed_languages) ? item.config.allowed_languages : ["python"]).map((language) => <option key={String(language)} value={String(language)}>{String(language)}</option>)}</select><textarea className="code-editor" rows={10} value={String(content.source ?? "")} onChange={(event) => setDrafts((value) => ({ ...value, [item.id]: { ...content, source: event.target.value } }))} /></> : null}
              {item.item_type === "test" ? <div className="test-options">{options.map((option) => <label key={option}><input type="checkbox" checked={selected.includes(option)} onChange={(event) => setDrafts((value) => ({ ...value, [item.id]: { selected: event.target.checked ? [...selected, option] : selected.filter((value) => value !== option) } }))} /><span>{option}</span></label>)}</div> : null}
              {item.item_type === "file" ? <label className="file-drop"><Icon name="assignment" /><span>Выберите файл до 100 МБ</span><input type="file" onChange={(event) => void uploadFile(item, event)} /></label> : null}
              {item.item_type !== "file" ? <button className="button button--secondary" disabled={busyItem === item.id} onClick={() => void saveAnswer(item)}>{busyItem === item.id ? "Сохраняем…" : "Сохранить ответ"}</button> : null}
            </div> : <AnswerPreview item={item} answer={answer} />}
            {submission.attachments.filter((attachment) => attachment.answer_id === answer?.id).map((attachment) => <a className="attachment-chip" key={attachment.id} href={`/api/v1/submissions/${submission.id}/attachments/${attachment.id}/download`}><Icon name="assignment" size={16} />{attachment.original_filename}</a>)}
          </CardBody>
        </Card>;
      })}
    </div>
    <section id="feedback" className="anchored-section student-feedback">
      <div className="section-heading"><div><span className="eyebrow">Результат</span><h2>Обратная связь преподавателя</h2></div></div>
      {reviewQuery.loading ? <PageLoader /> : reviewQuery.error ? <ErrorState message={reviewQuery.error} onRetry={() => void reviewQuery.refetch()} /> : reviewQuery.data ? <Card><CardBody>
        <div className="review-result"><div className="review-score-ring" style={{ background: `conic-gradient(var(--primary) ${scorePercentage}%, var(--primary-soft) 0)` }}><strong>{reviewQuery.data.total_score}</strong><span>из {assignment.max_score}</span></div><div><StatusBadge status={reviewQuery.data.status} /><p>{reviewQuery.data.summary ?? "Комментарий не добавлен."}</p></div></div>
        {reviewQuery.data.comments.length ? <div className="feedback-list">{reviewQuery.data.comments.map((comment) => <article key={comment.id}><p>{comment.body}</p></article>)}</div> : null}
      </CardBody></Card> : <EmptyState title="Проверка ещё не опубликована" text={submission.submitted_at ? `Работа отправлена ${formatDateTime(submission.submitted_at)}. Здесь появится оценка и комментарии.` : "Сначала отправьте работу."} />}
    </section>
  </>;
}
