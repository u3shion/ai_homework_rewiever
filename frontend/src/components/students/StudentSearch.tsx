import { type KeyboardEvent, useEffect, useId, useMemo, useRef, useState } from "react";

import type { User } from "../../api/types";
import { Avatar } from "../ui/Avatar";
import { Icon } from "../ui/Icon";

interface StudentSearchProps {
  students: User[];
  value: string;
  onChange: (studentId: string) => void;
  label?: string;
  ariaLabel?: string;
  placeholder?: string;
  disabled?: boolean;
}

export function StudentSearch({ students, value, onChange, label, ariaLabel = "Поиск ученика", placeholder = "Начните вводить имя", disabled = false }: StudentSearchProps) {
  const inputId = useId();
  const listId = `${inputId}-listbox`;
  const selectedStudent = students.find((student) => student.id === value);
  const [query, setQuery] = useState(selectedStudent?.full_name ?? "");
  const [open, setOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const changingFromInput = useRef(false);

  useEffect(() => {
    if (changingFromInput.current) {
      changingFromInput.current = false;
      return;
    }
    setQuery(selectedStudent?.full_name ?? "");
  }, [selectedStudent?.full_name, value]);

  const matches = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase("ru-RU");
    const selectedName = selectedStudent?.full_name.toLocaleLowerCase("ru-RU") ?? "";
    const searchTerm = normalized === selectedName ? "" : normalized;
    return students
      .filter((student) => !searchTerm || student.full_name.toLocaleLowerCase("ru-RU").includes(searchTerm))
      .slice(0, 8);
  }, [query, selectedStudent?.full_name, students]);

  useEffect(() => {
    setHighlightedIndex(0);
  }, [query, open]);

  const selectStudent = (student: User) => {
    onChange(student.id);
    setQuery(student.full_name);
    setOpen(false);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setHighlightedIndex(0);
      } else {
        setHighlightedIndex((index) => matches.length ? (index + 1) % matches.length : 0);
      }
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
      selectStudent(matches[highlightedIndex]);
    } else if (event.key === "Escape") {
      setOpen(false);
      setQuery(selectedStudent?.full_name ?? "");
    }
  };

  return (
    <div className="student-search">
      {label ? <label htmlFor={inputId}>{label}</label> : null}
      <div className="student-search__control">
        <Icon name="search" size={18} />
        <input
          id={inputId}
          type="text"
          role="combobox"
          autoComplete="off"
          aria-label={label ? undefined : ariaLabel}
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
            setQuery(selectedStudent?.full_name ?? "");
          }}
          onChange={(event) => {
            const nextQuery = event.target.value;
            setQuery(nextQuery);
            if (selectedStudent && nextQuery !== selectedStudent.full_name) {
              changingFromInput.current = true;
              onChange("");
            }
            setOpen(true);
          }}
          onKeyDown={handleKeyDown}
        />
      </div>
      {open ? (
        <div className="student-search__dropdown" id={listId} role="listbox">
          {matches.length ? matches.map((student, index) => (
            <button
              className={index === highlightedIndex ? "student-search__option is-highlighted" : "student-search__option"}
              id={`${listId}-${student.id}`}
              type="button"
              role="option"
              tabIndex={-1}
              aria-selected={student.id === value}
              key={student.id}
              onMouseDown={(event) => event.preventDefault()}
              onMouseEnter={() => setHighlightedIndex(index)}
              onClick={() => selectStudent(student)}
            >
              <Avatar name={student.full_name} size="small" tone={index % 2 ? "violet" : "orange"} />
              <span><strong>{student.full_name}</strong><small>{student.email}</small></span>
            </button>
          )) : <p className="student-search__empty">Совпадений не найдено</p>}
        </div>
      ) : null}
    </div>
  );
}
