import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import type { BoardDetails } from "../api/types";
import {
  BoardCanvas,
  type BoardConnectionState,
  type BoardHistoryAction,
  type BoardHistoryState,
  type BoardParticipant,
} from "../components/boards/BoardCanvas";
import { ErrorState, PageLoader } from "../components/ui/AsyncState";
import { BackButton } from "../components/routing/BackButton";
import { Badge } from "../components/ui/Badge";
import { Icon } from "../components/ui/Icon";
import { Toast, type ToastNotice } from "../components/ui/Toast";
import { useApiQuery } from "../hooks/useApiQuery";

const connectionLabel: Record<BoardConnectionState, string> = {
  connecting: "Подключаемся…",
  connected: "Синхронизация включена",
  disconnected: "Нет соединения",
};

export function BoardEditorPage() {
  const { boardId = "" } = useParams();
  const boardQuery = useApiQuery(() => apiRequest<BoardDetails>(`/boards/${boardId}`), [boardId]);
  const [sceneState, setSceneState] = useState<Record<string, unknown> | null>(null);
  const [connection, setConnection] = useState<BoardConnectionState>("connecting");
  const [participants, setParticipants] = useState<BoardParticipant[]>([]);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [historyAction, setHistoryAction] = useState<BoardHistoryAction | null>(null);
  const [historyState, setHistoryState] = useState<BoardHistoryState>({ canUndo: false, canRedo: false });
  const workspaceRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!boardQuery.data) return;
    setSceneState(boardQuery.data.state);
  }, [boardQuery.data]);

  useEffect(() => {
    const handleFullscreenChange = () => {
      setIsFullscreen(document.fullscreenElement === workspaceRef.current);
      window.requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
    };
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    return () => document.removeEventListener("fullscreenchange", handleFullscreenChange);
  }, []);

  const handleCommit = useCallback((_version: number, _state: Record<string, unknown>) => {}, []);

  const runHistoryAction = (type: BoardHistoryAction["type"]) => {
    setHistoryAction((current) => ({ type, nonce: (current?.nonce ?? 0) + 1 }));
  };

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement === workspaceRef.current) {
        await document.exitFullscreen();
      } else {
        await workspaceRef.current?.requestFullscreen();
      }
    } catch {
      setToast({ id: Date.now(), tone: "error", message: "Не удалось изменить полноэкранный режим доски" });
    }
  };

  if (boardQuery.loading) return <PageLoader />;
  if (boardQuery.error || !boardQuery.data || !sceneState) {
    return <ErrorState message={boardQuery.error ?? "Доска не найдена"} onRetry={() => void boardQuery.refetch()} />;
  }
  const board = boardQuery.data;
  const isArchived = board.status === "archived";

  return (
    <div className="page-enter board-editor-page">
      <div className="board-editor__header">
        <div>
          <BackButton fallback="/boards" />
          <div className="board-editor__title-row">
            <h1>{board.title}</h1>
            <Badge tone={connection === "connected" ? "success" : connection === "connecting" ? "warning" : "danger"}>{connectionLabel[connection]}</Badge>
          </div>
        </div>
        <div className="board-editor__actions">
          <div className="board-history-actions" aria-label="История действий">
            <button
              type="button"
              className="icon-button"
              disabled={isArchived || !historyState.canUndo}
              aria-label="Отменить последнее действие"
              title="Назад"
              onClick={() => runHistoryAction("undo")}
            >
              <Icon name="undo" size={18} />
            </button>
            <button
              type="button"
              className="icon-button"
              disabled={isArchived || !historyState.canRedo}
              aria-label="Вернуть отменённое действие"
              title="Вперёд"
              onClick={() => runHistoryAction("redo")}
            >
              <Icon name="redo" size={18} />
            </button>
          </div>
          <div className="board-presence" title={participants.map((item) => item.full_name).join(", ")}>
            <span>{participants.length}</span>
            {participants.length === 1 ? "участник" : participants.length < 5 ? "участника" : "участников"}
          </div>
        </div>
      </div>
      {isArchived ? <div className="form-error">Доска находится в архиве и доступна только для просмотра.</div> : null}
      <Toast notice={toast} onClose={() => setToast(null)} />

      <main ref={workspaceRef} id="workspace" className="board-workspace anchored-section">
        {isFullscreen ? (
          <div className="board-fullscreen-history-actions" aria-label="История действий">
            <button
              type="button"
              className="icon-button"
              disabled={isArchived || !historyState.canUndo}
              aria-label="Отменить последнее действие"
              title="Назад"
              onClick={() => runHistoryAction("undo")}
            >
              <Icon name="undo" size={18} />
            </button>
            <button
              type="button"
              className="icon-button"
              disabled={isArchived || !historyState.canRedo}
              aria-label="Вернуть отменённое действие"
              title="Вперёд"
              onClick={() => runHistoryAction("redo")}
            >
              <Icon name="redo" size={18} />
            </button>
          </div>
        ) : null}
        <button
          type="button"
          className="icon-button board-fullscreen-toggle"
          aria-label={isFullscreen ? "Выйти из полноэкранного режима" : "Развернуть доску на весь экран"}
          title={isFullscreen ? "Выйти из полноэкранного режима (Esc)" : "Развернуть доску на весь экран"}
          onClick={() => void toggleFullscreen()}
        >
          <Icon name={isFullscreen ? "fullscreenExit" : "fullscreen"} size={19} />
        </button>
        <BoardCanvas
          boardId={boardId}
          state={sceneState}
          readOnly={isArchived}
          onConnectionChange={setConnection}
          onParticipantsChange={setParticipants}
          onCommit={handleCommit}
          onError={(message) => setToast({ id: Date.now(), tone: "error", message })}
          historyAction={historyAction}
          onHistoryStateChange={setHistoryState}
        />
      </main>
    </div>
  );
}
