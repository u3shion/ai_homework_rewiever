import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { Assignment, Board, Course, CourseStudent, Lesson, Subject } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CourseManagementPanel } from "../components/courses/CourseManagementPanel";
import { BackButton } from "../components/routing/BackButton";
import { StudentSearch } from "../components/students/StudentSearch";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { StatusBadge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";
import { getSubjectVisual } from "../lib/subjectVisual";

export function CourseDetailsPage() {
  const { courseId = "" } = useParams();
  const { user } = useAuth();
  const isTeacher = user?.role === "teacher" || user?.role === "admin";
  const courseQuery = useApiQuery(() => apiRequest<Course>(`/courses/${courseId}`), [courseId]);
  const studentsQuery = useApiQuery(() => isTeacher ? apiRequest<CourseStudent[]>(`/courses/${courseId}/students`) : Promise.resolve([]), [courseId, isTeacher]);
  const lessonsQuery = useApiQuery(() => apiRequest<Lesson[]>(`/courses/${courseId}/lessons`), [courseId]);
  const assignmentsQuery = useApiQuery(
    async () => (await apiRequest<Assignment[]>("/assignments")).filter((item) => item.course_id === courseId),
    [courseId],
  );
  const subjectQuery = useApiQuery(
    () => courseQuery.data ? apiRequest<Subject>(`/subjects/${courseQuery.data.subject_id}`) : Promise.resolve(null),
    [courseQuery.data?.subject_id],
  );
  const [selectedStudentId, setSelectedStudentId] = useState("");
  const [editingCourse, setEditingCourse] = useState(false);

  useEffect(() => {
    if (user?.role === "student") {
      setSelectedStudentId(user.id);
      return;
    }
    if (selectedStudentId && !studentsQuery.data?.some((item) => item.student.id === selectedStudentId)) setSelectedStudentId("");
  }, [selectedStudentId, studentsQuery.data, user?.id, user?.role]);

  const boardsQuery = useApiQuery(
    async () => {
      try {
        const search = new URLSearchParams({ course_id: courseId });
        if (selectedStudentId) search.set("student_id", selectedStudentId);
        return await apiRequest<Board[]>(`/boards?${search.toString()}`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return [];
        throw error;
      }
    },
    [courseId, selectedStudentId],
  );

  const lessons = lessonsQuery.data ?? [];
  const assignments = assignmentsQuery.data ?? [];
  const now = useMemo(() => Date.now(), [courseId]);
  const upcomingLessons = useMemo(
    () => lessons.filter((lesson) => new Date(lesson.scheduled_end_at).getTime() >= now && !["completed", "cancelled"].includes(lesson.status))
      .sort((a, b) => Date.parse(a.scheduled_start_at) - Date.parse(b.scheduled_start_at)),
    [lessons, now],
  );
  if (courseQuery.loading || studentsQuery.loading || lessonsQuery.loading || assignmentsQuery.loading) return <PageLoader />;
  if (courseQuery.error || !courseQuery.data) return <ErrorState message={courseQuery.error ?? "Курс не найден"} onRetry={() => void courseQuery.refetch()} />;
  const course = courseQuery.data;
  const subject = subjectQuery.data;
  const subjectVisual = getSubjectVisual(subject?.name ?? course.title);
  const students = studentsQuery.data ?? [];

  return (
    <div className="page-enter course-details-page">
      <BackButton fallback="/courses" />
      <PageHeader
        eyebrow={subject?.name ?? "Учебный курс"}
        title={course.title}
        description={course.description ?? "Описание курса пока не добавлено."}
        actions={<div className="course-header-actions"><StatusBadge status={course.status} />{isTeacher ? <button className="icon-button course-title-edit-button" type="button" aria-label={editingCourse ? "Закрыть редактирование курса" : "Редактировать курс"} title={editingCourse ? "Закрыть редактирование" : "Редактировать курс"} onClick={() => setEditingCourse((value) => !value)}><Icon name="edit" size={19} /></button> : null}</div>}
      />

      {isTeacher ? <section className="course-management-section"><CourseManagementPanel course={course} enrollments={students} editing={editingCourse} onEditingChange={setEditingCourse} onChanged={async () => { await Promise.all([courseQuery.refetch(), studentsQuery.refetch()]); }} /></section> : null}

      <div className="course-primary-widgets">
        <section id="lessons" className="course-section anchored-section">
          <Card className="course-primary-widget"><CardHeader title="Ближайшие занятия" subtitle={`${upcomingLessons.length} в расписании`} action={<Link to="/lessons">Все занятия</Link>} /><CardBody className={upcomingLessons.length ? "course-entity-list" : undefined}>
            {upcomingLessons.length ? upcomingLessons.slice(0, 4).map((lesson) => <Link className="course-entity-row" to={`/lessons/${lesson.id}`} key={lesson.id}><div className="entity-row__icon"><Icon name="calendar" /></div><div><strong>{lesson.title}</strong><span>{formatDateTime(lesson.scheduled_start_at)}</span></div><StatusBadge status={lesson.status} /></Link>) : <EmptyState title="Нет ближайших занятий" text="Новые занятия появятся после планирования." />}
          </CardBody></Card>
        </section>

        <section id="assignments" className="course-section anchored-section">
          <Card className="course-primary-widget"><CardHeader title="Задания" subtitle={`${assignments.length} в курсе`} action={<Link to="/assignments">Все задания</Link>} /><CardBody>
            {assignments.length ? <div className="course-assignment-strip">{assignments.slice(0, 4).map((assignment) => <Link to={`/assignments/${assignment.id}`} key={assignment.id}><div className="entity-row__icon"><Icon name="assignment" /></div><div><StatusBadge status={assignment.status} /><h3>{assignment.title}</h3><p>{assignment.description ?? "Без описания"}</p><span>до {assignment.max_score} баллов · {formatDateTime(assignment.due_at)}</span></div></Link>)}</div> : <EmptyState title="Заданий пока нет" text="Опубликованные и черновые задания курса появятся здесь." />}
          </CardBody></Card>
        </section>
      </div>

      <section id="boards" className="course-section anchored-section">
        <div className="section-heading"><div><span className="eyebrow">Рабочие материалы</span><h2>Интерактивные доски</h2></div><Link to="/boards">Все доски</Link></div>
        {isTeacher && students.length ? <div className="course-student-select"><StudentSearch students={students.map(({ student }) => student)} value={selectedStudentId} onChange={setSelectedStudentId} label="Ученик" placeholder="Введите имя" /></div> : null}
        {boardsQuery.loading ? <PageLoader /> : boardsQuery.error ? <ErrorState message={boardsQuery.error} onRetry={() => void boardsQuery.refetch()} /> : boardsQuery.data?.length ? <div className="course-board-list">{boardsQuery.data.slice(0, 4).map((board) => <Link to={`/boards/${board.id}`} key={board.id}><span className={`course-board-list__preview course-board-list__preview--${subjectVisual.tone}`} aria-label={`Предмет: ${subjectVisual.label}`}><Icon name={subjectVisual.icon} size={31} /></span><div><h3>{board.title}</h3><p>Обновлено {formatDateTime(board.updated_at)}</p></div><Icon name="chevron" /></Link>)}</div> : <EmptyState title="Досок пока нет" text="Создайте доску в разделе материалов курса." />}
      </section>
    </div>
  );
}
