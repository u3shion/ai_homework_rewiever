import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { Course, CourseStatus, StudentDashboard, TeacherDashboard } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CreateCourseForm } from "../components/courses/CreateCourseForm";
import { CourseCard } from "../components/dashboard/CourseCard";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Card, CardBody } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";

const courseStatusSections: Array<{ status: CourseStatus; title: string }> = [
  { status: "active", title: "Активные" },
  { status: "draft", title: "Черновики" },
  { status: "completed", title: "Завершённые" },
  { status: "archived", title: "Архив" },
];

type CourseListItem =
  | { kind: "student"; course: StudentDashboard["courses"][number] }
  | { kind: "teacher"; course: TeacherDashboard["courses"][number] }
  | { kind: "admin"; course: Course };

export function CoursesPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const path = user?.role === "student" ? "/dashboard/student" : user?.role === "teacher" ? "/dashboard/teacher" : "/courses";
  const query = useApiQuery(() => apiRequest<StudentDashboard | TeacherDashboard | Course[]>(path), [path]);
  if (query.loading) return <PageLoader />;
  if (query.error || !query.data) return <ErrorState message={query.error ?? "Нет данных"} onRetry={() => void query.refetch()} />;

  const dashboardCourses = Array.isArray(query.data) ? null : query.data.courses;
  const courseItems: CourseListItem[] = dashboardCourses
    ? user?.role === "student"
      ? (dashboardCourses as StudentDashboard["courses"]).map((course) => ({ kind: "student", course }))
      : (dashboardCourses as TeacherDashboard["courses"]).map((course) => ({ kind: "teacher", course }))
    : (query.data as Course[]).map((course) => ({ kind: "admin", course }));

  return (
    <div className="page-enter">
      <PageHeader title="Курсы" actions={(user?.role === "teacher" || user?.role === "admin") && !creating ? <button className="button button--primary" onClick={() => setCreating(true)}>Новый курс</button> : null} />
      {creating ? <CreateCourseForm onCancel={() => setCreating(false)} onCreated={(course) => navigate(`/courses/${course.id}`)} /> : null}
      {courseItems.length ? (
        <div className="course-status-list">
          {courseStatusSections.map(({ status, title }) => {
            const items = courseItems.filter((item) => item.course.status === status);
            if (!items.length) return null;

            return (
              <section className="course-status-section" key={status}>
                <header className="course-status-section__header">
                  <h2>{title}</h2>
                  <span>{items.length}</span>
                </header>
                <div className={`course-grid${dashboardCourses ? " course-grid--wide" : ""}`}>
                  {items.map((item) => {
                    if (item.kind === "student") return <CourseCard key={item.course.id} kind="student" course={item.course} />;
                    if (item.kind === "teacher") return <CourseCard key={item.course.id} kind="teacher" course={item.course} />;
                    return (
                      <Link to={`/courses/${item.course.id}`} key={item.course.id}>
                        <Card><CardBody><h3>{item.course.title}</h3><p className="muted">{item.course.description ?? "Без описания"}</p></CardBody></Card>
                      </Link>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      ) : <EmptyState title="Курсов пока нет" text="После зачисления или создания курса он появится на этой странице." />}
    </div>
  );
}
