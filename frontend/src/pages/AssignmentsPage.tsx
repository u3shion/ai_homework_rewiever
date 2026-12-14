import { useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { Assignment, AssignmentDetails, AssignmentListItem, StudentDashboard } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Card, CardBody } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

export function AssignmentsPage() {
  const { user } = useAuth();
  const assignmentsQuery = useApiQuery(() => apiRequest<AssignmentListItem[]>("/assignments"), []);
  const assignmentIds = assignmentsQuery.data?.map((assignment) => assignment.id).join(",") ?? "";
  const detailsQuery = useApiQuery(
    () => user?.role === "student" && assignmentsQuery.data
      ? Promise.all(assignmentsQuery.data.map((assignment) => apiRequest<AssignmentDetails>(`/assignments/${assignment.id}`)))
      : Promise.resolve([]),
    [assignmentIds, user?.role],
  );
  const studentDashboardQuery = useApiQuery(
    () => user?.role === "student" ? apiRequest<StudentDashboard>("/dashboard/student") : Promise.resolve(null),
    [user?.role],
  );
  const [archivingId, setArchivingId] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  if (assignmentsQuery.loading) return <PageLoader />;
  if (assignmentsQuery.error || !assignmentsQuery.data) return <ErrorState message={assignmentsQuery.error ?? "Нет данных"} onRetry={() => void assignmentsQuery.refetch()} />;
  const dashboardStatus = new Map(studentDashboardQuery.data?.assignments.map((item) => [item.id, item]) ?? []);
  const detailedStatus = new Map(detailsQuery.data?.map((item) => [item.id, item]) ?? []);
  const canManage = user?.role === "teacher" || user?.role === "admin";
  const statusFor = (assignment: Assignment) => detailedStatus.get(assignment.id)?.recipient_status ?? dashboardStatus.get(assignment.id)?.recipient_status ?? assignment.status;
  const isActive = (assignment: Assignment) => user?.role === "student"
    ? ["assigned", "in_progress", "submitted", "in_review", "changes_requested"].includes(statusFor(assignment))
    : assignment.status === "published";
  const active = assignmentsQuery.data.filter(isActive);
  const drafts = canManage ? assignmentsQuery.data.filter((item) => item.status === "draft") : [];
  const archived = assignmentsQuery.data.filter((item) => canManage
    ? ["closed", "archived"].includes(item.status)
    : !isActive(item));

  const archiveAssignment = async (assignment: Assignment) => {
    if (!window.confirm(`Перенести задание «${assignment.title}» в архив?`)) return;
    setArchivingId(assignment.id);
    try {
      await apiRequest(`/assignments/${assignment.id}/archive`, { method: "POST" });
      await assignmentsQuery.refetch({ silent: true });
      setToast({ id: Date.now(), tone: "success", message: "Задание перенесено в архив." });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось перенести задание в архив." });
    } finally {
      setArchivingId(null);
    }
  };

  const grid = (items: AssignmentListItem[], showCourse = true) => items.length ? (
    <div className="assignment-grid">
      {items.map((assignment) => {
        const personalized = dashboardStatus.get(assignment.id);
        const status = statusFor(assignment);
        return (
          <article className={`assignment-card${canManage && assignment.status !== "archived" ? " assignment-card--archivable" : ""}`} key={assignment.id}>
            <Link className="assignment-card__link" to={`/assignments/${assignment.id}`}>
              <header><div className="entity-row__icon"><Icon name="assignment" size={20} /></div><StatusBadge status={status} /></header>
              <div>{showCourse ? <span>{assignment.course_title}</span> : null}<h3>{assignment.title}</h3><p>{assignment.description ?? "Описание задания не добавлено."}</p></div>
              <footer><span>Срок: {formatDateTime(assignment.due_at)}</span>{personalized?.is_overdue ? <Badge tone="danger">Просрочено</Badge> : <strong>{assignment.max_score} баллов</strong>}</footer>
            </Link>
            {canManage && assignment.status !== "archived" ? <button className="assignment-card__archive-button" type="button" title="Перенести в архив" aria-label={`Перенести задание «${assignment.title}» в архив`} disabled={archivingId !== null} onClick={() => void archiveAssignment(assignment)}><Icon name="archive" size={18} /></button> : null}
          </article>
        );
      })}
    </div>
  ) : <EmptyState title="Нет заданий" text="В этой группе пока нет заданий." />;

  const groupedGrid = (items: AssignmentListItem[], scope: string) => {
    if (!items.length) return <EmptyState title="Нет заданий" text="В этой группе пока нет заданий." />;
    const groups = new Map<string, AssignmentListItem[]>();
    items.forEach((assignment) => groups.set(assignment.course_id, [...(groups.get(assignment.course_id) ?? []), assignment]));
    return <div className="assignment-course-groups">
      {[...groups.entries()]
        .sort(([, firstAssignments], [, secondAssignments]) => firstAssignments[0].course_title.localeCompare(secondAssignments[0].course_title, "ru"))
        .map(([courseId, courseAssignments]) => {
          const headingId = `${scope}-course-${courseId}`;
          return <section className="assignment-course-group" aria-labelledby={headingId} key={courseId}>
            <div className="assignment-course-group__heading"><h2 id={headingId}>{courseAssignments[0].course_title}</h2><span className="counter">{courseAssignments.length}</span></div>
            {grid(courseAssignments, false)}
          </section>;
        })}
    </div>;
  };

  return (
    <div className="page-enter">
      <Toast notice={toast} onClose={() => setToast(null)} />
      <PageHeader title="Задания" actions={user?.role === "teacher" || user?.role === "admin" ? <Link className="button button--primary" to="/assignments/new">Новое задание</Link> : null} />
      <Card><CardBody>
        <section id="active" className="anchored-section"><div className="section-heading assignment-status-heading"><span className="eyebrow">В работе</span><span className="counter">{active.length}</span></div>{groupedGrid(active, "active")}</section>
        {canManage ? <section id="drafts" className="anchored-section"><div className="section-heading"><div><span className="eyebrow">Подготовка</span><h2>Черновики</h2></div><span className="counter">{drafts.length}</span></div>{grid(drafts)}</section> : null}
        <section id="archive" className="anchored-section"><div className="section-heading assignment-status-heading"><span className="eyebrow">Завершённые</span><span className="counter">{archived.length}</span></div>{groupedGrid(archived, "completed")}</section>
      </CardBody></Card>
    </div>
  );
}
