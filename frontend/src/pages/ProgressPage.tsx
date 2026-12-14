import { useEffect, useState } from "react";

import { ApiError, apiRequest } from "../api/client";
import type { AssignmentListItem, LearningPlan, MasteryProfile, StudentDashboard } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { MasteryRadar } from "../components/progress/MasteryRadar";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

export function ProgressPage() {
  const { user } = useAuth();
  const dashboardQuery = useApiQuery(
    () => user?.role === "student" ? apiRequest<StudentDashboard>("/dashboard/student") : Promise.resolve(null),
    [user?.role],
  );
  const assignmentCoursesQuery = useApiQuery(
    () => user?.role === "student" ? apiRequest<AssignmentListItem[]>("/assignments") : Promise.resolve([]),
    [user?.role],
  );
  const [courseId, setCourseId] = useState("");
  const [busyPlanItemId, setBusyPlanItemId] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const coursesById = new Map(
    dashboardQuery.data?.courses.map((course) => [course.id, { id: course.id, title: course.title }]) ?? [],
  );
  assignmentCoursesQuery.data?.forEach((assignment) => {
    if (!coursesById.has(assignment.course_id)) {
      coursesById.set(assignment.course_id, { id: assignment.course_id, title: assignment.course_title });
    }
  });
  const availableCourses = [...coursesById.values()].sort((first, second) => first.title.localeCompare(second.title, "ru"));
  useEffect(() => {
    if (availableCourses.length && !availableCourses.some((course) => course.id === courseId)) {
      setCourseId(availableCourses[0].id);
    }
  }, [assignmentCoursesQuery.data, courseId, dashboardQuery.data]);
  const masteryQuery = useApiQuery(
    () => courseId && user ? apiRequest<MasteryProfile>(`/courses/${courseId}/students/${user.id}/mastery`) : Promise.resolve(null),
    [courseId, user?.id],
  );
  const planQuery = useApiQuery(
    async () => {
      if (!courseId || !user) return null;
      try {
        return await apiRequest<LearningPlan>(`/courses/${courseId}/students/${user.id}/learning-plan`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
    [courseId, user?.id],
  );

  const updatePlanItemStatus = async (planId: string, itemId: string, status: "todo" | "in_progress" | "completed" | "skipped") => {
    setBusyPlanItemId(itemId);
    try {
      await apiRequest(`/learning-plans/${planId}/items/${itemId}/status`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      });
      await planQuery.refetch({ silent: true });
      setToast({ id: Date.now(), tone: "success", message: status === "completed" ? "Шаг отмечен выполненным" : "Статус шага обновлён" });
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось обновить шаг" });
    } finally {
      setBusyPlanItemId(null);
    }
  };

  if (dashboardQuery.loading) return <PageLoader />;
  if (dashboardQuery.error) return <ErrorState message={dashboardQuery.error} onRetry={() => void dashboardQuery.refetch()} />;
  if (user?.role !== "student") return <EmptyState title="Раздел ученика" text="Карта личного прогресса доступна в кабинете ученика." />;

  const mastery = masteryQuery.data;
  return (
    <div className="page-enter">
      <Toast notice={toast} onClose={() => setToast(null)} />
      <PageHeader
        title="Мой прогресс"
        actions={availableCourses.length ? (
          <label className="compact-select"><span>Курс</span><select value={courseId} onChange={(event) => setCourseId(event.target.value)}>{availableCourses.map((course) => <option value={course.id} key={course.id}>{course.title}</option>)}</select></label>
        ) : null}
      />
      {masteryQuery.loading ? <PageLoader /> : masteryQuery.error ? <ErrorState message={masteryQuery.error} onRetry={() => void masteryQuery.refetch()} /> : mastery ? (
        <>
          <section className="progress-hero" id="mastery">
            <Card className="radar-card"><CardHeader title="Карта усвоения тем" subtitle="Чем ближе контур к краю, тем увереннее навык" /><CardBody><MasteryRadar topics={mastery.topics} /></CardBody></Card>
            <div className="progress-summary">
              <Card><CardBody><span className="eyebrow">Общий уровень</span><div className="score-ring" style={{ "--score": mastery.overall_score ?? 0 } as React.CSSProperties}><strong>{mastery.overall_score ?? "—"}</strong><span>из 100</span></div><p>Уверенность оценки: {Math.round(mastery.overall_confidence * 100)}%</p></CardBody></Card>
              <Card><CardHeader title="Темы" subtitle={`${mastery.topics.length} тем в расчёте`} /><CardBody className="topic-list">{mastery.topics.map((topic) => (
                <article key={topic.topic_id}><div><strong>{topic.title}</strong><span>{topic.evidence_count} источника · {topic.mastery_score ?? "—"}%</span></div><div className="progress-bar"><i style={{ width: `${topic.mastery_score ?? 0}%` }} /></div>{topic.needs_attention ? <Badge tone="warning">Нужно внимание</Badge> : <Badge tone="success">Стабильно</Badge>}</article>
              ))}</CardBody></Card>
            </div>
          </section>
          <section className="dashboard-columns section-block" id="plan">
            <Card><CardHeader title="План обучения" subtitle={planQuery.data?.title ?? "Персональные шаги"} /><CardBody className="student-plan-list">{planQuery.loading ? <PageLoader /> : planQuery.data?.items.length ? [...planQuery.data.items].sort((a, b) => Number(a.status === "completed") - Number(b.status === "completed") || a.position - b.position).map((item) => (
              <article className={item.status === "completed" ? "student-plan-item is-complete" : "student-plan-item"} key={item.id}><span className={`student-plan-status-dot student-plan-status-dot--${item.status}`} /><div className="student-plan-item__copy"><div><h3>{item.title}</h3></div><p>{item.description}</p><small>Результат: {item.expected_outcome}</small><span>{item.estimated_minutes} минут · {formatDateTime(item.due_at)}</span></div><div className="student-plan-item__actions">{item.status === "todo" ? <><button className="button button--ghost" disabled={busyPlanItemId === item.id} onClick={() => void updatePlanItemStatus(planQuery.data!.id, item.id, "in_progress")}>Начать</button><button className="button button--primary" disabled={busyPlanItemId === item.id} onClick={() => void updatePlanItemStatus(planQuery.data!.id, item.id, "completed")}>Готово</button></> : null}{item.status === "in_progress" ? <><button className="button button--ghost" disabled={busyPlanItemId === item.id} onClick={() => void updatePlanItemStatus(planQuery.data!.id, item.id, "todo")}>Отложить</button><button className="button button--primary" disabled={busyPlanItemId === item.id} onClick={() => void updatePlanItemStatus(planQuery.data!.id, item.id, "completed")}>Готово</button></> : null}{item.status === "completed" ? <button className="button button--ghost" disabled={busyPlanItemId === item.id} onClick={() => void updatePlanItemStatus(planQuery.data!.id, item.id, "in_progress")}>Вернуть в работу</button> : null}{item.status === "skipped" ? <button className="button button--ghost" disabled={busyPlanItemId === item.id} onClick={() => void updatePlanItemStatus(planQuery.data!.id, item.id, "todo")}>Вернуть в план</button> : null}</div></article>
            )) : <EmptyState title="План ещё не опубликован" text="После публикации преподавателем шаги появятся здесь." />}</CardBody></Card>
            <Card id="recommendations"><CardHeader title="Рекомендации" subtitle="Что делать дальше" /><CardBody className="recommendation-list">{mastery.recommendations.length ? mastery.recommendations.map((item, index) => <article key={item}><span>{index + 1}</span><p>{item}</p></article>) : <EmptyState title="Нет рекомендаций" text="Нужно больше подтверждённых данных." />}</CardBody></Card>
          </section>
        </>
      ) : <EmptyState title="Недостаточно данных" text="Карта появится после проверенной работы или анализа занятия." />}
    </div>
  );
}
