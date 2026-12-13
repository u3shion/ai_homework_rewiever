import type { IconName } from "./Icon";
import { Icon } from "./Icon";

interface MetricCardProps {
  label: string;
  value: number | string;
  hint: string;
  icon: IconName;
  tone?: "blue" | "violet" | "green" | "orange";
}

export function MetricCard({ label, value, hint, icon, tone = "blue" }: MetricCardProps) {
  return (
    <article className="metric-card">
      <div className={`metric-card__icon metric-card__icon--${tone}`}>
        <Icon name={icon} />
      </div>
      <div className="metric-card__copy">
        <span>{label}</span>
        <strong>{value}</strong>
        <small>{hint}</small>
      </div>
    </article>
  );
}
