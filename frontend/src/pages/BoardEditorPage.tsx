import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { BoardDetails, BoardRevision } from "../api/types";
import { BoardCanvas, type BoardElement, type BoardElementKind } from "../components/boards/BoardCanvas";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../components/ui/Card";
import { Icon } from "../components/ui/Icon";
import { useApiQuery } from "../hooks/useApiQuery";
import { formatDateTime } from "../lib/format";

const colors = ["#fff1a8", "#cceee4", "#dfe3ff", "#f6d5e5", "#1c2940"];

function normalizeElements(state: Record<string, unknown>): BoardElement[] {
  if (!Array.isArray(state.elements)) return [];
  return state.elements.flatMap((item, index) => {
    if (!item || typeof item !== "object") return [];
    const value = item as Record<string, unknown>;
    const type: BoardElementKind = value.type === "sticky" ? "sticky" : "text";
    return [{
      id: typeof value.id === "string" ? value.id : `legacy-${index}`,
      type,
      x: typeof value.x === "number" ? value.x : 80 + index * 24,
      y: typeof value.y === "number" ? value.y : 80 + index * 24,
      width: typeof value.width === "number" ? value.width : type === "sticky" ? 210 : 260,
      height: typeof value.height === "number" ? value.height : type === "sticky" ? 150 : 56,
      text: typeof value.text === "string" ? value.text : "",
      color: typeof value.color === "string" ? value.color : type === "sticky" ? colors[index % 4] : colors[4],
      fontSize: typeof value.fontSize === "number" ? value.fontSize : type === "sticky" ? 18 : 24,
    }];
  });
}

