import { Link } from "react-router-dom";

import type { StudentDashboardAssignment } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import { EmptyState } from "../ui/AsyncState";
import { Badge, StatusBadge } from "../ui/Badge";
import { Icon } from "../ui/Icon";

export function AssignmentList({ assignments }: { assignments: StudentDashboardAssignment[] }) {
  if (!assignments.length) {
    return <EmptyState title="Нет активных заданий" text="Все задания выполнены или ещё не опубликованы." />;
  }
  return (
    <div className="entity-list">
      {assignments.map((assignment) => (
        <Link className="entity-row" to={`/assignments/${assignment.id}`} key={assignment.id}>
          <div className="entity-row__icon"><Icon name="assignment" size={19} /></div>
          <div className="entity-row__copy">
            <h3>{assignment.title}</h3>
            <p>{assignment.course_title} · {formatDateTime(assignment.due_at)}</p>
          </div>
          <div className="entity-row__meta">
            {assignment.is_overdue ? <Badge tone="danger">Просрочено</Badge> : <StatusBadge status={assignment.recipient_status} />}
          </div>
        </Link>
      ))}
    </div>
  );
}
