import type { AssignmentItem, AssignmentItemAuthor } from "../../api/types";
import { Badge } from "../ui/Badge";
import { Icon } from "../ui/Icon";

const typeLabels: Record<AssignmentItem["item_type"], string> = {
  text: "Развёрнутый ответ",
  test: "Выбор ответа",
  file: "Загрузка файла",
  code: "Программный код",
};

function referenceAnswer(item: AssignmentItem | AssignmentItemAuthor): string | null {
  if (!("reference_answer" in item) || !item.reference_answer) return null;
  if (item.item_type === "test") {
    const options = Array.isArray(item.config.options) ? item.config.options.map(String) : [];
    const index = Number(item.reference_answer.correct_option_index);
    return Number.isInteger(index) && options[index] ? options[index] : null;
  }
  const value = item.reference_answer.text ?? item.reference_answer.source;
  return typeof value === "string" && value.trim() ? value : null;
}

export function AssignmentItemsPreview({
  items,
  showReferenceAnswers = false,
}: {
  items: Array<AssignmentItem | AssignmentItemAuthor>;
  showReferenceAnswers?: boolean;
}) {
  return (
    <div className="assignment-items-preview">
      {[...items].sort((a, b) => a.position - b.position).map((item, index) => {
        const options = Array.isArray(item.config.options) ? item.config.options.map(String) : [];
        const languages = Array.isArray(item.config.allowed_languages) ? item.config.allowed_languages.map(String) : [];
        const answer = showReferenceAnswers ? referenceAnswer(item) : null;
        return (
          <article className="assignment-item-preview" key={item.id}>
            <div className="assignment-item-preview__number">{index + 1}</div>
            <div className="assignment-item-preview__content">
              <header><div><Badge tone="info">{typeLabels[item.item_type]}</Badge><Badge tone="neutral">до {item.max_score} баллов</Badge></div><h3>{item.title}</h3></header>
              <p className="assignment-item-preview__prompt">{item.prompt}</p>
              {item.item_type === "test" && options.length ? <div className="assignment-option-preview">{options.map((option, optionIndex) => <span key={`${item.id}-${optionIndex}`}><i>{String.fromCharCode(65 + optionIndex)}</i>{option}</span>)}</div> : null}
              {item.item_type === "code" ? <div className="assignment-code-requirements"><Icon name="courses" size={17} /><span>{languages.length ? `Допустимые языки: ${languages.join(", ")}` : "Ответ в виде программного кода"}</span></div> : null}
              {item.item_type === "file" ? <div className="assignment-code-requirements"><Icon name="assignment" size={17} /><span>Ученик должен прикрепить файл к ответу</span></div> : null}
              {answer ? <details className="assignment-reference-answer"><summary>Эталонный ответ для преподавателя</summary><p>{answer}</p></details> : null}
            </div>
          </article>
        );
      })}
    </div>
  );
}
