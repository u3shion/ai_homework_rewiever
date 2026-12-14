import { FormEvent, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { Board, Course, CourseStudent, User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CourseSearch } from "../components/courses/CourseSearch";
import { StudentSearch } from "../components/students/StudentSearch";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";
import { getSubjectVisual } from "../lib/subjectVisual";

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
  const [studentTab, setStudentTab] = useState<"personal" | "shared" | "archive">("shared");
  const isStudent = user?.role === "student";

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

  const boardsQuery = useApiQuery(
    async () => {
      if (isStudent) {
        return apiRequest<Board[]>("/boards?include_archived=true");
      }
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
    [courseId, studentId, includeArchived, isStudent],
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
    if (isStudent) setStudentTab("personal");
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
    if (!title.trim()) return;
    if (!isStudent && (!createCourseId || !createStudentIds.length)) return;
    setBusy(true);
    try {
      await apiRequest(isStudent ? "/boards/personal" : "/boards", {
        method: "POST",
        body: JSON.stringify(isStudent ? {
          title: title.trim(),
          initial_state: { type: "excalidraw", version: 2, elements: [], appState: {} },
        } : {
          title: title.trim(),
          course_id: createCourseId,
          student_ids: createStudentIds,
          initial_state: { type: "excalidraw", version: 2, elements: [], appState: {} },
        }),
      });
      if (isStudent) {
        setStudentTab("personal");
      } else {
        setCourseId(createCourseId);
        setStudentId("");
      }
      setTitle("");
      setCreating(false);
      notify("success", isStudent ? "Личная доска создана" : "Доска создана, доступ выдан выбранным ученикам");
      await boardsQuery.refetch({ silent: true });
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

  const allBoards = boardsQuery.data ?? [];
  const personalBoards = allBoards.filter((board) => board.scope === "personal" && board.status === "active");
  const sharedBoards = allBoards.filter((board) => board.scope === "shared" && board.status === "active");
  const archivedBoards = allBoards.filter((board) => board.status === "archived");
  const groupByCourse = (boards: Board[]) => {
    const groups = new Map<string, Board[]>();
    boards.forEach((board) => {
      const key = board.course_id ?? "personal";
      groups.set(key, [...(groups.get(key) ?? []), board]);
    });
    return [...groups.entries()].sort(([, first], [, second]) => (
      (first[0].course_title ?? "Личные доски").localeCompare(
        second[0].course_title ?? "Личные доски",
        "ru",
      )
    ));
  };

  const renderBoardGrid = (boards: Board[]) => (
    <div className="board-grid">{boards.map((board) => {
      const courseTitle = board.course_title
        ?? coursesQuery.data?.find((course) => course.id === board.course_id)?.title;
      const subject = getSubjectVisual(courseTitle);
      const canManageBoard = user?.role === "teacher" || (isStudent && board.scope === "personal");
      const studentNames = (board.student_ids?.length ? board.student_ids : [board.student_id])
        .map((id) => studentsQuery.data?.find((student) => student.id === id)?.full_name)
        .filter(Boolean)
        .join(", ");
      return (
        <article className="board-card" key={board.id} role="link" tabIndex={0} aria-label={`Открыть доску «${board.title}»`} onClick={(event) => { if ((event.target as HTMLElement).closest("button, input, form")) return; navigate(`/boards/${board.id}`); }} onKeyDown={(event) => { if ((event.target as HTMLElement).closest("button, input, form")) return; if (event.key === "Enter" || event.key === " ") { event.preventDefault(); navigate(`/boards/${board.id}`); } }}>
          <div className={`board-card__preview board-card__preview--${subject.tone}`} aria-label={board.scope === "personal" ? "Личная доска" : `Предмет: ${subject.label}`}><span className="board-card__subject-icon"><Icon name={board.scope === "personal" ? "board" : subject.icon} size={66} /></span></div>
          <div className="board-card__content"><div>{board.status === "archived" ? <div className="board-card__badges"><Badge tone="neutral">В архиве</Badge></div> : null}{editingBoardId === board.id ? <form className="board-rename-form" onSubmit={(event) => { event.preventDefault(); void renameBoard(board); }}><input value={editingTitle} onChange={(event) => setEditingTitle(event.target.value)} autoFocus /><button className="icon-button" disabled={busy} aria-label="Сохранить название" title="Сохранить"><Icon name="download" size={17} /></button><button type="button" className="icon-button" onClick={() => setEditingBoardId(null)} aria-label="Отменить переименование" title="Отмена"><Icon name="close" size={17} /></button></form> : <><h3>{board.title}</h3><p>{board.scope === "personal" ? "Личная доска" : [courseTitle, user?.role === "teacher" ? studentNames : null].filter(Boolean).join(" · ")}</p><p>Обновлено {formatDateTime(board.updated_at)}</p></>}</div></div>
          <div className="board-card__footer"><div className="board-card__actions">{canManageBoard && board.status === "active" && editingBoardId !== board.id ? <><button className="icon-button" disabled={busy} onClick={() => { setEditingBoardId(board.id); setEditingTitle(board.title); }} aria-label="Переименовать доску" title="Переименовать"><Icon name="edit" size={17} /></button><button className="icon-button" disabled={busy} onClick={() => void archiveBoard(board)} aria-label="Переместить доску в архив" title="В архив"><Icon name="archive" size={17} /></button><button className="icon-button icon-button--danger" disabled={busy} onClick={() => void deleteBoard(board)} aria-label="Удалить доску" title="Удалить"><Icon name="trash" size={17} /></button></> : canManageBoard && board.status === "archived" ? <><button className="icon-button" disabled={busy} onClick={() => void restoreBoard(board)} aria-label="Вернуть доску из архива" title="Вернуть из архива"><Icon name="undo" size={17} /></button><button className="icon-button icon-button--danger" disabled={busy} onClick={() => void deleteBoard(board)} aria-label="Удалить доску" title="Удалить"><Icon name="trash" size={17} /></button></> : null}</div></div>
        </article>
      );
    })}</div>
  );

  if (coursesQuery.loading || studentsQuery.loading) return <PageLoader />;
  if (coursesQuery.error || studentsQuery.error) return <ErrorState message={coursesQuery.error ?? studentsQuery.error ?? "Ошибка"} />;
  return (
    <div className="page-enter">
      <PageHeader title="Доски" actions={!isStudent && !creating ? <button className="button button--primary" onClick={openCreationForm}>Новая доска</button> : undefined} />
      {!isStudent ? <Card id="filters"><CardBody className="board-filters">
        <CourseSearch courses={coursesQuery.data ?? []} value={courseId} onChange={setCourseId} placeholder="Введите название курса" />
        <StudentSearch students={studentsQuery.data ?? []} value={studentId} onChange={setStudentId} label="Ученик" placeholder="Введите имя" />
        <div className="board-filters__summary"><Icon name="board" /><div><strong>{selectionSummary}</strong><span>{boardsQuery.data?.length ?? 0} сохранённых досок</span></div></div>
        <label className="board-archive-toggle"><input type="checkbox" checked={includeArchived} onChange={(event) => setIncludeArchived(event.target.checked)} /><span>Показывать архив</span></label>
      </CardBody></Card> : <div className="board-tabs-row">
        <nav className="board-tabs" aria-label="Разделы досок">
          <button type="button" className={studentTab === "shared" ? "is-active" : ""} onClick={() => setStudentTab("shared")}>Общие <span>{sharedBoards.length}</span></button>
          <button type="button" className={studentTab === "personal" ? "is-active" : ""} onClick={() => setStudentTab("personal")}>Личные <span>{personalBoards.length}</span></button>
          <button type="button" className={studentTab === "archive" ? "is-active" : ""} onClick={() => setStudentTab("archive")}>Архив <span>{archivedBoards.length}</span></button>
        </nav>
        {studentTab === "personal" && !creating ? <button type="button" className="button button--primary board-create-icon" onClick={openCreationForm} aria-label="Создать новую доску" title="Новая доска"><Icon name="plus" size={18} /></button> : null}
      </div>}

      <Toast notice={toast} onClose={() => setToast(null)} />

      {creating && isStudent ? <form className="board-create-form board-create-form--personal" onSubmit={createBoard}>
        <div className="board-create-form__heading"><div><h2>Новая личная доска</h2><p>Эта доска будет доступна только вам.</p></div></div>
        <label className="field"><span>Название доски</span><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Например, Мои заметки" autoFocus /></label>
        <div className="board-create-form__footer"><div><button type="button" className="button button--ghost" onClick={() => setCreating(false)}>Отмена</button><button className="button button--primary" disabled={busy || !title.trim()}>{busy ? "Создаём…" : "Создать доску"}</button></div></div>
      </form> : creating ? <form className="board-create-form" onSubmit={createBoard}>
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
        {boardsQuery.loading ? <PageLoader /> : boardsQuery.error ? <ErrorState message={boardsQuery.error} onRetry={() => void boardsQuery.refetch()} /> : !isStudent ? (allBoards.length ? renderBoardGrid(allBoards) : <EmptyState title="Досок пока нет" text="Создайте первую доску и выберите, каким ученикам она будет доступна." />) : studentTab === "personal" ? (personalBoards.length ? renderBoardGrid(personalBoards) : <EmptyState title="Личных досок пока нет" text="Создайте доску для собственных заметок и материалов." />) : studentTab === "shared" ? (sharedBoards.length ? <div className="board-course-groups">{groupByCourse(sharedBoards).map(([groupCourseId, boards]) => <section className="board-course-group" key={groupCourseId}><div className="board-course-group__heading"><h2>{boards[0].course_title ?? "Курс"}</h2><span className="counter">{boards.length}</span></div>{renderBoardGrid(boards)}</section>)}</div> : <EmptyState title="Общих досок пока нет" text="Доски курсов появятся здесь после выдачи доступа преподавателем." />) : (archivedBoards.length ? <div className="board-course-groups">{archivedBoards.some((board) => board.scope === "personal") ? <section className="board-course-group"><div className="board-course-group__heading"><h2>Личные доски</h2><span className="counter">{archivedBoards.filter((board) => board.scope === "personal").length}</span></div>{renderBoardGrid(archivedBoards.filter((board) => board.scope === "personal"))}</section> : null}{groupByCourse(archivedBoards.filter((board) => board.scope === "shared")).map(([groupCourseId, boards]) => <section className="board-course-group" key={groupCourseId}><div className="board-course-group__heading"><h2>{boards[0].course_title ?? "Курс"}</h2><span className="counter">{boards.length}</span></div>{renderBoardGrid(boards)}</section>)}</div> : <EmptyState title="Архив пуст" text="Архивированные доски появятся здесь." />)}
      </section>
    </div>
  );
}
