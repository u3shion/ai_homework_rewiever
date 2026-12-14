import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Participant,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";

import { apiRequest } from "../../api/client";
import type { Board, BoardDetails, LessonDetails, LessonVideoCall, LessonVideoCallToken } from "../../api/types";
import {
  BoardCanvas,
  type BoardConnectionState,
  type BoardHistoryAction,
  type BoardHistoryState,
  type BoardParticipant,
} from "../boards/BoardCanvas";
import { Avatar } from "../ui/Avatar";
import { Badge } from "../ui/Badge";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

interface ParticipantMediaProps {
  participant: Participant;
  displayName: string;
  roleLabel: string;
  local: boolean;
  collapsed?: boolean;
  onToggleCollapsed?: () => void;
}

function ParticipantMedia({
  participant,
  displayName,
  roleLabel,
  local,
  collapsed = false,
  onToggleCollapsed,
}: ParticipantMediaProps) {
  const videoRef = useRef<HTMLDivElement>(null);
  const audioRef = useRef<HTMLDivElement>(null);
  const cameraPublication = participant.getTrackPublication(Track.Source.Camera);
  const cameraTrack = cameraPublication?.track;
  const microphoneTrack = participant.getTrackPublication(Track.Source.Microphone)?.track;

  useEffect(() => {
    const attachedElements: Array<{ track: Track; element: HTMLMediaElement }> = [];
    if (cameraTrack && videoRef.current) {
      const element = cameraTrack.attach();
      videoRef.current.replaceChildren(element);
      attachedElements.push({ track: cameraTrack, element });
    } else {
      videoRef.current?.replaceChildren();
    }

    if (!local) {
      if (microphoneTrack && audioRef.current) {
        const element = microphoneTrack.attach();
        audioRef.current.replaceChildren(element);
        attachedElements.push({ track: microphoneTrack, element });
      } else {
        audioRef.current?.replaceChildren();
      }
    }

    return () => {
      attachedElements.forEach(({ track, element }) => track.detach(element));
      videoRef.current?.replaceChildren();
      audioRef.current?.replaceChildren();
    };
  }, [cameraTrack, local, microphoneTrack]);

  const hasCamera = Boolean(cameraTrack) && !cameraPublication?.isMuted;

  return (
    <article className={`participant-tile participant-tile--live${collapsed ? " is-collapsed" : ""}`}>
      <div className="participant-tile__video" ref={videoRef} />
      {!hasCamera ? <Avatar name={displayName} size="large" tone={local ? "green" : "violet"} /> : null}
      <div className="participant-tile__caption">
        <strong>{displayName}{local ? " · вы" : ""}</strong>
        {!collapsed ? <span>{roleLabel}</span> : null}
        {onToggleCollapsed ? <button type="button" className="participant-tile__collapse" onPointerDown={(event) => event.stopPropagation()} onClick={(event) => { event.stopPropagation(); onToggleCollapsed(); }} aria-label={collapsed ? `Развернуть видео: ${displayName}` : `Свернуть видео: ${displayName}`} title={collapsed ? "Развернуть видео" : "Свернуть видео"}><Icon name="chevron" size={14} /></button> : null}
      </div>
      <div ref={audioRef} />
    </article>
  );
}

interface LessonVideoRoomProps {
  lesson: LessonDetails;
  isTeacher: boolean;
  onLessonChanged: () => Promise<unknown>;
}

type CallView = "video" | "board";
type OverlayCorner = "top-left" | "top-right" | "bottom-left" | "bottom-right";

interface OverlayDragState {
  pointerId: number;
  offsetX: number;
  offsetY: number;
}

