import {
  Excalidraw,
  convertToExcalidrawElements,
} from "@excalidraw/excalidraw";
import "@excalidraw/excalidraw/index.css";
import type {
  AppState,
  BinaryFiles,
  ExcalidrawImperativeAPI,
  ExcalidrawInitialDataState,
} from "@excalidraw/excalidraw/types";
import { useCallback, useEffect, useMemo, useRef } from "react";

import { apiWebSocketUrl } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

export type BoardConnectionState = "connecting" | "connected" | "disconnected";

export interface BoardParticipant {
  connection_id: string;
  user_id: string;
  full_name: string;
  role: string;
}

export interface BoardHistoryAction {
  type: "undo" | "redo";
  nonce: number;
}

export interface BoardHistoryState {
  canUndo: boolean;
  canRedo: boolean;
}

interface RealtimeMessage {
  type: string;
  connection_id?: string;
  state_version?: number;
  state?: Record<string, unknown>;
  board?: {
    state: Record<string, unknown>;
    state_version: number;
  };
  participants?: BoardParticipant[];
  message?: string;
}

function legacyElements(state: Record<string, unknown>) {
  if (!Array.isArray(state.elements)) return [];
  const skeletons = state.elements.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const element = item as Record<string, unknown>;
    if (typeof element.text !== "string") return [];
    return [{
      type: "text" as const,
      x: typeof element.x === "number" ? element.x : 80,
      y: typeof element.y === "number" ? element.y : 80,
      text: element.text,
      strokeColor: typeof element.color === "string" ? element.color : "#1c2940",
      fontSize: typeof element.fontSize === "number" ? element.fontSize : 24,
    }];
  });
  return convertToExcalidrawElements(skeletons);
}

function validExcalidrawElements(
  state: Record<string, unknown>,
): NonNullable<ExcalidrawInitialDataState["elements"]> {
  if (!Array.isArray(state.elements)) return [];
  return state.elements.filter((item) => {
    if (!item || typeof item !== "object") return false;
    const element = item as Record<string, unknown>;
    return typeof element.id === "string" && Number.isInteger(element.version);
  }) as NonNullable<ExcalidrawInitialDataState["elements"]>;
}

function elementSignature(elements: readonly unknown[]) {
  return JSON.stringify(elements.map((item) => {
    if (!item || typeof item !== "object") return null;
    const element = item as Record<string, unknown>;
    return [element.id, element.version, element.versionNonce, element.isDeleted];
  }));
}

function sceneData(state: Record<string, unknown>): ExcalidrawInitialDataState {
  const isExcalidraw = state.type === "excalidraw";
  const validElements = isExcalidraw ? validExcalidrawElements(state) : [];
  return {
    elements: isExcalidraw && validElements.length
      ? validElements
      : legacyElements(state),
    appState: isExcalidraw && state.appState && typeof state.appState === "object"
      ? state.appState as ExcalidrawInitialDataState["appState"]
      : { viewBackgroundColor: "#fbfcfe" },
    files: isExcalidraw && state.files && typeof state.files === "object"
      ? state.files as ExcalidrawInitialDataState["files"]
      : {},
  };
}

function persistentAppState(appState: AppState): Record<string, unknown> {
  return {
    viewBackgroundColor: appState.viewBackgroundColor,
    theme: appState.theme,
    gridSize: appState.gridSize,
    gridStep: appState.gridStep,
    gridModeEnabled: appState.gridModeEnabled,
    name: appState.name,
  };
}

