import { Link } from "react-router-dom";

import { apiRequest } from "../../api/client";
import type { StudentDashboard } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { AssignmentList } from "../../components/dashboard/AssignmentList";
import { CourseCard } from "../../components/dashboard/CourseCard";
import { LessonList } from "../../components/dashboard/LessonList";
import { ErrorState, PageLoader } from "../../components/ui/AsyncState";
import { Badge, StatusBadge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import { MetricCard } from "../../components/ui/MetricCard";
import { PageHeader } from "../../components/ui/PageHeader";
import { useApiQuery } from "../../hooks/useApiQuery";
import { firstName, formatDateTime } from "../../lib/format";

export function StudentDashboardPage() {
  const { user } = useAuth();
  const query = useApiQuery(() => apiRequest<StudentDashboard>("/dashboard/student"), []);
  if (query.loading) return <PageLoader />;
  if (query.error || !query.data) return <ErrorState message={query.error ?? "Нет данных"} onRetry={() => void query.refetch()} />;
  const data = query.data;
  const nextLesson = data.upcoming_lessons[0];

  return (
    <div className="page-enter">
      <PageHeader
        eyebrow={new Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "long" }).format(new Date())}
        title={`Привет, ${firstName(user?.full_name ?? "")}`}
        description="Здесь собраны ближайшие шаги и текущий прогресс по обучению."
        actions={nextLesson ? <Link className="button button--primary" to="/lessons">Открыть занятие</Link> : null}
      />

      <section className="metrics-grid" id="overview">
        <MetricCard label="Мои курсы" value={data.summary.course_count} hint="активные направления" icon="courses" />
        <MetricCard label="Ближайшие занятия" value={data.summary.upcoming_lesson_count} hint="в расписании" icon="calendar" tone="violet" />
        <MetricCard label="Активные задания" value={data.summary.pending_assignment_count} hint={`${data.summary.overdue_assignment_count} просрочено`} icon="assignment" tone="orange" />
        <MetricCard label="Шаги плана" value={data.summary.learning_plan_item_count} hint="осталось выполнить" icon="progress" tone="green" />
      </section>

      {nextLesson ? (
        <section className="hero-card">
          <div>
            <Badge tone="info">Следующее занятие · {formatDateTime(nextLesson.scheduled_start_at)}</Badge>
            <h2>{nextLesson.title}</h2>
            <p>{nextLesson.course_title}. Материалы и доски сохранятся в кабинете после занятия.</p>
          </div>
          <Link className="button button--light" to="/lessons">Перейти к занятию</Link>
        </section>
      ) : null}

      <section className="section-block">
        <div className="section-heading"><div><span className="eyebrow">Обучение</span><h2>Мои курсы</h2></div><Link to="/courses">Все курсы</Link></div>
        <div className="course-grid">
          {data.courses.map((course) => <CourseCard key={course.id} kind="student" course={course} />)}
        </div>
      </section>

      <section className="dashboard-columns" id="schedule">
        <Card>
          <CardHeader title="Ближайшие занятия" subtitle="Ваше актуальное расписание" action={<Link to="/lessons">Все занятия</Link>} />
          <CardBody className="card__body--flush"><LessonList lessons={data.upcoming_lessons.slice(0, 4)} compact /></CardBody>
        </Card>
        <Card>
          <CardHeader title="Персональный план" subtitle="Рекомендованные следующие шаги" action={<Link to="/progress#plan">Открыть</Link>} />
          <CardBody className="plan-list">
            {data.learning_plan_items.slice(0, 4).map((item) => (
              <article className="plan-item" key={item.id}>
                <span className={`priority-dot priority-dot--${item.priority}`} />
                <div><h3>{item.title}</h3><p>{item.course_title} · {item.estimated_minutes} минут</p></div>
                <StatusBadge status={item.status} />
              </article>
            ))}
          </CardBody>
        </Card>
      </section>

      <section className="section-block" id="focus">
        <Card>
          <CardHeader title="Активные задания" subtitle="Сначала показываем ближайшие сроки" action={<Link to="/assignments">Все задания</Link>} />
          <CardBody className="card__body--flush"><AssignmentList assignments={data.assignments.slice(0, 5)} /></CardBody>
        </Card>
      </section>
    </div>
  );
}
