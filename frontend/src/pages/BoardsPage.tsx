import { FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { Board, Course, CourseStudent, User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CourseSearch } from "../components/courses/CourseSearch";
import { StudentSearch } from "../components/students/StudentSearch";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody } from "../components/ui/Card";
import { Icon, type IconName } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

type BoardSubjectVisual = {
  icon: IconName;
  tone: string;
  label: string;
};

function getBoardSubjectVisual(courseTitle?: string): BoardSubjectVisual {
  const title = courseTitle?.toLocaleLowerCase("ru-RU") ?? "";
  if (/алгебр|геометр|математ/.test(title)) return { icon: "subjectMath", tone: "math", label: "Математика" };
  if (/биолог|окружающ|естествознан/.test(title)) return { icon: "subjectBiology", tone: "biology", label: "Биология" };
  if (/русск|англий|немец|француз|испан|язык/.test(title)) return { icon: "subjectLanguage", tone: "language", label: "Языки" };
  if (/литератур|чтени/.test(title)) return { icon: "subjectLiterature", tone: "literature", label: "Литература" };
  if (/физик/.test(title)) return { icon: "subjectPhysics", tone: "physics", label: "Физика" };
  if (/хими/.test(title)) return { icon: "subjectChemistry", tone: "chemistry", label: "Химия" };
  if (/истори|обществознан|право/.test(title)) return { icon: "subjectHistory", tone: "history", label: "История" };
  if (/географ/.test(title)) return { icon: "subjectGeography", tone: "geography", label: "География" };
  if (/информат|программ|робототех/.test(title)) return { icon: "subjectInformatics", tone: "informatics", label: "Информатика" };
  return { icon: "courses", tone: "default", label: "Учебный курс" };
}

