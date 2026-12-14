import { Link } from "react-router-dom";

import { apiRequest } from "../../api/client";
import type { TeacherDashboard } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { ReviewQueueCard } from "../../components/dashboard/ReviewQueueCard";
import { DashboardScheduleCard } from "../../components/dashboard/TeacherScheduleCard";
import { ErrorState, PageLoader } from "../../components/ui/AsyncState";
import { Badge } from "../../components/ui/Badge";
import { PageHeader } from "../../components/ui/PageHeader";
import { useApiQuery } from "../../hooks/useApiQuery";
import { firstName, formatDateTime } from "../../lib/format";

export function TeacherDashboardPage() {
  const { user } = useAuth();
  const query = useApiQuery(() => apiRequest<TeacherDashboard>("/dashboard/teacher"), []);
  if (query.loading) return <PageLoader />;
  if (query.error || !query.data) return <ErrorState message={query.error ?? "Нет данных"} onRetry={() => void query.refetch()} />;
  const data = query.data;
  const nextLesson = data.upcoming_lessons[0];

  return (
    <div className="page-enter teacher-dashboard-page">
      <PageHeader
        eyebrow={new Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "long" }).format(new Date())}
        title={`Добрый день, ${firstName(user?.full_name ?? "")}`}
      />

      {nextLesson ? (
        <section className="hero-card">
          <Badge tone="info">Следующее занятие · {formatDateTime(nextLesson.scheduled_start_at)}</Badge>
          <div>
            <h2>{nextLesson.title}</h2>
            <p>{nextLesson.course_title}. Доски и материалы доступны в кабинете курса.</p>
          </div>
          <Link className="button button--light" to={`/lessons/${nextLesson.id}`}>Открыть занятие</Link>
        </section>
      ) : null}

      <section className="dashboard-columns" id="schedule">
        <DashboardScheduleCard courses={data.courses} initialLessons={data.upcoming_lessons} />
        <ReviewQueueCard items={data.review_queue} />
      </section>
    </div>
  );
}
