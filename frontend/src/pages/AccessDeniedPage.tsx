import { Link } from "react-router-dom";

import { Icon } from "../components/ui/Icon";

export function AccessDeniedPage() {
  return <div className="page-state page-state--access"><span className="page-state__icon"><Icon name="alert" size={28} /></span><strong>Нет доступа к этой странице</strong><p>Раздел предназначен для другой роли. Вернитесь к своему рабочему пространству.</p><Link className="button button--primary" to="/">На главную</Link></div>;
}