export function BoardsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const studentsQuery = useApiQuery(
    () => user?.role === "teacher" ? apiRequest<User[]>("/teachers/me/students") : Promise.resolve(user ? [user] : []),
    [user?.id, user?.role],
  );
  const [courseId, setCourseId] = useState("");
  const [studentId, setStudentId] = useState("");
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const [createCourseId, setCreateCourseId] = useState("");
  const [createStudentIds, setCreateStudentIds] = useState<string[]>([]);
  const [createStudentQuery, setCreateStudentQuery] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [editingBoardId, setEditingBoardId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);

  const createStudentsQuery = useApiQuery(
    async () => {
      if (!createCourseId) return [];
      if (user?.role !== "teacher") return user ? [user] : [];
      const enrollments = await apiRequest<CourseStudent[]>(`/courses/${createCourseId}/students`);
      return enrollments
        .filter((enrollment) => enrollment.status === "active")
        .map((enrollment) => enrollment.student);
    },
    [createCourseId, user?.id, user?.role],
  );

  useEffect(() => {
    if (user?.role !== "teacher" && !studentId && user) setStudentId(user.id);
  }, [studentId, user]);

  const boardsQuery = useApiQuery(
    async () => {
      if (!courseId && !studentId) return [];
      try {
        const search = new URLSearchParams({ include_archived: String(includeArchived) });
        if (courseId) search.set("course_id", courseId);
        if (studentId) search.set("student_id", studentId);
        return await apiRequest<Board[]>(`/boards?${search.toString()}`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return [];
        throw error;
      }
    },
    [courseId, studentId, includeArchived],
  );
  const selectedCourse = useMemo(() => coursesQuery.data?.find((course) => course.id === courseId), [courseId, coursesQuery.data]);
  const selectedStudent = useMemo(() => studentsQuery.data?.find((student) => student.id === studentId), [studentId, studentsQuery.data]);
  const selectionSummary = selectedCourse?.title ?? selectedStudent?.full_name ?? "Выберите курс или ученика";
  const filteredCreateStudents = useMemo(() => {
    const query = createStudentQuery.trim().toLocaleLowerCase("ru-RU");
    return (createStudentsQuery.data ?? []).filter((student) => (
      !query
      || student.full_name.toLocaleLowerCase("ru-RU").includes(query)
      || student.email.toLocaleLowerCase("ru-RU").includes(query)
    ));
  }, [createStudentQuery, createStudentsQuery.data]);

  const openCreationForm = () => {
    setCreating(true);
    setTitle("");
    setCreateCourseId("");
    setCreateStudentIds([]);
    setCreateStudentQuery("");
    setToast(null);
  };

  const notify = (tone: ToastNotice["tone"], message: string) => {
    setToast({ id: Date.now(), tone, message });
  };

  const createBoard = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim() || !createCourseId || !createStudentIds.length) return;
    setBusy(true);
    try {
      await apiRequest("/boards", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          course_id: createCourseId,
          student_ids: createStudentIds,
          initial_state: { type: "excalidraw", version: 2, elements: [], appState: {} },
        }),
      });
      setCourseId(createCourseId);
      setStudentId("");
      setTitle("");
      setCreating(false);
      notify("success", "Доска создана, доступ выдан выбранным ученикам");
      await boardsQuery.refetch();
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось создать доску");
    } finally {
      setBusy(false);
    }
  };

  const renameBoard = async (board: Board) => {
    if (!editingTitle.trim() || editingTitle.trim() === board.title) {
      setEditingBoardId(null);
      return;
    }
    setBusy(true);
    try {
      await apiRequest(`/boards/${board.id}`, { method: "PATCH", body: JSON.stringify({ title: editingTitle.trim() }) });
      setEditingBoardId(null);
      notify("success", "Название доски сохранено");
      await boardsQuery.refetch();
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось переименовать доску");
    } finally {
      setBusy(false);
    }
  };

  const archiveBoard = async (board: Board) => {
    if (!window.confirm(`Переместить доску «${board.title}» в архив? Редактирование станет недоступно.`)) return;
    setBusy(true);
    try {
      await apiRequest(`/boards/${board.id}`, { method: "DELETE" });
      notify("success", "Доска перемещена в архив");
      await boardsQuery.refetch();
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось архивировать доску");
    } finally {
      setBusy(false);
    }
  };

  const restoreBoard = async (board: Board) => {
    setBusy(true);
    try {
      await apiRequest(`/boards/${board.id}/restore`, { method: "POST" });
      notify("success", "Доска возвращена из архива");
      await boardsQuery.refetch();
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось восстановить доску");
    } finally {
      setBusy(false);
    }
  };

  const deleteBoard = async (board: Board) => {
    if (!window.confirm(`Удалить доску «${board.title}» без возможности восстановления?`)) return;
    setBusy(true);
    try {
      await apiRequest(`/boards/${board.id}/permanent`, { method: "DELETE" });
      notify("success", "Доска удалена");
      await boardsQuery.refetch();
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось удалить доску");
    } finally {
      setBusy(false);
    }
  };

  if (coursesQuery.loading || studentsQuery.loading) return <PageLoader />;
  if (coursesQuery.error || studentsQuery.error) return <ErrorState message={coursesQuery.error ?? studentsQuery.error ?? "Ошибка"} />;
  return (
    <div className="page-enter">
      <PageHeader title="Доски" actions={<button className="button button--primary" onClick={creating ? () => setCreating(false) : openCreationForm}>{creating ? "Закрыть" : "Новая доска"}</button>} />
      <Card id="filters"><CardBody className="board-filters">
        <CourseSearch courses={coursesQuery.data ?? []} value={courseId} onChange={setCourseId} placeholder="Введите название курса" />
        {user?.role === "teacher" ? <StudentSearch students={studentsQuery.data ?? []} value={studentId} onChange={setStudentId} label="Ученик" placeholder="Введите имя" /> : null}
        <div className="board-filters__summary"><Icon name="board" /><div><strong>{selectionSummary}</strong><span>{boardsQuery.data?.length ?? 0} сохранённых досок</span></div></div>
        <label className="board-archive-toggle"><input type="checkbox" checked={includeArchived} onChange={(event) => setIncludeArchived(event.target.checked)} /><span>Показывать архив</span></label>
      </CardBody></Card>

      <Toast notice={toast} onClose={() => setToast(null)} />

      {creating ? <form className="board-create-form" onSubmit={createBoard}>
        <div className="board-create-form__heading"><div><h2>Новая доска</h2><p>Выберите курс и учеников, которым будет доступна общая доска.</p></div></div>
        <div className="board-create-form__fields">
          <label className="field"><span>Название доски</span><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Например, Формулы и примеры" autoFocus /></label>
          <CourseSearch courses={coursesQuery.data ?? []} value={createCourseId} onChange={(nextCourseId) => { setCreateCourseId(nextCourseId); setCreateStudentIds([]); setCreateStudentQuery(""); }} placeholder="Введите название курса" />
        </div>
        <fieldset className="board-access-picker" disabled={!createCourseId || createStudentsQuery.loading}>
          <legend>Ученики с доступом</legend>
          {createCourseId ? <div className="board-access-picker__search"><Icon name="search" size={17} /><input value={createStudentQuery} onChange={(event) => setCreateStudentQuery(event.target.value)} placeholder="Найти ученика" /></div> : <p className="board-access-picker__empty">Сначала выберите курс.</p>}
          {createStudentsQuery.loading ? <div className="board-access-picker__empty"><span className="spinner" /> Загружаем учеников…</div> : createCourseId && filteredCreateStudents.length ? <div className="board-access-picker__list">{filteredCreateStudents.map((student) => {
            const checked = createStudentIds.includes(student.id);
            return <label className={checked ? "board-access-picker__student is-selected" : "board-access-picker__student"} key={student.id}><input type="checkbox" checked={checked} onChange={() => setCreateStudentIds((current) => checked ? current.filter((id) => id !== student.id) : [...current, student.id])} /><span><strong>{student.full_name}</strong><small>{student.email}</small></span></label>;
          })}</div> : createCourseId && !createStudentsQuery.loading ? <p className="board-access-picker__empty">В курсе нет подходящих учеников.</p> : null}
        </fieldset>
        <div className="board-create-form__footer"><span>{createStudentIds.length ? `Выбрано учеников: ${createStudentIds.length}` : "Выберите хотя бы одного ученика"}</span><div><button type="button" className="button button--ghost" onClick={() => setCreating(false)}>Отмена</button><button className="button button--primary" disabled={busy || !title.trim() || !createCourseId || !createStudentIds.length}>{busy ? "Создаём…" : "Создать доску"}</button></div></div>
      </form> : null}

      <section id="boards-list" className="section-block">
        {boardsQuery.loading ? <PageLoader /> : boardsQuery.error ? <ErrorState message={boardsQuery.error} onRetry={() => void boardsQuery.refetch()} /> : boardsQuery.data?.length ? (
          <div className="board-grid">{boardsQuery.data.map((board) => {
            const courseTitle = coursesQuery.data?.find((course) => course.id === board.course_id)?.title;
            const subject = getBoardSubjectVisual(courseTitle);
            return (
            <article className="board-card" key={board.id} role="link" tabIndex={0} aria-label={`Открыть доску «${board.title}»`} onClick={(event) => { if ((event.target as HTMLElement).closest("button, input, form")) return; navigate(`/boards/${board.id}`); }} onKeyDown={(event) => { if ((event.target as HTMLElement).closest("button, input, form")) return; if (event.key === "Enter" || event.key === " ") { event.preventDefault(); navigate(`/boards/${board.id}`); } }}>
              <div className={`board-card__preview board-card__preview--${subject.tone}`} aria-label={`Предмет: ${subject.label}`}><span className="board-card__subject-icon"><Icon name={subject.icon} size={66} /></span></div>
              <div className="board-card__content"><div>{board.status === "archived" ? <div className="board-card__badges"><Badge tone="neutral">В архиве</Badge></div> : null}{editingBoardId === board.id ? <form className="board-rename-form" onSubmit={(event) => { event.preventDefault(); void renameBoard(board); }}><input value={editingTitle} onChange={(event) => setEditingTitle(event.target.value)} autoFocus /><button className="icon-button" disabled={busy} aria-label="Сохранить название" title="Сохранить"><Icon name="download" size={17} /></button><button type="button" className="icon-button" onClick={() => setEditingBoardId(null)} aria-label="Отменить переименование" title="Отмена"><Icon name="close" size={17} /></button></form> : <><h3>{board.title}</h3><p>{coursesQuery.data?.find((course) => course.id === board.course_id)?.title} · {(board.student_ids?.length ? board.student_ids : [board.student_id]).map((id) => studentsQuery.data?.find((student) => student.id === id)?.full_name).filter(Boolean).join(", ")}</p><p>Обновлено {formatDateTime(board.updated_at)}</p></>}</div></div>
              <div className="board-card__footer"><div className="board-card__actions">{board.status === "active" && editingBoardId !== board.id ? <><button className="icon-button" disabled={busy} onClick={() => { setEditingBoardId(board.id); setEditingTitle(board.title); }} aria-label="Переименовать доску" title="Переименовать"><Icon name="edit" size={17} /></button><button className="icon-button" disabled={busy} onClick={() => void archiveBoard(board)} aria-label="Переместить доску в архив" title="В архив"><Icon name="archive" size={17} /></button><button className="icon-button icon-button--danger" disabled={busy} onClick={() => void deleteBoard(board)} aria-label="Удалить доску" title="Удалить"><Icon name="trash" size={17} /></button></> : board.status === "archived" ? <><button className="icon-button" disabled={busy} onClick={() => void restoreBoard(board)} aria-label="Вернуть доску из архива" title="Вернуть из архива"><Icon name="undo" size={17} /></button><button className="icon-button icon-button--danger" disabled={busy} onClick={() => void deleteBoard(board)} aria-label="Удалить доску" title="Удалить"><Icon name="trash" size={17} /></button></> : null}</div></div>
            </article>
          );})}</div>
        ) : <EmptyState title="Досок пока нет" text="Создайте первую доску и выберите, каким ученикам она будет доступна." />}
      </section>
    </div>
  );
}
