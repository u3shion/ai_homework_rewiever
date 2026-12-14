import { Link } from "react-router-dom";

import { apiRequest } from "../../api/client";
import type { StudentDashboard } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { AssignmentList } from "../../components/dashboard/AssignmentList";
import { CourseCard } from "../../components/dashboard/CourseCard";
import { DashboardScheduleCard } from "../../components/dashboard/TeacherScheduleCard";
import { ErrorState, PageLoader } from "../../components/ui/AsyncState";
import { Badge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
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
  const nextLessonIsCurrent = Boolean(nextLesson
    && Date.parse(nextLesson.scheduled_start_at) <= Date.now()
    && Date.parse(nextLesson.scheduled_end_at) >= Date.now());
  const activeCourses = data.courses.filter((course) => course.status === "active");

  return (
    <div className="page-enter student-dashboard-page">
      <PageHeader
        eyebrow={new Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "long" }).format(new Date())}
        title={`Привет, ${firstName(user?.full_name ?? "")}`}
      />

      <section className="hero-card">
        <Badge tone={nextLesson ? "info" : "neutral"}>{nextLesson ? nextLessonIsCurrent ? "Текущее занятие" : `Следующее занятие · ${formatDateTime(nextLesson.scheduled_start_at)}` : "Ближайшее занятие"}</Badge>
        <div>
          <h2>{nextLesson ? nextLesson.title : "Занятий пока нет"}</h2>
          <p>{nextLesson ? `${nextLesson.course_title}. Материалы и доски сохранятся в кабинете после занятия.` : "Новое занятие появится здесь после того, как преподаватель добавит его в расписание."}</p>
        </div>
        {nextLesson ? <Link className="button button--light" to={`/lessons/${nextLesson.id}`}>Перейти к занятию</Link> : null}
      </section>

      <section className="section-block">
        <div className="section-heading"><div><span className="eyebrow">Обучение</span><h2>Мои курсы</h2></div><Link to="/courses">Все курсы</Link></div>
        <div className="course-grid">
          {activeCourses.map((course) => <CourseCard key={course.id} kind="student" course={course} />)}
        </div>
      </section>

      <section className="dashboard-columns" id="schedule">
        <DashboardScheduleCard courses={activeCourses} initialLessons={data.upcoming_lessons} />
        <Card className="dashboard-active-assignments-card">
          <CardHeader title="Активные задания" subtitle="Сначала показываем ближайшие сроки" action={<Link to="/assignments">Все задания</Link>} />
          <CardBody className="card__body--flush"><AssignmentList assignments={data.assignments.slice(0, 3)} /></CardBody>
        </Card>
      </section>
    </div>
  );
}
