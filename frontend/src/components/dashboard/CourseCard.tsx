import { Link } from "react-router-dom";

import type { StudentDashboardCourse, TeacherDashboardCourse } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import { getSubjectVisual } from "../../lib/subjectVisual";
import { Badge, StatusBadge } from "../ui/Badge";
import { Icon } from "../ui/Icon";

type CourseCardProps =
  | { kind: "student"; course: StudentDashboardCourse }
  | { kind: "teacher"; course: TeacherDashboardCourse };

export function CourseCard(props: CourseCardProps) {
  const { course } = props;
  const subject = getSubjectVisual(`${course.subject_name} ${course.title}`);
  return (
    <Link className="course-card" to={`/courses/${course.id}`}>
      <header className="course-card__header">
        <span className={`subject-mark subject-mark--${subject.tone}`} aria-label={`Предмет: ${subject.label}`}>
          <Icon name={subject.icon} size={24} />
        </span>
        <StatusBadge status={course.status} />
      </header>
      <div className="course-card__copy">
        <span>{course.subject_name}</span>
        <h3>{course.title}</h3>
        {props.kind === "student" ? <p>{props.course.teacher_name}</p> : null}
      </div>
      <footer className="course-card__footer">
        {props.kind === "student" ? (
          <>
            <div><strong>{props.course.pending_assignment_count}</strong><span>заданий</span></div>
            <div><strong>{props.course.board_count}</strong><span>досок</span></div>
            <Badge tone={props.course.next_lesson_at ? "info" : "neutral"}>
              {props.course.next_lesson_at ? formatDateTime(props.course.next_lesson_at) : "Нет занятий"}
            </Badge>
          </>
        ) : (
          <>
            <div><strong>{props.course.student_count}</strong><span>учеников</span></div>
            <div><strong>{props.course.review_queue_count}</strong><span>на проверке</span></div>
            <div><strong>{props.course.board_count}</strong><span>досок</span></div>
          </>
        )}
      </footer>
    </Link>
  );
}
