import type { DashboardLesson } from "../../api/types";
import { Link } from "react-router-dom";
import { formatDateTime, formatTime } from "../../lib/format";
import { EmptyState } from "../ui/AsyncState";
import { StatusBadge } from "../ui/Badge";
import { Icon } from "../ui/Icon";

export function LessonList({ lessons, compact = false }: { lessons: DashboardLesson[]; compact?: boolean }) {
  if (!lessons.length) {
    return <EmptyState title="Нет ближайших занятий" text="Новое занятие появится здесь после планирования." />;
  }
  return (
    <div className="entity-list">
      {lessons.map((lesson) => (
        <Link className="entity-row" to={`/lessons/${lesson.id}`} key={lesson.id}>
          <div className="entity-row__time">
            <strong>{formatTime(lesson.scheduled_start_at)}</strong>
            <span>{new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "short" }).format(new Date(lesson.scheduled_start_at))}</span>
          </div>
          <div className="entity-row__icon"><Icon name="calendar" size={19} /></div>
          <div className="entity-row__copy">
            <h3>{lesson.title}</h3>
            <p>{lesson.course_title}{compact ? "" : ` · до ${formatTime(lesson.scheduled_end_at)}`}</p>
          </div>
          <div className="entity-row__meta">
            <StatusBadge status={lesson.status} />
            {!compact ? <small>{formatDateTime(lesson.scheduled_start_at)}</small> : null}
          </div>
        </Link>
      ))}
    </div>
  );
}
