import type { ReactNode } from "react";

import { Icon } from "./Icon";

export function PageLoader() {
  return (
    <div className="page-state" aria-live="polite">
      <span className="spinner" />
      <p>Загружаем данные…</p>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="page-state page-state--error">
      <Icon name="alert" size={28} />
      <div>
        <strong>Не удалось загрузить данные</strong>
        <p>{message}</p>
      </div>
      {onRetry ? <button className="button button--secondary" onClick={onRetry}>Повторить</button> : null}
    </div>
  );
}

export function EmptyState({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <div className="empty-state">
      <span className="empty-state__mark" />
      <strong>{title}</strong>
      <p>{text}</p>
      {action}
    </div>
  );
}
