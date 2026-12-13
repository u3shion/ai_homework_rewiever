import { useEffect, useMemo, useRef, useState } from "react";
import {
  Participant,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";

import { apiRequest } from "../../api/client";
import type { LessonDetails, LessonVideoCall, LessonVideoCallToken } from "../../api/types";
import { Avatar } from "../ui/Avatar";
import { Badge } from "../ui/Badge";
import { Icon } from "../ui/Icon";

interface ParticipantMediaProps {
  participant: Participant;
  displayName: string;
  roleLabel: string;
  local: boolean;
  revision: number;
}

function ParticipantMedia({
  participant,
  displayName,
  roleLabel,
  local,
  revision,
}: ParticipantMediaProps) {
  const videoRef = useRef<HTMLDivElement>(null);
  const audioRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const attachedTracks: Track[] = [];
    const camera = participant.getTrackPublication(Track.Source.Camera)?.track;
    if (camera && videoRef.current) {
      videoRef.current.replaceChildren(camera.attach());
      attachedTracks.push(camera);
    } else {
      videoRef.current?.replaceChildren();
    }

    if (!local) {
      const microphone = participant.getTrackPublication(Track.Source.Microphone)?.track;
      if (microphone && audioRef.current) {
        audioRef.current.replaceChildren(microphone.attach());
        attachedTracks.push(microphone);
      } else {
        audioRef.current?.replaceChildren();
      }
    }

    return () => {
      attachedTracks.forEach((track) => track.detach());
      videoRef.current?.replaceChildren();
      audioRef.current?.replaceChildren();
    };
  }, [local, participant, revision]);

  const hasCamera = Boolean(participant.getTrackPublication(Track.Source.Camera)?.track)
    && !participant.getTrackPublication(Track.Source.Camera)?.isMuted;

  return (
    <article className="participant-tile participant-tile--live">
      <div className="participant-tile__video" ref={videoRef} />
      {!hasCamera ? <Avatar name={displayName} size="large" tone={local ? "green" : "violet"} /> : null}
      <div className="participant-tile__caption">
        <strong>{displayName}{local ? " · вы" : ""}</strong>
        <span>{roleLabel}</span>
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

export function LessonVideoRoom({ lesson, isTeacher, onLessonChanged }: LessonVideoRoomProps) {
  const [room, setRoom] = useState<Room | null>(null);
  const [revision, setRevision] = useState(0);
  const [connecting, setConnecting] = useState(false);
  const [microphoneOn, setMicrophoneOn] = useState(true);
  const [cameraOn, setCameraOn] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => () => {
    if (room) void room.disconnect();
  }, [room]);

  const participants = useMemo(
    () => room ? [room.localParticipant, ...room.remoteParticipants.values()] : [],
    [room, revision],
  );

  const participantDetails = useMemo(
    () => new Map(lesson.participants.map((item) => [item.user.id, item])),
    [lesson.participants],
  );
  const canJoin = isTeacher || lesson.status === "in_progress";

  const join = async () => {
    setConnecting(true);
    setError(null);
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
      nextRoom
        .on(RoomEvent.ParticipantConnected, refresh)
        .on(RoomEvent.ParticipantDisconnected, refresh)
        .on(RoomEvent.TrackSubscribed, refresh)
        .on(RoomEvent.TrackUnsubscribed, refresh)
        .on(RoomEvent.LocalTrackPublished, refresh)
        .on(RoomEvent.LocalTrackUnpublished, refresh)
        .on(RoomEvent.TrackMuted, refresh)
        .on(RoomEvent.TrackUnmuted, refresh)
        .on(RoomEvent.Disconnected, () => setRoom(null));

      await nextRoom.connect(credentials.server_url, credentials.token);
      setRoom(nextRoom);
      await nextRoom.localParticipant.setMicrophoneEnabled(true);
      await nextRoom.localParticipant.setCameraEnabled(true);
      setMicrophoneOn(true);
      setCameraOn(true);
      refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось подключиться к звонку");
    } finally {
      setConnecting(false);
    }
  };

  const leave = async () => {
    if (!room) return;
    await room.disconnect();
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

  return (
    <div className="lesson-room__stage">
      <div className="lesson-room__topline">
        <Badge tone={room ? "danger" : "info"}>{room ? "Вы в звонке" : "Комната занятия"}</Badge>
        <span>{room ? `${participants.length} в звонке` : `${lesson.participants.length} участника`}</span>
      </div>

      {room ? (
        <div className="participant-grid">
          {participants.map((participant) => {
            const details = participantDetails.get(participant.identity);
            return (
              <ParticipantMedia
                key={participant.identity}
                participant={participant}
                displayName={participant.name || details?.user.full_name || "Участник"}
                roleLabel={details?.role === "teacher" ? "Преподаватель" : "Ученик"}
                local={participant === room.localParticipant}
                revision={revision}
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

      {error ? <div className="video-room-error"><Icon name="alert" />{error}</div> : null}
      {room ? (
        <div className="call-controls" aria-label="Управление звонком">
          <button className={`call-control ${microphoneOn ? "" : "is-off"}`} onClick={() => void toggleMicrophone()} aria-label="Микрофон"><Icon name="microphone" /></button>
          <button className={`call-control ${cameraOn ? "" : "is-off"}`} onClick={() => void toggleCamera()} aria-label="Камера"><Icon name="camera" /></button>
          <button className="call-control call-control--danger" onClick={() => void leave()} aria-label="Выйти из звонка"><Icon name="phone" /></button>
        </div>
      ) : <div />}
    </div>
  );
}