export function LessonVideoRoom({ lesson, isTeacher, onLessonChanged }: LessonVideoRoomProps) {
  const [room, setRoom] = useState<Room | null>(null);
  const [revision, setRevision] = useState(0);
  const [activeSpeakerIds, setActiveSpeakerIds] = useState<string[]>([]);
  const [connecting, setConnecting] = useState(false);
  const [microphoneOn, setMicrophoneOn] = useState(true);
  const [cameraOn, setCameraOn] = useState(true);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [view, setView] = useState<CallView>("video");
  const [board, setBoard] = useState<BoardDetails | null>(null);
  const [boardState, setBoardState] = useState<Record<string, unknown> | null>(null);
  const [boardLoading, setBoardLoading] = useState(false);
  const [boardConnection, setBoardConnection] = useState<BoardConnectionState>("connecting");
  const [, setBoardParticipants] = useState<BoardParticipant[]>([]);
  const [boardHistoryAction, setBoardHistoryAction] = useState<BoardHistoryAction | null>(null);
  const [boardHistoryState, setBoardHistoryState] = useState<BoardHistoryState>({ canUndo: false, canRedo: false });
  const [collapsedOverlayVideos, setCollapsedOverlayVideos] = useState<Set<string>>(() => new Set());
  const [overlayCorner, setOverlayCorner] = useState<OverlayCorner>("top-right");
  const [overlayPosition, setOverlayPosition] = useState<{ x: number; y: number } | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const boardWorkspaceRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const overlayDrag = useRef<OverlayDragState | null>(null);

  useEffect(() => () => {
    if (room) void room.disconnect();
  }, [room]);

  useEffect(() => {
    const handleFullscreenChange = () => {
      const active = document.fullscreenElement === stageRef.current;
      setIsFullscreen(active);
      if (!active) {
        setView("video");
        setOverlayPosition(null);
      }
    };
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    return () => document.removeEventListener("fullscreenchange", handleFullscreenChange);
  }, []);

  const participants = useMemo(
    () => room ? [room.localParticipant, ...room.remoteParticipants.values()] : [],
    [room, revision],
  );

  const participantDetails = useMemo(
    () => new Map(lesson.participants.map((item) => [item.user.id, item])),
    [lesson.participants],
  );
  const teacherParticipant = useMemo<Participant | undefined>(
    () => participants.find((participant) => participantDetails.get(participant.identity)?.role === "teacher"),
    [participantDetails, participants],
  );
  const activeStudentParticipant = useMemo<Participant | undefined>(() => {
    const speakingStudentId = activeSpeakerIds.find(
      (participantId) => participantDetails.get(participantId)?.role === "student",
    );
    const speakingStudent = participants.find((participant) => participant.identity === speakingStudentId);
    return speakingStudent ?? participants.find(
      (participant) => participantDetails.get(participant.identity)?.role === "student",
    );
  }, [activeSpeakerIds, participantDetails, participants]);
  const overlayParticipants = useMemo(
    () => [teacherParticipant, activeStudentParticipant].filter(
      (participant, index, list): participant is Participant => {
        if (!participant) return false;
        return list.findIndex((item) => item?.identity === participant.identity) === index;
      },
    ),
    [activeStudentParticipant, teacherParticipant],
  );
  const canJoin = isTeacher || lesson.status === "in_progress";

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement === stageRef.current) await document.exitFullscreen();
      else await stageRef.current?.requestFullscreen();
    } catch {
      setToast({ id: Date.now(), tone: "error", message: "Не удалось изменить полноэкранный режим звонка" });
    }
  };

  const join = async () => {
    setConnecting(true);
    setToast(null);
    try {
      let videoCall: LessonVideoCall | null = lesson.video_call;
      if (!videoCall && isTeacher) {
        videoCall = await apiRequest<LessonVideoCall>(`/lessons/${lesson.id}/video-call`, {
          method: "POST",
        });
        await onLessonChanged();
      }
      if (!videoCall) {
        throw new Error("Преподаватель ещё не открыл комнату занятия");
      }

      const credentials = await apiRequest<LessonVideoCallToken>(
        `/lessons/${lesson.id}/video-call/token`,
        { method: "POST" },
      );
      const nextRoom = new Room({ adaptiveStream: true, dynacast: true });
      const refresh = () => setRevision((value) => value + 1);
      const updateActiveSpeakers = (speakers: Participant[]) => {
        const nextIds = speakers.map((participant) => participant.identity);
        setActiveSpeakerIds((current) => current.length === nextIds.length && current.every((id, index) => id === nextIds[index]) ? current : nextIds);
      };
      nextRoom
        .on(RoomEvent.ParticipantConnected, refresh)
        .on(RoomEvent.ParticipantDisconnected, refresh)
        .on(RoomEvent.TrackSubscribed, refresh)
        .on(RoomEvent.TrackUnsubscribed, refresh)
        .on(RoomEvent.LocalTrackPublished, refresh)
        .on(RoomEvent.LocalTrackUnpublished, refresh)
        .on(RoomEvent.TrackMuted, refresh)
        .on(RoomEvent.TrackUnmuted, refresh)
        .on(RoomEvent.ActiveSpeakersChanged, updateActiveSpeakers)
        .on(RoomEvent.Disconnected, () => {
          setActiveSpeakerIds([]);
          setRoom(null);
        });

      await nextRoom.connect(credentials.server_url, credentials.token);
      setRoom(nextRoom);
      await nextRoom.localParticipant.setMicrophoneEnabled(true);
      await nextRoom.localParticipant.setCameraEnabled(true);
      setMicrophoneOn(true);
      setCameraOn(true);
      refresh();
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось подключиться к звонку" });
    } finally {
      setConnecting(false);
    }
  };

  const leave = async () => {
    if (!room) return;
    await room.disconnect();
    setActiveSpeakerIds([]);
    setRoom(null);
  };

  const toggleMicrophone = async () => {
    if (!room) return;
    const enabled = !microphoneOn;
    await room.localParticipant.setMicrophoneEnabled(enabled);
    setMicrophoneOn(enabled);
  };

  const toggleCamera = async () => {
    if (!room) return;
    const enabled = !cameraOn;
    await room.localParticipant.setCameraEnabled(enabled);
    setCameraOn(enabled);
  };

  const openBoard = async () => {
    if (!room) return;
    setBoardLoading(true);
    setToast(null);
    try {
      if (document.fullscreenElement !== stageRef.current) await stageRef.current?.requestFullscreen();
      const studentId = activeStudentParticipant?.identity
        ?? lesson.participants.find((participant) => participant.role === "student")?.user.id;
      if (!studentId) throw new Error("В занятии нет ученика, для которого можно открыть доску");
      const search = new URLSearchParams({ course_id: lesson.course_id, student_id: studentId });
      const boards = await apiRequest<Board[]>(`/boards?${search.toString()}`);
      const selectedBoard = boards.find((item) => item.status === "active");
      if (!selectedBoard) throw new Error("Для этого ученика ещё не создана активная доска");
      const details = await apiRequest<BoardDetails>(`/boards/${selectedBoard.id}`);
      setBoard(details);
      setBoardState(details.state);
      setView("board");
    } catch (reason) {
      setToast({ id: Date.now(), tone: "error", message: reason instanceof Error ? reason.message : "Не удалось открыть доску" });
    } finally {
      setBoardLoading(false);
    }
  };

  const handleBoardCommit = useCallback((_version: number, state: Record<string, unknown>) => {
    setBoardState(state);
  }, []);

  const runBoardHistoryAction = (type: BoardHistoryAction["type"]) => {
    setBoardHistoryAction((current) => ({ type, nonce: (current?.nonce ?? 0) + 1 }));
  };

  const toggleOverlayVideo = (participantId: string) => {
    setCollapsedOverlayVideos((current) => {
      const next = new Set(current);
      if (next.has(participantId)) next.delete(participantId);
      else next.add(participantId);
      return next;
    });
  };

  const startOverlayDrag = (event: React.PointerEvent<HTMLDivElement>) => {
    if (!boardWorkspaceRef.current || !overlayRef.current) return;
    const overlayRect = overlayRef.current.getBoundingClientRect();
    overlayDrag.current = {
      pointerId: event.pointerId,
      offsetX: event.clientX - overlayRect.left,
      offsetY: event.clientY - overlayRect.top,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
    const workspaceRect = boardWorkspaceRef.current.getBoundingClientRect();
    setOverlayPosition({ x: overlayRect.left - workspaceRect.left, y: overlayRect.top - workspaceRect.top });
  };

  const moveOverlay = (event: React.PointerEvent<HTMLDivElement>) => {
    const drag = overlayDrag.current;
    const workspace = boardWorkspaceRef.current;
    const overlay = overlayRef.current;
    if (!drag || drag.pointerId !== event.pointerId || !workspace || !overlay) return;
    const workspaceRect = workspace.getBoundingClientRect();
    const overlayRect = overlay.getBoundingClientRect();
    setOverlayPosition({
      x: Math.max(12, Math.min(workspaceRect.width - overlayRect.width - 12, event.clientX - workspaceRect.left - drag.offsetX)),
      y: Math.max(12, Math.min(workspaceRect.height - overlayRect.height - 12, event.clientY - workspaceRect.top - drag.offsetY)),
    });
  };

  const finishOverlayDrag = (event: React.PointerEvent<HTMLDivElement>) => {
    const workspace = boardWorkspaceRef.current;
    const overlay = overlayRef.current;
    if (!overlayDrag.current || !workspace || !overlay) return;
    const workspaceRect = workspace.getBoundingClientRect();
    const overlayRect = overlay.getBoundingClientRect();
    const horizontal = overlayRect.left + overlayRect.width / 2 < workspaceRect.left + workspaceRect.width / 2 ? "left" : "right";
    const vertical = overlayRect.top + overlayRect.height / 2 < workspaceRect.top + workspaceRect.height / 2 ? "top" : "bottom";
    setOverlayCorner(`${vertical}-${horizontal}` as OverlayCorner);
    setOverlayPosition(null);
    overlayDrag.current = null;
    event.currentTarget.releasePointerCapture(event.pointerId);
  };

  return (
    <div ref={stageRef} className={`lesson-room__stage${view === "board" ? " lesson-room__stage--board" : ""}`}>
      <div className="lesson-room__topline">
        <div className="lesson-room__topline-copy">
          <Badge tone={room ? "danger" : "info"}>{room ? "Вы в звонке" : "Комната занятия"}</Badge>
          {view === "board" && board ? <span>{board.title} · {boardConnection === "connected" ? "синхронизация включена" : "подключаемся…"}</span> : null}
          {view === "board" ? <div className="lesson-board-history-actions" aria-label="История действий доски"><button type="button" className="call-window-button" disabled={!boardHistoryState.canUndo} onClick={() => runBoardHistoryAction("undo")} aria-label="Отменить последнее действие" title="Назад"><Icon name="undo" size={17} /></button><button type="button" className="call-window-button" disabled={!boardHistoryState.canRedo} onClick={() => runBoardHistoryAction("redo")} aria-label="Вернуть отменённое действие" title="Вперёд"><Icon name="redo" size={17} /></button></div> : null}
        </div>
        <div className="lesson-room__topline-actions">
          <span>{room ? `${participants.length} в звонке` : `${lesson.participants.length} участника`}</span>
          <button type="button" className="call-window-button" onClick={() => void toggleFullscreen()} aria-label={isFullscreen ? "Выйти из полноэкранного режима" : "Развернуть звонок на весь экран"} title={isFullscreen ? "Выйти из полноэкранного режима (Esc)" : "Развернуть звонок на весь экран"}><Icon name={isFullscreen ? "fullscreenExit" : "fullscreen"} size={18} /></button>
        </div>
      </div>

      {room && view === "board" && board && boardState ? (
        <div ref={boardWorkspaceRef} className="lesson-board-workspace">
          <BoardCanvas
            boardId={board.id}
            state={boardState}
            readOnly={board.status === "archived"}
            onConnectionChange={setBoardConnection}
            onParticipantsChange={setBoardParticipants}
            onCommit={handleBoardCommit}
            onError={(message) => setToast({ id: Date.now(), tone: "error", message })}
            historyAction={boardHistoryAction}
            onHistoryStateChange={setBoardHistoryState}
          />
          <div
            ref={overlayRef}
            className={`board-call-overlay board-call-overlay--${overlayCorner}${overlayPosition ? " is-dragging" : ""}`}
            style={overlayPosition ? { left: overlayPosition.x, top: overlayPosition.y, right: "auto", bottom: "auto" } : undefined}
            onPointerDown={startOverlayDrag}
            onPointerMove={moveOverlay}
            onPointerUp={finishOverlayDrag}
            onPointerCancel={finishOverlayDrag}
            title="Перетащите видео в нужный угол"
          >
            {overlayParticipants.map((participant) => {
              const details = participantDetails.get(participant.identity);
              return <ParticipantMedia key={participant.identity} participant={participant} displayName={participant.name || details?.user.full_name || "Участник"} roleLabel={details?.role === "teacher" ? "Преподаватель" : "Говорит"} local={participant === room.localParticipant} collapsed={collapsedOverlayVideos.has(participant.identity)} onToggleCollapsed={() => toggleOverlayVideo(participant.identity)} />;
            })}
          </div>
        </div>
      ) : room ? (
        <div className={`participant-grid${participants.length === 1 ? " participant-grid--single" : participants.length === 2 ? " participant-grid--two" : ""}`}>
          {participants.map((participant) => {
            const details = participantDetails.get(participant.identity);
            return (
              <ParticipantMedia
                key={participant.identity}
                participant={participant}
                displayName={participant.name || details?.user.full_name || "Участник"}
                roleLabel={details?.role === "teacher" ? "Преподаватель" : "Ученик"}
                local={participant === room.localParticipant}
              />
            );
          })}
        </div>
      ) : (
        <div className="video-room-empty">
          <Icon name="camera" size={40} />
          <h2>{lesson.video_call && canJoin ? "Комната готова" : "Комната ещё не открыта"}</h2>
          <p>{lesson.video_call && canJoin ? "Подключитесь к занятию с камерой и микрофоном." : isTeacher ? "Создайте комнату и войдите в звонок." : "Кнопка подключения появится после начала занятия."}</p>
          {canJoin && (lesson.video_call || isTeacher) ? <button className="button button--primary" disabled={connecting} onClick={() => void join()}>{connecting ? "Подключаем…" : lesson.video_call ? "Подключиться" : "Создать комнату и войти"}</button> : null}
        </div>
      )}

      <Toast notice={toast} onClose={() => setToast(null)} />
      {room ? (
        <div className="call-controls" aria-label="Управление звонком">
          {view === "board" ? <button className="call-control" onClick={() => setView("video")} aria-label="Вернуться к видео" title="Вернуться к видео"><Icon name="camera" /></button> : <button className="call-control" disabled={boardLoading} onClick={() => void openBoard()} aria-label="Открыть доску" title="Открыть доску в полноэкранном режиме"><Icon name="board" /></button>}
          <button className={`call-control ${microphoneOn ? "" : "is-off"}`} onClick={() => void toggleMicrophone()} aria-label="Микрофон"><Icon name="microphone" /></button>
          <button className={`call-control ${cameraOn ? "" : "is-off"}`} onClick={() => void toggleCamera()} aria-label="Камера"><Icon name="camera" /></button>
          <button className="call-control call-control--danger" onClick={() => void leave()} aria-label="Выйти из звонка"><Icon name="phone" /></button>
        </div>
      ) : <div />}
    </div>
  );
}