export function BoardEditorPage() {
  const { boardId = "" } = useParams();
  const boardQuery = useApiQuery(() => apiRequest<BoardDetails>(`/boards/${boardId}`), [boardId]);
  const revisionsQuery = useApiQuery(() => apiRequest<BoardRevision[]>(`/boards/${boardId}/revisions`), [boardId]);
  const [elements, setElements] = useState<BoardElement[]>([]);
  const [baseState, setBaseState] = useState<Record<string, unknown>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!boardQuery.data) return;
    setBaseState(boardQuery.data.state);
    setElements(normalizeElements(boardQuery.data.state));
    setDirty(false);
  }, [boardQuery.data]);

  const selected = useMemo(() => elements.find((element) => element.id === selectedId) ?? null, [elements, selectedId]);
  const changeElements = (next: BoardElement[]) => {
    setElements(next);
    setDirty(true);
    setMessage(null);
  };
  const updateSelected = (changes: Partial<BoardElement>) => {
    if (!selectedId) return;
    changeElements(elements.map((element) => element.id === selectedId ? { ...element, ...changes } : element));
  };
  const addElement = (type: BoardElementKind) => {
    const id = crypto.randomUUID();
    const offset = (elements.length % 6) * 28;
    const element: BoardElement = {
      id,
      type,
      x: 70 + offset,
      y: 70 + offset,
      width: type === "sticky" ? 210 : 280,
      height: type === "sticky" ? 150 : 60,
      text: type === "sticky" ? "Новая заметка" : "Новый текст",
      color: type === "sticky" ? colors[elements.length % 4] : colors[4],
      fontSize: type === "sticky" ? 18 : 26,
    };
    changeElements([...elements, element]);
    setSelectedId(id);
  };

  const save = async () => {
    if (!boardQuery.data) return;
    setSaving(true);
    setMessage(null);
    try {
      const updated = await apiRequest<BoardDetails>(`/boards/${boardId}/state`, {
        method: "PUT",
        body: JSON.stringify({
          expected_version: boardQuery.data.state_version,
          state: { ...baseState, type: "edulens-board", version: 2, elements },
        }),
      });
      setBaseState(updated.state);
      setElements(normalizeElements(updated.state));
      setDirty(false);
      setMessage(`Сохранено как версия ${updated.state_version}`);
      await Promise.all([boardQuery.refetch(), revisionsQuery.refetch()]);
    } catch (reason) {
      setMessage(reason instanceof ApiError && reason.status === 409
        ? "Доска была изменена в другом окне. Обновите страницу и повторите правки."
        : reason instanceof Error ? reason.message : "Не удалось сохранить доску");
    } finally {
      setSaving(false);
    }
  };

  const restore = async (revision: BoardRevision) => {
    if (!boardQuery.data || !window.confirm(`Восстановить версию ${revision.version}? Текущее состояние сохранится в истории.`)) return;
    const updated = await apiRequest<BoardDetails>(`/boards/${boardId}/revisions/${revision.id}/restore`, {
      method: "POST",
      body: JSON.stringify({ expected_version: boardQuery.data.state_version }),
    });
    setBaseState(updated.state);
    setElements(normalizeElements(updated.state));
    setSelectedId(null);
    setDirty(false);
    setMessage(`Версия ${revision.version} восстановлена`);
    await Promise.all([boardQuery.refetch(), revisionsQuery.refetch()]);
  };

  if (boardQuery.loading) return <PageLoader />;
  if (boardQuery.error || !boardQuery.data) return <ErrorState message={boardQuery.error ?? "Доска не найдена"} onRetry={() => void boardQuery.refetch()} />;
  const board = boardQuery.data;
  const isArchived = board.status === "archived";

  return (
    <div className="page-enter board-editor-page">
      <div className="board-editor__header">
        <div><Link className="back-link" to="/boards">← Все доски</Link><div><h1>{board.title}</h1><Badge tone={dirty ? "warning" : "success"}>{dirty ? "Есть несохранённые изменения" : `Версия ${board.state_version}`}</Badge></div></div>
        <button className="button button--primary" disabled={isArchived || !dirty || saving} onClick={() => void save()}><Icon name="save" size={18} />{saving ? "Сохраняем…" : "Сохранить"}</button>
      </div>
      {isArchived ? <div className="form-error"><Icon name="alert" />Доска находится в архиве и доступна только для просмотра.</div> : null}
      {message ? <div className="board-editor__message">{message}</div> : null}

      <div className="board-editor-layout">
        <main id="workspace" className="board-workspace anchored-section">
          <div className="board-toolbar">
            <button type="button" disabled={isArchived} onClick={() => addElement("sticky")}><span className="toolbar-swatch" />Заметка</button>
            <button type="button" disabled={isArchived} onClick={() => addElement("text")}><strong>T</strong>Текст</button>
            <span />
            <button type="button" disabled={isArchived || !selected} onClick={() => { changeElements(elements.filter((element) => element.id !== selectedId)); setSelectedId(null); }}><Icon name="trash" size={17} />Удалить</button>
          </div>
          <div className="board-scroll"><BoardCanvas elements={elements} selectedId={selectedId} onSelect={setSelectedId} onElementsChange={changeElements} readOnly={isArchived} /></div>
        </main>

        <aside className="board-inspector">
          <Card id="properties" className="anchored-section">
            <CardHeader title="Свойства" subtitle={selected ? "Выбранный объект" : "Ничего не выбрано"} />
            <CardBody>
              {selected ? <div className="property-form">
                <label><span>Текст</span><textarea rows={5} value={selected.text} disabled={isArchived} onChange={(event) => updateSelected({ text: event.target.value })} /></label>
                <label><span>Размер текста</span><input type="range" min="14" max="48" value={selected.fontSize} disabled={isArchived} onChange={(event) => updateSelected({ fontSize: Number(event.target.value) })} /><small>{selected.fontSize} px</small></label>
                <div><span>Цвет</span><div className="color-picker">{colors.map((color) => <button key={color} type="button" disabled={isArchived} style={{ background: color }} className={selected.color === color ? "is-active" : ""} onClick={() => updateSelected({ color })} aria-label={`Цвет ${color}`} />)}</div></div>
              </div> : <p className="inspector-hint">Выберите объект на доске, чтобы изменить текст, размер или цвет.</p>}
            </CardBody>
          </Card>

          <Card id="history" className="anchored-section">
            <CardHeader title="История версий" subtitle="Последние сохранения" />
            <CardBody>
              {revisionsQuery.loading ? <PageLoader /> : revisionsQuery.error ? <ErrorState message={revisionsQuery.error} onRetry={() => void revisionsQuery.refetch()} /> : revisionsQuery.data?.length ? <div className="revision-list">{revisionsQuery.data.map((revision) => (
                <div key={revision.id}><div><strong>Версия {revision.version}</strong><span>{formatDateTime(revision.created_at)}</span></div><button className="button button--ghost" disabled={isArchived} onClick={() => void restore(revision)}>Вернуть</button></div>
              ))}</div> : <EmptyState title="История пуста" text="Первая версия появится после сохранения." />}
            </CardBody>
          </Card>
        </aside>
      </div>
    </div>
  );
}
