import { type KeyboardEvent, useEffect, useId, useState } from "react";

import { apiRequest } from "../../api/client";
import type { CourseCriterion } from "../../api/types";
import { useApiQuery } from "../../hooks/useApiQuery";
import { Icon } from "../ui/Icon";

export type BuilderCriterionDraft = {
  key: string;
  itemKey: string;
  libraryCriterionId: string | null;
  title: string;
  description: string;
  guidance: string;
  maxScore: number;
};

type Props = {
  courseId: string;
  itemKey: string;
  criteria: BuilderCriterionDraft[];
  onAdd: (criterion: BuilderCriterionDraft) => void;
  onRemove: (criterionKey: string) => void;
};

export function AssignmentItemCriteriaEditor({ courseId, itemKey, criteria, onAdd, onRemove }: Props) {
  const searchListId = useId();
  const [expanded, setExpanded] = useState(false);
  const [mode, setMode] = useState<"library" | "new">("library");
  const [search, setSearch] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [guidance, setGuidance] = useState("");
  const [maxScore, setMaxScore] = useState(5);
  const [savingNew, setSavingNew] = useState(false);
  const [creationError, setCreationError] = useState<string | null>(null);

  const libraryQuery = useApiQuery(
    () => courseId
      ? apiRequest<CourseCriterion[]>(`/courses/${courseId}/criteria?limit=5${search.trim() ? `&query=${encodeURIComponent(search.trim())}` : ""}`)
      : Promise.resolve([]),
    [courseId, search],
  );
  const suggestions = libraryQuery.data ?? [];

  useEffect(() => setHighlightedIndex(0), [search, searchOpen]);
  useEffect(() => {
    setSearch("");
    setSearchOpen(false);
  }, [courseId]);

  const selectCriterion = (criterion: CourseCriterion) => {
    if (!criteria.some((value) => value.libraryCriterionId === criterion.id)) {
      onAdd({
        key: crypto.randomUUID(),
        itemKey,
        libraryCriterionId: criterion.id,
        title: criterion.title,
        description: criterion.description ?? "",
        guidance: criterion.guidance ?? "",
        maxScore: Number(criterion.max_score),
      });
    }
    setSearch("");
    setSearchOpen(false);
  };

  const handleSearchKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setSearchOpen(true);
      setHighlightedIndex((index) => suggestions.length ? (index + 1) % suggestions.length : 0);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setSearchOpen(true);
      setHighlightedIndex((index) => suggestions.length ? (index - 1 + suggestions.length) % suggestions.length : 0);
    } else if (event.key === "Enter" && searchOpen && suggestions[highlightedIndex]) {
      event.preventDefault();
      selectCriterion(suggestions[highlightedIndex]);
    } else if (event.key === "Escape") {
      setSearchOpen(false);
    }
  };

  const addNewCriterion = async () => {
    if (!title.trim() || !courseId || savingNew) return;
    setSavingNew(true);
    setCreationError(null);
    try {
      const created = await apiRequest<CourseCriterion>(`/courses/${courseId}/criteria`, {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          description: description.trim() || null,
          guidance: guidance.trim() || null,
          max_score: maxScore,
        }),
      });
      onAdd({
        key: crypto.randomUUID(),
        itemKey,
        libraryCriterionId: created.id,
        title: created.title,
        description: created.description ?? "",
        guidance: created.guidance ?? "",
        maxScore: Number(created.max_score),
      });
      setTitle("");
      setDescription("");
      setGuidance("");
      setMaxScore(5);
      setMode("library");
      await libraryQuery.refetch();
    } catch (reason) {
      setCreationError(reason instanceof Error ? reason.message : "Не удалось сохранить критерий");
    } finally {
      setSavingNew(false);
    }
  };

  return (
    <div className={`item-criteria ${expanded ? "is-expanded" : ""}`}>
      <button
        className="item-criteria__toggle"
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((value) => !value)}
      >
        <Icon name="chevron" size={18} />
        <span>Критерии</span>
        {criteria.length ? <small>{criteria.length}</small> : null}
      </button>

      {expanded ? <div className="item-criteria__content">
        {criteria.length ? <div className="item-criteria__selected">
          {criteria.map((criterion) => <article key={criterion.key}>
            <div><strong>{criterion.title}</strong><span>{criterion.libraryCriterionId ? "Из библиотеки курса" : "Новый критерий"}</span></div>
            <small>до {criterion.maxScore} баллов</small>
            <button type="button" className="icon-button" aria-label={`Удалить критерий «${criterion.title}»`} onClick={() => onRemove(criterion.key)}><Icon name="trash" size={17} /></button>
          </article>)}
        </div> : null}

        <div className="item-criteria__modes" role="tablist" aria-label="Способ добавления критерия">
          <button type="button" role="tab" aria-selected={mode === "library"} className={mode === "library" ? "is-active" : ""} onClick={() => setMode("library")}>Выбрать существующий</button>
          <button type="button" role="tab" aria-selected={mode === "new"} className={mode === "new" ? "is-active" : ""} onClick={() => setMode("new")}>Создать новый</button>
        </div>

        {mode === "library" ? <div className="criterion-search">
          <label htmlFor={`${searchListId}-input`}>Поиск по названию</label>
          <div className="criterion-search__control"><Icon name="search" size={18} /><input
            id={`${searchListId}-input`}
            type="text"
            role="combobox"
            autoComplete="off"
            aria-autocomplete="list"
            aria-expanded={searchOpen}
            aria-controls={searchListId}
            aria-activedescendant={searchOpen && suggestions[highlightedIndex] ? `${searchListId}-${suggestions[highlightedIndex].id}` : undefined}
            placeholder="Начните вводить название критерия"
            value={search}
            onFocus={() => setSearchOpen(true)}
            onBlur={() => setSearchOpen(false)}
            onChange={(event) => { setSearch(event.target.value); setSearchOpen(true); }}
            onKeyDown={handleSearchKeyDown}
          /></div>
          {searchOpen ? <div className="criterion-search__dropdown" id={searchListId} role="listbox">
            {libraryQuery.loading && !libraryQuery.data ? <p>Загружаем критерии…</p> : suggestions.length ? suggestions.map((criterion, index) => <button
              type="button"
              role="option"
              id={`${searchListId}-${criterion.id}`}
              aria-selected={criteria.some((value) => value.libraryCriterionId === criterion.id)}
              className={index === highlightedIndex ? "is-highlighted" : ""}
              key={criterion.id}
              onMouseDown={(event) => event.preventDefault()}
              onMouseEnter={() => setHighlightedIndex(index)}
              onClick={() => selectCriterion(criterion)}
            ><span><strong>{criterion.title}</strong><small>{criterion.description || "Без описания"}</small></span><span><b>до {criterion.max_score}</b><small>использован {criterion.usage_count} раз</small></span></button>) : <p>{libraryQuery.error || "Критерии не найдены"}</p>}
          </div> : null}
        </div> : <div className="criterion-create-form">
          <label><span>Название</span><input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
          <label><span>Баллы</span><input type="number" min={0} max={100} value={maxScore} onChange={(event) => setMaxScore(Number(event.target.value))} /></label>
          <label className="criterion-create-form__wide"><span>Описание для ученика</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} /></label>
          <label className="criterion-create-form__wide"><span>Подсказка проверяющему</span><textarea value={guidance} onChange={(event) => setGuidance(event.target.value)} /></label>
          {creationError ? <p className="criterion-create-form__error"><Icon name="alert" size={17} />{creationError}</p> : null}
          <div className="criterion-create-form__footer"><small>Критерий сразу сохранится в библиотеке курса.</small><button type="button" className="icon-button criterion-confirm-button" title="Добавить критерий" aria-label="Добавить критерий" aria-busy={savingNew} disabled={!title.trim() || savingNew} onClick={() => void addNewCriterion()}><Icon name="check" size={20} /></button></div>
        </div>}
      </div> : null}
    </div>
  );
}
