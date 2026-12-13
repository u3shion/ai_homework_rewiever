import type { PropsWithChildren } from "react";

type BadgeTone = "neutral" | "info" | "success" | "warning" | "danger" | "violet";

interface BadgeProps extends PropsWithChildren {
  tone?: BadgeTone;
}

export function Badge({ tone = "neutral", children }: BadgeProps) {
  return <span className={`badge badge--${tone}`}>{children}</span>;
}

const labels: Record<string, string> = {
  draft: "Черновик",
  active: "Активен",
  published: "Опубликовано",
  scheduled: "Запланировано",
  in_progress: "В работе",
  completed: "Завершено",
  cancelled: "Отменено",
  assigned: "Не начато",
  submitted: "Отправлено",
  in_review: "На проверке",
  changes_requested: "Нужны правки",
  graded: "Проверено",
  archived: "В архиве",
  closed: "Закрыто",
  paused: "Приостановлено",
  todo: "Запланировано",
  planned: "Ожидается",
  present: "Присутствует",
  absent: "Отсутствует",
  late: "Опоздал",
  uploaded: "Загружено",
  queued: "В очереди",
  processing: "Обработка",
  transcribing: "Транскрибация",
  ready: "Готово",
  failed: "Ошибка",
  superseded: "Предыдущая попытка",
  accepted: "Принято",
  rejected: "Скрыто",
};

const tones: Record<string, BadgeTone> = {
  active: "success",
  published: "success",
  completed: "success",
  graded: "success",
  scheduled: "info",
  submitted: "info",
  in_review: "violet",
  in_progress: "warning",
  changes_requested: "warning",
  cancelled: "danger",
  archived: "neutral",
  present: "success",
  ready: "success",
  planned: "info",
  uploaded: "info",
  queued: "info",
  processing: "warning",
  transcribing: "violet",
  absent: "danger",
  failed: "danger",
  late: "warning",
  superseded: "neutral",
  accepted: "success",
  rejected: "neutral",
};

export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={tones[status] ?? "neutral"}>{labels[status] ?? status}</Badge>;
}
