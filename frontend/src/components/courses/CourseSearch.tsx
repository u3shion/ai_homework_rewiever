import { type KeyboardEvent, useEffect, useId, useMemo, useRef, useState } from "react";

import type { Course } from "../../api/types";
import { Icon } from "../ui/Icon";

interface CourseSearchProps {
  courses: Course[];
  value: string;
  onChange: (courseId: string) => void;
  label?: string;
  placeholder?: string;
  disabled?: boolean;
}

export function CourseSearch({ courses, value, onChange, label = "Курс", placeholder = "Начните вводить название", disabled = false }: CourseSearchProps) {
  const inputId = useId();
  const listId = `${inputId}-listbox`;
  const selectedCourse = courses.find((course) => course.id === value);
  const [query, setQuery] = useState(selectedCourse?.title ?? "");
  const [open, setOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const changingFromInput = useRef(false);

  useEffect(() => {
    if (changingFromInput.current) {
      changingFromInput.current = false;
      return;
    }
    setQuery(selectedCourse?.title ?? "");
  }, [selectedCourse?.title, value]);

  const matches = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase("ru-RU");
    const selectedTitle = selectedCourse?.title.toLocaleLowerCase("ru-RU") ?? "";
    const searchTerm = normalized === selectedTitle ? "" : normalized;
    return courses
      .filter((course) => !searchTerm || course.title.toLocaleLowerCase("ru-RU").includes(searchTerm))
      .slice(0, 8);
  }, [courses, query, selectedCourse?.title]);

  useEffect(() => {
    setHighlightedIndex(0);
  }, [query, open]);

  const selectCourse = (course: Course) => {
    onChange(course.id);
    setQuery(course.title);
    setOpen(false);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) setOpen(true);
      else setHighlightedIndex((index) => matches.length ? (index + 1) % matches.length : 0);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setHighlightedIndex(matches.length ? matches.length - 1 : 0);
      } else {
        setHighlightedIndex((index) => matches.length ? (index - 1 + matches.length) % matches.length : 0);
      }
    } else if (event.key === "Enter" && open && matches[highlightedIndex]) {
      event.preventDefault();
      selectCourse(matches[highlightedIndex]);
    } else if (event.key === "Escape") {
      setOpen(false);
      setQuery(selectedCourse?.title ?? "");
    }
  };

  return <div className="student-search course-search">
    <label htmlFor={inputId}>{label}</label>
    <div className="student-search__control">
      <Icon name="search" size={18} />
      <input
        id={inputId}
        type="text"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={open && matches[highlightedIndex] ? `${listId}-${matches[highlightedIndex].id}` : undefined}
        placeholder={placeholder}
        value={query}
        disabled={disabled}
        onFocus={(event) => {
          setOpen(true);
          event.currentTarget.select();
        }}
        onBlur={() => {
          setOpen(false);
          setQuery(selectedCourse?.title ?? "");
        }}
        onChange={(event) => {
          const nextQuery = event.target.value;
          setQuery(nextQuery);
          if (selectedCourse && nextQuery !== selectedCourse.title) {
            changingFromInput.current = true;
            onChange("");
          }
          setOpen(true);
        }}
        onKeyDown={handleKeyDown}
      />
    </div>
    {open ? <div className="student-search__dropdown" id={listId} role="listbox">
      {matches.length ? matches.map((course, index) => <button
        className={index === highlightedIndex ? "student-search__option is-highlighted" : "student-search__option"}
        id={`${listId}-${course.id}`}
        type="button"
        role="option"
        tabIndex={-1}
        aria-selected={course.id === value}
        key={course.id}
        onMouseDown={(event) => event.preventDefault()}
        onMouseEnter={() => setHighlightedIndex(index)}
        onClick={() => selectCourse(course)}
      >
        <span className="entity-row__icon"><Icon name="courses" size={18} /></span>
        <span><strong>{course.title}</strong><small>{course.description ?? "Без описания"}</small></span>
      </button>) : <p className="student-search__empty">Совпадений не найдено</p>}
    </div> : null}
  </div>;
}
