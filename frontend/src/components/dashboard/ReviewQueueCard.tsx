import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import type { TeacherDashboardReviewItem } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import { Avatar } from "../ui/Avatar";
import { StatusBadge } from "../ui/Badge";
import { Card, CardBody } from "../ui/Card";

const PAGE_SIZE = 5;

export function ReviewQueueCard({ items }: { items: TeacherDashboardReviewItem[] }) {
  const sortedItems = useMemo(() => items.slice().sort((left, right) => new Date(left.submitted_at).getTime() - new Date(right.submitted_at).getTime()), [items]);
  const pageCount = Math.max(1, Math.ceil(sortedItems.length / PAGE_SIZE));
  const [page, setPage] = useState(1);

  useEffect(() => {
    setPage((current) => Math.min(current, pageCount));
  }, [pageCount]);

  const visibleItems = sortedItems.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return <Card className="review-queue-card dashboard-card--header-link">
    <header className="card__header"><Link className="dashboard-card-header-link" to="/assignments" aria-label="Открыть все задания"><h2>Очередь проверки</h2><p>Сначала самые ранние отправки</p></Link></header>
    <CardBody className="card__body--flush">
      {visibleItems.length ? <div className="entity-list">{visibleItems.map((item) => <Link className="entity-row" to={`/assignments/${item.assignment_id}?submission=${item.submission_id}`} key={item.submission_id}>
        <Avatar name={item.student_name} size="small" tone="orange" />
        <div className="entity-row__copy"><h3>{item.student_name}</h3><p>{item.assignment_title} · {item.course_title}</p></div>
        <div className="entity-row__meta"><StatusBadge status={item.recipient_status} /><small>{formatDateTime(item.submitted_at)}</small></div>
      </Link>)}</div> : <div className="empty-inline"><strong>Очередь пуста</strong><span>Все отправленные работы обработаны.</span></div>}
      {sortedItems.length > PAGE_SIZE ? <nav className="review-pagination" aria-label="Страницы очереди проверки"><span>Страница {page} из {pageCount}</span><div>{Array.from({ length: pageCount }, (_, index) => index + 1).map((pageNumber) => <button type="button" className={pageNumber === page ? "is-active" : ""} aria-current={pageNumber === page ? "page" : undefined} onClick={() => setPage(pageNumber)} key={pageNumber}>{pageNumber}</button>)}</div></nav> : null}
    </CardBody>
  </Card>;
}
