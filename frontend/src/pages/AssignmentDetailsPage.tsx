import { useEffect, useMemo } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { AssignmentAuthoringDetails, AssignmentDetails, Course, Submission } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { StudentSubmissionPanel } from "../components/assignments/StudentSubmissionPanel";
import { TeacherReviewPanel } from "../components/assignments/TeacherReviewPanel";
import { AssignmentItemsPreview } from "../components/assignments/AssignmentItemsPreview";
import { AssignmentDraftEditor } from "../components/assignments/AssignmentDraftEditor";
import { ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

export function AssignmentDetailsPage() {
  const { assignmentId = "" } = useParams();
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const isTeacher = user?.role === "teacher" || user?.role === "admin";
  const assignmentQuery = useApiQuery<AssignmentDetails>(() => apiRequest(`/assignments/${assignmentId}`), [assignmentId]);
  const authoringQuery = useApiQuery<AssignmentAuthoringDetails | null>(
    () => isTeacher ? apiRequest(`/assignments/${assignmentId}/authoring`) : Promise.resolve(null),
    [assignmentId, isTeacher],
  );
  const submissionsQuery = useApiQuery<Submission[]>(
    () => isTeacher ? apiRequest(`/assignments/${assignmentId}/submissions`) : Promise.resolve([]),
    [assignmentId, isTeacher],
  );
  const coursesQuery = useApiQuery<Course[]>(() => apiRequest("/courses"), []);
  const selectedSubmissionId = searchParams.get("submission");

  useEffect(() => {
    if (!isTeacher || selectedSubmissionId || !submissionsQuery.data?.length) return;
    const firstSubmitted = submissionsQuery.data.find((submission) => submission.status === "submitted") ?? submissionsQuery.data[0];
    setSearchParams({ submission: firstSubmitted.id }, { replace: true, preventScrollReset: true });
  }, [isTeacher, selectedSubmissionId, setSearchParams, submissionsQuery.data]);

  const courseTitle = useMemo(() => coursesQuery.data?.find((course) => course.id === assignmentQuery.data?.course_id)?.title, [assignmentQuery.data?.course_id, coursesQuery.data]);
  if (assignmentQuery.loading || (isTeacher && authoringQuery.loading)) return <PageLoader />;
  if (assignmentQuery.error || !assignmentQuery.data) return <ErrorState message={assignmentQuery.error ?? "Задание не найдено"} onRetry={() => void assignmentQuery.refetch()} />;
  if (isTeacher && (authoringQuery.error || !authoringQuery.data)) return <ErrorState message={authoringQuery.error ?? "Не удалось загрузить данные преподавателя"} onRetry={() => void authoringQuery.refetch()} />;
  const assignment = assignmentQuery.data;
  const hasInstructions = Boolean(assignment.instructions?.trim());

  return <div className="page-enter assignment-details-page">
    <Link className="back-link" to="/assignments">← Все задания</Link>
    <PageHeader
      eyebrow={courseTitle ?? "Домашняя работа"}
      title={assignment.title}
      description={assignment.description ?? "Описание задания не добавлено."}
      actions={<><StatusBadge status={assignment.recipient_status ?? assignment.status} />{assignment.is_overdue ? <Badge tone="danger">Просрочено</Badge> : null}</>}
    />

    <section id="content" className="assignment-brief anchored-section">
      <Card>
        <CardHeader title="Условия задания" subtitle={`${assignment.items.length} заданий · максимум ${assignment.max_score} баллов`} />
        <CardBody>
          <div className={`assignment-instructions${hasInstructions ? "" : " assignment-instructions--empty"}`}>{hasInstructions ? <p>{assignment.instructions}</p> : null}<div><span>Срок сдачи<strong>{formatDateTime(assignment.due_at)}</strong></span><span>Попытки<strong>{assignment.max_attempts}</strong></span><span>Темы<strong>{assignment.topics.map((topic) => topic.title).join(", ") || "Не указаны"}</strong></span></div></div>
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Критерии оценки" subtitle="По ним формируется итоговая оценка" />
        <CardBody className="rubric-list">{assignment.criteria.sort((a, b) => a.position - b.position).map((criterion) => <article key={criterion.id}><div><strong>{criterion.title}</strong><p>{criterion.description ?? "Описание не добавлено."}</p></div><Badge tone="neutral">до {criterion.max_score}</Badge></article>)}</CardBody>
      </Card>
      <Card className="assignment-items-card">
        <CardHeader title="Задания для выполнения" subtitle="Полный текст, который увидит ученик" />
        <CardBody>
          <AssignmentItemsPreview
            items={isTeacher && authoringQuery.data ? authoringQuery.data.items : assignment.items}
            showReferenceAnswers={isTeacher}
          />
        </CardBody>
      </Card>
    </section>

    {isTeacher && authoringQuery.data?.status === "draft" ? <section className="assignment-authoring-section"><AssignmentDraftEditor assignment={authoringQuery.data} onChanged={async () => { await Promise.all([authoringQuery.refetch(), assignmentQuery.refetch(), submissionsQuery.refetch()]); }} /></section> : null}

    <section id="work" className="anchored-section assignment-work-section">
      <div className="section-heading"><div><span className="eyebrow">{isTeacher ? "Проверка" : "Выполнение"}</span><h2>{isTeacher ? "Работы учеников" : "Моя работа"}</h2></div></div>
      {isTeacher && authoringQuery.data ? <TeacherReviewPanel
        assignment={authoringQuery.data}
        submissions={submissionsQuery.data ?? []}
        selectedId={selectedSubmissionId}
        onSelect={(submissionId) => setSearchParams({ submission: submissionId }, { preventScrollReset: true })}
        onQueueChanged={async () => { await Promise.all([submissionsQuery.refetch({ silent: true }), authoringQuery.refetch({ silent: true }), assignmentQuery.refetch({ silent: true })]); }}
      /> : <StudentSubmissionPanel assignment={assignment} />}
    </section>
  </div>;
}
