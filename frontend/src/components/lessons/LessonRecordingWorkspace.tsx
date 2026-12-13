import { useEffect, useMemo, useState } from "react";

import { apiRequest } from "../../api/client";
import type { BackgroundJob, LessonAnalysis, LessonDetails, LessonRecording, LessonTranscript } from "../../api/types";
import { useBackgroundJob } from "../../hooks/useBackgroundJob";
import { useApiQuery } from "../../hooks/useApiQuery";
import { EmptyState, ErrorState, PageLoader } from "../ui/AsyncState";
import { Badge, StatusBadge } from "../ui/Badge";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

function formatSeconds(value: number) {
  const minutes = Math.floor(value / 60);
  const seconds = Math.floor(value % 60);
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function jobMessage(job: BackgroundJob | null, label: string) {
  if (!job) return null;
  if (job.status === "queued") return `${label}: в очереди`;
  if (job.status === "running") return `${label}: выполняется…`;
  if (job.status === "failed") return `${label}: ${job.last_error ?? "ошибка обработки"}`;
  if (job.status === "cancelled") return `${label}: отменено`;
  return `${label}: готово`;
}

export function LessonRecordingWorkspace({
  lesson,
  recordings,
  isTeacher,
}: {
  lesson: LessonDetails;
  recordings: LessonRecording[];
  isTeacher: boolean;
}) {
  const recording = recordings[0] ?? null;
  const students = useMemo(() => lesson.participants.filter((participant) => participant.role === "student"), [lesson.participants]);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [analysisJobId, setAnalysisJobId] = useState<string | null>(null);
  const [analysisStudentId, setAnalysisStudentId] = useState(students[0]?.user.id ?? "");
  const [analysisEnabledStudentId, setAnalysisEnabledStudentId] = useState<string | null>(null);
  const analysisJob = useBackgroundJob(analysisJobId);
  const transcriptEnabled = recording?.status === "ready";
  const transcriptQuery = useApiQuery<LessonTranscript | null>(
    () => recording && transcriptEnabled ? apiRequest(`/lessons/${lesson.id}/recordings/${recording.id}/transcript`) : Promise.resolve(null),
    [lesson.id, recording?.id, transcriptEnabled],
  );
  const analysisQuery = useApiQuery<LessonAnalysis | null>(
    () => analysisStudentId && analysisEnabledStudentId === analysisStudentId
      ? apiRequest(`/lessons/${lesson.id}/students/${analysisStudentId}/analysis`)
      : Promise.resolve(null),
    [lesson.id, analysisStudentId, analysisEnabledStudentId],
  );

  useEffect(() => {
    if (!analysisStudentId && students[0]) setAnalysisStudentId(students[0].user.id);
  }, [analysisStudentId, students]);
  useEffect(() => {
    if (recording?.status === "ready" && analysisStudentId) {
      setAnalysisEnabledStudentId(analysisStudentId);
    }
  }, [analysisStudentId, recording?.status]);
  useEffect(() => {
    if (analysisJob.data?.status === "succeeded" && analysisStudentId) setAnalysisEnabledStudentId(analysisStudentId);
  }, [analysisJob.data?.status, analysisStudentId]);

  const startAnalysis = async () => {
    if (!analysisStudentId) return;
    setAnalysisEnabledStudentId(null);
    try {
      const job = await apiRequest<BackgroundJob>(`/lessons/${lesson.id}/students/${analysisStudentId}/analysis`, { method: "POST" });
      setAnalysisJobId(job.id);
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось запустить анализ" });
    }
  };

  const updateSpeaker = async (speakerLabel: string, userId: string) => {
    if (!recording) return;
    try {
      if (userId) {
        await apiRequest(`/lessons/${lesson.id}/recordings/${recording.id}/transcript/speakers/${encodeURIComponent(speakerLabel)}`, {
          method: "PUT",
          body: JSON.stringify({ user_id: userId }),
        });
      } else {
        await apiRequest(`/lessons/${lesson.id}/recordings/${recording.id}/transcript/speakers/${encodeURIComponent(speakerLabel)}`, { method: "DELETE" });
      }
      await transcriptQuery.refetch();
      setAnalysisEnabledStudentId(null);
      setToast({ id: Date.now(), tone: "success", message: "Участник для голоса обновлён. Анализ нужно сформировать заново." });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось назначить голос" });
    }
  };

  if (!recording) {
    if (lesson.status === "in_progress") return <EmptyState title="Идёт запись занятия" text="Видео автоматически появится здесь после завершения встречи." />;
    if (lesson.status === "completed") return <EmptyState title="Сохраняем запись" text="LiveKit завершает запись и передаёт её в обработку." />;
    return <EmptyState title="Запись появится автоматически" text="Она начнётся вместе с занятием и после завершения будет отправлена на транскрибацию и анализ." />;
  }

  const analysisPending = ["queued", "running"].includes(analysisJob.data?.status ?? "");
  const transcript = transcriptQuery.data;
  const analysis = analysisQuery.data;

  return <div className="recording-workspace">
    <Toast notice={toast} onClose={() => setToast(null)} />
    <div className="recording-summary">
      <div className="entity-row__icon"><Icon name="camera" /></div>
      <div><strong>{recording.original_filename}</strong><span>{Math.max(1, Math.round(recording.size_bytes / 1024 / 1024))} МБ · {recording.duration_seconds ? `${Math.round(recording.duration_seconds / 60)} мин` : "длительность определится после обработки"}</span></div>
      <StatusBadge status={recording.status} />
      <a className="button button--ghost" href={`/api/v1/lessons/${lesson.id}/recordings/${recording.id}/download`}>Скачать</a>
    </div>
    {recording.status !== "ready" && recording.status !== "failed" ? <div className="job-state"><span className="job-state__dot" />Транскрибация, разделение голосов и анализ выполняются автоматически…</div> : null}
    {recording.status === "failed" ? <div className="job-state"><span className="job-state__dot job-state__dot--error" />{recording.processing_error ?? "Не удалось обработать запись"}</div> : null}
    {jobMessage(analysisJob.data, "Повторный анализ") ? <div className="job-state"><span className={analysisJob.data?.status === "failed" ? "job-state__dot job-state__dot--error" : "job-state__dot"} />{jobMessage(analysisJob.data, "Повторный анализ")}</div> : null}

    {transcriptQuery.loading ? <PageLoader /> : transcriptQuery.error ? <ErrorState message={transcriptQuery.error} onRetry={() => void transcriptQuery.refetch()} /> : transcript ? <>
      <Card className="transcript-card">
        <CardHeader title="Транскрипт занятия" subtitle={`${transcript.language?.toUpperCase() ?? "Язык не определён"} · ${transcript.segments.length} фрагментов · ${transcript.model_name}`} />
        <CardBody>
          {transcript.speakers.length ? <div className="speaker-mapping"><div><strong>Кто говорит</strong><p>Проверьте соответствие голосов перед анализом.</p></div>{transcript.speakers.map((speaker) => <label key={speaker.speaker_label}><span>{speaker.speaker_label}</span><select disabled={!isTeacher} value={speaker.user_id ?? ""} onChange={(event) => void updateSpeaker(speaker.speaker_label, event.target.value)}><option value="">Не назначен</option>{lesson.participants.map((participant) => <option value={participant.user.id} key={participant.user.id}>{participant.user.full_name} · {participant.role === "teacher" ? "преподаватель" : "ученик"}</option>)}</select></label>)}</div> : null}
          <div className="transcript-segments">{transcript.segments.map((segment, index) => {
            const speaker = transcript.speakers.find((item) => item.speaker_label === segment.speaker_label);
            return <article key={`${segment.start}-${index}`}><time>{formatSeconds(segment.start)}</time><div><strong>{speaker?.display_name ?? segment.speaker_label ?? "Говорящий"}</strong><p>{segment.text}</p></div></article>;
          })}</div>
        </CardBody>
      </Card>

      <section className="lesson-analysis-section">
        <div className="analysis-controls"><div><span className="eyebrow">ИИ-аналитика</span><h2>Разбор усвоения тем</h2></div><div>{students.length > 1 ? <select value={analysisStudentId} onChange={(event) => { setAnalysisStudentId(event.target.value); setAnalysisEnabledStudentId(event.target.value); }}>{students.map((student) => <option key={student.user.id} value={student.user.id}>{student.user.full_name}</option>)}</select> : <Badge tone="info">{students[0]?.user.full_name ?? "Ученик"}</Badge>}{isTeacher ? <button className="button button--secondary" disabled={!analysisStudentId || analysisPending} onClick={() => void startAnalysis()}>{analysisPending ? "Анализируем…" : "Пересобрать анализ"}</button> : null}</div></div>
        {analysisQuery.loading ? <PageLoader /> : analysisQuery.error ? <ErrorState message={analysisQuery.error} onRetry={() => void analysisQuery.refetch()} /> : analysis ? <LessonAnalysisView analysis={analysis} /> : <EmptyState title="Анализ ещё не сформирован" text="После назначения голосов запустите анализ — система выделит сложности, оценит темы и предложит план обучения." />}
      </section>
    </> : <EmptyState title="Транскрипт ещё не готов" text={isTeacher ? "Запустите транскрибацию и дождитесь завершения фоновой задачи." : "Преподаватель ещё обрабатывает запись занятия."} />}
  </div>;
}

function LessonAnalysisView({ analysis }: { analysis: LessonAnalysis }) {
  const maxMinutes = Math.max(...analysis.time_allocation.map((item) => item.minutes), 1);
  return <div className="analysis-result">
    <Card className="analysis-summary-card"><CardHeader title="Итог занятия" subtitle={`Модель ${analysis.model_name}`} /><CardBody><p>{analysis.summary}</p><div className="analysis-points">{analysis.key_points.map((point) => <span key={point}>✓ {point}</span>)}</div></CardBody></Card>
    <div className="analysis-two-columns">
      <Card><CardHeader title="Усвоение тем" subtitle="Оценка на основе речи ученика и ошибок" /><CardBody className="analysis-topic-list">{analysis.topic_assessments.map((topic) => <article key={topic.id}><div><strong>{topic.topic_title}</strong><span>уверенность {Math.round(topic.confidence * 100)}%</span></div><div className="progress-bar"><i style={{ width: `${topic.mastery_score ?? 0}%` }} /></div><Badge tone={topic.mastery_score === null ? "warning" : topic.mastery_score >= 70 ? "success" : "danger"}>{topic.mastery_score === null ? "нужна проверка" : `${topic.mastery_score}%`}</Badge></article>)}</CardBody></Card>
      <Card><CardHeader title="На что ушло время" subtitle="Распределение активности на занятии" /><CardBody className="time-allocation-list">{analysis.time_allocation.map((item) => <article key={item.activity}><div><strong>{item.activity}</strong><span>{Math.round(item.minutes)} мин</span></div><div className="progress-bar"><i style={{ width: `${Math.max(4, item.minutes / maxMinutes * 100)}%` }} /></div></article>)}</CardBody></Card>
    </div>
    <div className="analysis-two-columns">
      <Card><CardHeader title="Сложности" subtitle="Фрагменты, требующие внимания" /><CardBody>{analysis.difficulties.length ? <div className="difficulty-list">{analysis.difficulties.map((item) => <article key={`${item.title}-${item.start_seconds}`}><span className={`severity severity--${item.severity}`}>{item.severity}</span><div><strong>{item.title}</strong><p>{item.description}</p><small>{item.evidence}</small></div></article>)}</div> : <EmptyState title="Явных сложностей не найдено" text="Проверьте вывод вручную перед публикацией рекомендаций." />}</CardBody></Card>
      <Card><CardHeader title="Следующие шаги" subtitle="Черновик персонального плана" /><CardBody className="analysis-plan-list">{analysis.learning_plan.map((item) => <article key={item.title}><span className={`priority-dot priority-dot--${item.priority}`} /><div><strong>{item.title}</strong><p>{item.description}</p><small>{item.estimated_minutes} минут</small></div></article>)}</CardBody></Card>
    </div>
  </div>;
}
