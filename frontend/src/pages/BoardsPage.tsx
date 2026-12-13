import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { Board, Course, User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CourseSearch } from "../components/courses/CourseSearch";
import { StudentSearch } from "../components/students/StudentSearch";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

export function BoardsPage() {
  const { user } = useAuth();
  const coursesQuery = useApiQuery(() => apiRequest<Course[]>("/courses"), []);
  const studentsQuery = useApiQuery(
    () => user?.role === "teacher" ? apiRequest<User[]>("/teachers/me/students") : Promise.resolve(user ? [user] : []),
    [user?.id, user?.role],
  );
  const [courseId, setCourseId] = useState("");
  const [studentId, setStudentId] = useState("");
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [editingBoardId, setEditingBoardId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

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

  const createBoard = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    await apiRequest(`/courses/${courseId}/students/${studentId}/boards`, {
      method: "POST",
      body: JSON.stringify({ title: title.trim(), initial_state: { type: "excalidraw", version: 2, elements: [], appState: {} } }),
    });
    setTitle("");
    setCreating(false);
    await boardsQuery.refetch();
  };

  const renameBoard = async (board: Board) => {
    if (!editingTitle.trim() || editingTitle.trim() === board.title) {
      setEditingBoardId(null);
      return;
    }
    setBusy(true);
    setActionError(null);
    try {
      await apiRequest(`/boards/${board.id}`, { method: "PATCH", body: JSON.stringify({ title: editingTitle.trim() }) });
      setEditingBoardId(null);
      setMessage("Название доски сохранено");
      await boardsQuery.refetch();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : "Не удалось переименовать доску");
    } finally {
      setBusy(false);
    }
  };

  const archiveBoard = async (board: Board) => {
    if (!window.confirm(`Переместить доску «${board.title}» в архив? Редактирование станет недоступно.`)) return;
    setBusy(true);
    setActionError(null);
    try {
      await apiRequest(`/boards/${board.id}`, { method: "DELETE" });
      setMessage("Доска перемещена в архив");
      await boardsQuery.refetch();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : "Не удалось архивировать доску");
    } finally {
      setBusy(false);
    }
  };

  if (coursesQuery.loading || studentsQuery.loading) return <PageLoader />;
  if (coursesQuery.error || studentsQuery.error) return <ErrorState message={coursesQuery.error ?? studentsQuery.error ?? "Ошибка"} />;
  return (
    <div className="page-enter">
      <PageHeader title="Доски" actions={<button className="button button--primary" disabled={!courseId || !studentId} onClick={() => setCreating((value) => !value)}>Новая доска</button>} />
      <Card id="filters"><CardBody className="board-filters">
        <CourseSearch courses={coursesQuery.data ?? []} value={courseId} onChange={setCourseId} placeholder="Введите название курса" />
        {user?.role === "teacher" ? <StudentSearch students={studentsQuery.data ?? []} value={studentId} onChange={setStudentId} label="Ученик" placeholder="Введите имя" /> : null}
        <div className="board-filters__summary"><Icon name="board" /><div><strong>{selectionSummary}</strong><span>{boardsQuery.data?.length ?? 0} сохранённых досок</span></div></div>
        <label className="board-archive-toggle"><input type="checkbox" checked={includeArchived} onChange={(event) => setIncludeArchived(event.target.checked)} /><span>Показывать архив</span></label>
      </CardBody></Card>

      {message ? <div className="form-success"><Icon name="check" />{message}</div> : null}
      {actionError ? <div className="form-error"><Icon name="alert" />{actionError}</div> : null}

      {creating ? <form className="inline-form" onSubmit={createBoard}><label><span>Название доски</span><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Например, Формулы и примеры" autoFocus /></label><button className="button button--primary">Создать</button><button type="button" className="button button--ghost" onClick={() => setCreating(false)}>Отмена</button></form> : null}

      <section id="boards-list" className="section-block">
        {boardsQuery.loading ? <PageLoader /> : boardsQuery.error ? <ErrorState message={boardsQuery.error} onRetry={() => void boardsQuery.refetch()} /> : boardsQuery.data?.length ? (
          <div className="board-grid">{boardsQuery.data.map((board) => (
            <article className="board-card" key={board.id}>
              <div className="board-card__preview"><span>D = b² − 4ac</span><i /><i /></div>
              <div className="board-card__content"><div><div className="board-card__badges"><Badge tone={board.status === "archived" ? "neutral" : "success"}>{board.status === "archived" ? "В архиве" : `Версия ${board.state_version}`}</Badge></div>{editingBoardId === board.id ? <form className="board-rename-form" onSubmit={(event) => { event.preventDefault(); void renameBoard(board); }}><input value={editingTitle} onChange={(event) => setEditingTitle(event.target.value)} autoFocus /><button className="button button--secondary" disabled={busy}>Сохранить</button><button type="button" className="button button--ghost" onClick={() => setEditingBoardId(null)}>Отмена</button></form> : <><h3>{board.title}</h3><p>{coursesQuery.data?.find((course) => course.id === board.course_id)?.title} · {studentsQuery.data?.find((student) => student.id === board.student_id)?.full_name}</p><p>Обновлено {formatDateTime(board.updated_at)}</p></>}</div><div className="board-card__actions">{board.status === "active" && editingBoardId !== board.id ? <><button className="icon-button" disabled={busy} onClick={() => { setEditingBoardId(board.id); setEditingTitle(board.title); }} aria-label="Переименовать доску"><Icon name="save" size={17} /></button><button className="icon-button icon-button--danger" disabled={busy} onClick={() => void archiveBoard(board)} aria-label="Архивировать доску"><Icon name="trash" size={17} /></button></> : null}<Link className="icon-button" to={`/boards/${board.id}`} aria-label="Открыть доску"><Icon name="chevron" /></Link></div></div>
            </article>
          ))}</div>
        ) : <EmptyState title="Досок пока нет" text="Создайте первую доску — она сохранится в выбранном курсе ученика." />}
      </section>
    </div>
  );
}
