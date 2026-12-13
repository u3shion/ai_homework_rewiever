import { Link } from "react-router-dom";

export function NotFoundPage() {
  return <div className="page-state"><strong>Страница не найдена</strong><p>Проверьте адрес или вернитесь к обзору.</p><Link className="button button--primary" to="/">На главную</Link></div>;
}
