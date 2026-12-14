import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import type { User } from "../../api/types";
import { Avatar } from "../ui/Avatar";
import { Icon } from "../ui/Icon";

export function Topbar({ user, onMenu }: { user: User; onMenu: () => void }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [noticeOpen, setNoticeOpen] = useState(false);
  const [searchMessage, setSearchMessage] = useState<string | null>(null);

  const search = (event: FormEvent) => {
    event.preventDefault();
    const value = query.trim().toLowerCase();
    if (!value) return;
    const target = value.includes("доск") ? "/boards"
      : value.includes("урок") || value.includes("занят") || value.includes("звон") ? "/lessons"
        : value.includes("задан") || value.includes("домаш") || value.includes("работ") ? "/assignments"
          : value.includes("учен") && user.role === "teacher" ? "/students"
            : value.includes("прогресс") || value.includes("план") ? (user.role === "student" ? "/progress" : "/students")
              : value.includes("курс") || value.includes("предмет") || value.includes("тем") ? "/courses"
                : null;
    if (target) {
      navigate(target);
      setQuery("");
      setSearchMessage(null);
    } else {
      setSearchMessage("Уточните раздел: курс, занятие, задание, ученик или доска");
    }
  };

  return (
    <header className="topbar">
      <button className="icon-button topbar__menu" onClick={onMenu} aria-label="Открыть меню">
        <Icon name="menu" />
      </button>
      <form className="search-box" onSubmit={search}>
        <Icon name="search" size={18} />
        <input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setSearchMessage(null); }} placeholder="Перейти к курсам, занятиям или заданиям" aria-label="Быстрый переход" />
        {searchMessage ? <span className="search-box__message">{searchMessage}</span> : null}
      </form>
      <div className="topbar__actions">
        <button className="icon-button" aria-label="Уведомления" aria-expanded={noticeOpen} onClick={() => setNoticeOpen((value) => !value)}>
          <Icon name="bell" />
        </button>
        {noticeOpen ? <div className="notification-popover"><strong>Уведомлений нет</strong><span>Новые задания и результаты появятся здесь.</span></div> : null}
        <div className="topbar__profile">
          <Avatar name={user.full_name} src={user.avatar_url} size="small" />
          <div>
            <strong>{user.full_name}</strong>
            <span>{user.role === "teacher" ? "Преподаватель" : user.role === "student" ? "Ученик" : "Администратор"}</span>
          </div>
        </div>
      </div>
    </header>
  );
}