export function BoardCanvas({
  boardId,
  state,
  readOnly = false,
  onConnectionChange,
  onParticipantsChange,
  onCommit,
  onError,
  historyAction,
  onHistoryStateChange,
}: {
  boardId: string;
  state: Record<string, unknown>;
  readOnly?: boolean;
  onConnectionChange: (status: BoardConnectionState) => void;
  onParticipantsChange: (participants: BoardParticipant[]) => void;
  onCommit: (version: number, state: Record<string, unknown>) => void;
  onError: (message: string) => void;
  historyAction?: BoardHistoryAction | null;
  onHistoryStateChange?: (state: BoardHistoryState) => void;
}) {
  const { user } = useAuth();
  const clientId = useRef(crypto.randomUUID());
  const socket = useRef<WebSocket | null>(null);
  const excalidrawApi = useRef<ExcalidrawImperativeAPI | null>(null);
  const reconnectTimer = useRef<number | null>(null);
  const heartbeatTimer = useRef<number | null>(null);
  const sendTimer = useRef<number | null>(null);
  const latestState = useRef<Record<string, unknown>>(state);
  const applyingRemote = useRef(false);
  const currentElementSignature = useRef("");
  const filesSignature = useRef("");
  const appStateSignature = useRef("");
  const mounted = useRef(true);
  const root = useRef<HTMLDivElement | null>(null);
  const handledHistoryAction = useRef<number | null>(null);
  const initialData = useMemo(() => sceneData(state), [boardId]);
  const realtimeCallbacks = useRef({
    onConnectionChange,
    onParticipantsChange,
    onCommit,
    onError,
  });
  realtimeCallbacks.current = {
    onConnectionChange,
    onParticipantsChange,
    onCommit,
    onError,
  };

  const syncHistoryState = useCallback(() => {
    const undo = root.current?.querySelector<HTMLButtonElement>('[data-testid="button-undo"]');
    const redo = root.current?.querySelector<HTMLButtonElement>('[data-testid="button-redo"]');
    onHistoryStateChange?.({
      canUndo: Boolean(undo && !undo.disabled),
      canRedo: Boolean(redo && !redo.disabled),
    });
  }, [onHistoryStateChange]);

  useEffect(() => {
    const node = root.current;
    if (!node) return;
    const observer = new MutationObserver(syncHistoryState);
    observer.observe(node, { subtree: true, childList: true, attributes: true, attributeFilter: ["disabled"] });
    syncHistoryState();
    return () => observer.disconnect();
  }, [syncHistoryState]);

  useEffect(() => {
    if (!historyAction || handledHistoryAction.current === historyAction.nonce) return;
    handledHistoryAction.current = historyAction.nonce;
    const button = root.current?.querySelector<HTMLButtonElement>(
      `[data-testid="button-${historyAction.type}"]`,
    );
    if (!button || button.disabled) return;
    button.click();
    window.requestAnimationFrame(syncHistoryState);
  }, [historyAction, syncHistoryState]);

  const applyRemoteState = useCallback((nextState: Record<string, unknown>) => {
    latestState.current = nextState;
    const api = excalidrawApi.current;
    if (!api) return;
    const data = sceneData(nextState);
    const nextElementSignature = elementSignature(data.elements ?? []);
    const nextFilesSignature = Object.keys(data.files ?? {}).sort().join(":");
    const nextAppStateSignature = JSON.stringify(data.appState ?? {});
    if (
      nextElementSignature === currentElementSignature.current
      && nextFilesSignature === filesSignature.current
      && nextAppStateSignature === appStateSignature.current
    ) return;
    applyingRemote.current = true;
    currentElementSignature.current = nextElementSignature;
    filesSignature.current = nextFilesSignature;
    appStateSignature.current = nextAppStateSignature;
    api.updateScene({ elements: data.elements, appState: data.appState as AppState });
    if (data.files) api.addFiles(Object.values(data.files));
    window.setTimeout(() => { applyingRemote.current = false; }, 0);
  }, []);

  useEffect(() => {
    applyRemoteState(state);
  }, [applyRemoteState, state]);

  useEffect(() => {
    mounted.current = true;
    let intentionallyClosed = false;

    const connect = () => {
      if (intentionallyClosed || !mounted.current) return;
      realtimeCallbacks.current.onConnectionChange("connecting");
      const ws = new WebSocket(
        `${apiWebSocketUrl(`/boards/${boardId}/live`)}?client_id=${encodeURIComponent(clientId.current)}`,
      );
      socket.current = ws;
      ws.onopen = () => {
        realtimeCallbacks.current.onConnectionChange("connected");
        heartbeatTimer.current = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping" }));
          }
        }, 10_000);
      };
      ws.onmessage = (event) => {
        let message: RealtimeMessage;
        try {
          message = JSON.parse(event.data) as RealtimeMessage;
        } catch {
          realtimeCallbacks.current.onError("Сервер доски прислал некорректное сообщение");
          return;
        }
        if (message.type === "presence") {
          realtimeCallbacks.current.onParticipantsChange(message.participants ?? []);
          return;
        }
        if (message.type === "ready" && message.board) {
          realtimeCallbacks.current.onParticipantsChange(message.participants ?? []);
          applyRemoteState(message.board.state);
          realtimeCallbacks.current.onCommit(message.board.state_version, message.board.state);
          return;
        }
        if (message.type === "scene_committed" && message.state && message.state_version) {
          if (message.connection_id !== clientId.current) applyRemoteState(message.state);
          latestState.current = message.state;
          realtimeCallbacks.current.onCommit(message.state_version, message.state);
          return;
        }
        if (message.type === "error") {
          realtimeCallbacks.current.onError(message.message ?? "Не удалось синхронизировать доску");
        }
      };
      ws.onclose = (event) => {
        if (socket.current !== ws) return;
        socket.current = null;
        if (heartbeatTimer.current !== null) {
          window.clearInterval(heartbeatTimer.current);
          heartbeatTimer.current = null;
        }
        realtimeCallbacks.current.onConnectionChange("disconnected");
        if (event.code === 4401 || event.code === 4403 || event.code === 4404) {
          realtimeCallbacks.current.onError(event.code === 4401 ? "Сессия истекла. Войдите снова." : "Нет доступа к этой доске.");
          return;
        }
        if (!intentionallyClosed && mounted.current) {
          reconnectTimer.current = window.setTimeout(connect, 1500);
        }
      };
      ws.onerror = () => ws.close();
    };

    connect();
    return () => {
      intentionallyClosed = true;
      mounted.current = false;
      if (reconnectTimer.current !== null) window.clearTimeout(reconnectTimer.current);
      if (heartbeatTimer.current !== null) window.clearInterval(heartbeatTimer.current);
      if (sendTimer.current !== null) window.clearTimeout(sendTimer.current);
      socket.current?.close(1000, "Board closed");
      socket.current = null;
    };
  }, [applyRemoteState, boardId]);

  const handleChange = useCallback((
    elements: readonly unknown[],
    appState: AppState,
    files: BinaryFiles,
  ) => {
    if (readOnly || applyingRemote.current) return;
    const nextElementSignature = elementSignature(elements);
    const nextFilesSignature = Object.keys(files).sort().join(":");
    const nextAppState = persistentAppState(appState);
    const nextAppStateSignature = JSON.stringify(nextAppState);
    if (
      nextElementSignature === currentElementSignature.current
      && nextFilesSignature === filesSignature.current
      && nextAppStateSignature === appStateSignature.current
    ) return;
    currentElementSignature.current = nextElementSignature;
    filesSignature.current = nextFilesSignature;
    appStateSignature.current = nextAppStateSignature;
    const nextState: Record<string, unknown> = {
      type: "excalidraw",
      version: 2,
      source: "edulens-realtime",
      elements,
      appState: nextAppState,
      files,
    };
    latestState.current = nextState;
    window.requestAnimationFrame(syncHistoryState);
    if (sendTimer.current !== null) window.clearTimeout(sendTimer.current);
    sendTimer.current = window.setTimeout(() => {
      if (socket.current?.readyState !== WebSocket.OPEN) return;
      socket.current.send(JSON.stringify({ type: "scene_update", state: latestState.current }));
    }, 350);
  }, [readOnly, syncHistoryState]);

  return (
    <div ref={root} className="board-excalidraw">
      <Excalidraw
        initialData={initialData}
        excalidrawAPI={(api) => {
          excalidrawApi.current = api;
          window.requestAnimationFrame(syncHistoryState);
        }}
        onChange={handleChange}
        isCollaborating
        viewModeEnabled={readOnly}
        langCode="ru-RU"
        name={user?.full_name ?? "Edulens"}
        UIOptions={{
          canvasActions: {
            loadScene: false,
            saveToActiveFile: false,
          },
        }}
      />
    </div>
  );
}
