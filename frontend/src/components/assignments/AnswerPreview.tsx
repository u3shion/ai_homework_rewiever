import type { AssignmentItem, SubmissionAnswer } from "../../api/types";

export function AnswerPreview({ item, answer }: { item: AssignmentItem; answer?: SubmissionAnswer }) {
  if (!answer) return <p className="answer-empty">Ответ не сохранён</p>;
  if (item.item_type === "test") {
    const selected = Array.isArray(answer.content.selected) ? answer.content.selected : [];
    return <p className="answer-preview">Выбрано: {selected.map(String).join(", ") || "—"}</p>;
  }
  if (item.item_type === "code") {
    return <pre className="code-answer"><code>{String(answer.content.source ?? "")}</code></pre>;
  }
  if (item.item_type === "file") return <p className="answer-preview">Файл прикреплён к ответу</p>;
  return <p className="answer-preview answer-preview--text">{String(answer.content.text ?? "") || "—"}</p>;
}
