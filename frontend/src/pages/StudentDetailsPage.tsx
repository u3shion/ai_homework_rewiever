import { useEffect, useMemo } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { Board, Course, CourseStudent, Lesson, MasteryProfile, User } from "../api/types";
import { MasteryRadar } from "../components/progress/MasteryRadar";
import { LearningPlanPanel } from "../components/students/LearningPlanPanel";
import { BackButton } from "../components/routing/BackButton";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { StatusBadge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

export function StudentDetailsPage() {
  const { studentId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedCourseId = searchParams.get("course") ?? "";
  const studentsQuery = useApiQuery(() => apiRequest<User[]>("/teachers/me/students"), []);
  const coursesQuery = useApiQuery(async () => {
    const courses = await apiRequest<Course[]>("/courses");
    const memberships = await Promise.all(courses.map(async (course) => {
      const students = await apiRequest<CourseStudent[]>(`/courses/${course.id}/students`);
      return students.some((item) => item.student.id === studentId && item.status !== "removed") ? course : null;
    }));
    return memberships.filter((course): course is Course => course !== null);
  }, [studentId]);

  useEffect(() => {
    if (!selectedCourseId && coursesQuery.data?.[0]) setSearchParams({ course: coursesQuery.data[0].id }, { replace: true });
  }, [coursesQuery.data, selectedCourseId, setSearchParams]);

  const masteryQuery = useApiQuery(
    () => selectedCourseId ? apiRequest<MasteryProfile>(`/courses/${selectedCourseId}/students/${studentId}/mastery`) : Promise.resolve(null),
    [selectedCourseId, studentId],
  );
  const lessonsQuery = useApiQuery(
    () => selectedCourseId ? apiRequest<Lesson[]>(`/courses/${selectedCourseId}/lessons`) : Promise.resolve([]),
    [selectedCourseId],
  );
  const boardsQuery = useApiQuery(async () => {
    if (!selectedCourseId) return [];
    try {
      return await apiRequest<Board[]>(`/courses/${selectedCourseId}/students/${studentId}/boards`);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return [];
      throw error;
    }
  }, [selectedCourseId, studentId]);

  const student = studentsQuery.data?.find((item) => item.id === studentId);
  const selectedCourse = coursesQuery.data?.find((item) => item.id === selectedCourseId);
  const lessons = useMemo(() => [...(lessonsQuery.data ?? [])].sort((a, b) => Date.parse(b.scheduled_start_at) - Date.parse(a.scheduled_start_at)), [lessonsQuery.data]);
  const mastery = masteryQuery.data;

  if (studentsQuery.loading || coursesQuery.loading) return <PageLoader />;
  if (studentsQuery.error || coursesQuery.error) return <ErrorState message={studentsQuery.error ?? coursesQuery.error ?? "Не удалось открыть профиль"} />;
  if (!student) return <ErrorState message="Ученик не найден или больше не связан с преподавателем." />;

  return (
    <div className="page-enter student-details-page">
      <BackButton fallback="/students" />
      <PageHeader
        eyebrow="Профиль ученика"
        title={student.full_name}
        description={student.email}
        actions={coursesQuery.data?.length ? <label className="compact-select"><span>Курс</span><select value={selectedCourseId} onChange={(event) => setSearchParams({ course: event.target.value })}>{coursesQuery.data.map((course) => <option value={course.id} key={course.id}>{course.title}</option>)}</select></label> : null}
      />

      {!selectedCourseId ? <EmptyState title="Нет доступных курсов" text="Зачислите ученика на курс, чтобы открыть аналитику." /> : masteryQuery.loading ? <PageLoader /> : masteryQuery.error ? <ErrorState message={masteryQuery.error} onRetry={() => void masteryQuery.refetch()} /> : mastery ? <>
        <section id="mastery" className="student-mastery-grid anchored-section">
          <Card className="radar-card"><CardHeader title="Карта усвоения тем" subtitle={`Уверенность общей оценки: ${Math.round(mastery.overall_confidence * 100)}%`} /><CardBody><MasteryRadar topics={mastery.topics} /></CardBody></Card>
        </section>

        <section id="learning-plan" className="student-learning-plan anchored-section"><div className="section-heading"><div><span className="eyebrow">Персональная траектория</span><h2>План обучения</h2></div></div><LearningPlanPanel courseId={selectedCourseId} studentId={studentId} /></section>

        <section id="materials" className="student-materials anchored-section">
          <div className="section-heading"><div><span className="eyebrow">История и файлы</span><h2>Материалы ученика</h2></div></div>
          <div className="course-split-grid">
            <Card><CardHeader title="Ближайшие занятия" subtitle={selectedCourse?.title} /><CardBody className="course-entity-list">{lessons.length ? lessons.slice(0, 5).map((lesson) => <Link className="course-entity-row" to={`/lessons/${lesson.id}`} key={lesson.id}><div className="entity-row__icon"><Icon name="calendar" /></div><div><strong>{lesson.title}</strong><span>{formatDateTime(lesson.scheduled_start_at)}</span></div><StatusBadge status={lesson.status} /></Link>) : <EmptyState title="Занятий пока нет" text="История появится после первого урока." />}</CardBody></Card>
            <Card><CardHeader title="Доски ученика" subtitle={`${boardsQuery.data?.length ?? 0} сохранено`} /><CardBody className="course-entity-list">{boardsQuery.loading ? <PageLoader /> : boardsQuery.data?.length ? boardsQuery.data.slice(0, 5).map((board) => <Link className="course-entity-row" to={`/boards/${board.id}`} key={board.id}><div className="entity-row__icon"><Icon name="board" /></div><div><strong>{board.title}</strong><span>Версия {board.state_version} · {formatDateTime(board.updated_at)}</span></div><Icon name="chevron" /></Link>) : <EmptyState title="Досок пока нет" text="Создайте первую доску для этого ученика." />}</CardBody></Card>
          </div>
        </section>
      </> : <EmptyState title="Недостаточно данных" text="Карта прогресса появится после проверки домашней работы или анализа занятия." />}
    </div>
  );
}
