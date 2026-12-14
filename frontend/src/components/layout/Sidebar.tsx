import { useEffect } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

import type { User, UserRole } from "../../api/types";
import { Avatar } from "../ui/Avatar";
import { Icon, type IconName } from "../ui/Icon";

interface NavigationItem {
  to: string;
  label: string;
  icon: IconName;
  roles?: UserRole[];
}

const navigation: NavigationItem[] = [
  { to: "/", label: "Обзор", icon: "home" },
  { to: "/courses", label: "Курсы", icon: "courses" },
  { to: "/students", label: "Ученики", icon: "students", roles: ["teacher"] },
  { to: "/lessons", label: "Занятия", icon: "calendar" },
  { to: "/assignments", label: "Задания", icon: "assignment" },
  { to: "/progress", label: "Прогресс", icon: "progress", roles: ["student"] },
  { to: "/boards", label: "Доски", icon: "board" },
];

const sectionLinks: Array<{
  match: string;
  title: string;
  items: Array<{ href: string; label: string }>;
}> = [
  {
    match: "/assignments",
    title: "На странице",
    items: [
      { href: "#active", label: "Активные" },
      { href: "#other", label: "Остальные" },
    ],
  },
  {
    match: "/lessons",
    title: "На странице",
    items: [
      { href: "#upcoming", label: "Ближайшие" },
      { href: "#history", label: "История" },
    ],
  },
  {
    match: "/progress",
    title: "Аналитика",
    items: [
      { href: "#mastery", label: "Карта тем" },
      { href: "#plan", label: "План обучения" },
      { href: "#recommendations", label: "Рекомендации" },
    ],
  },
  {
    match: "/boards",
    title: "На странице",
    items: [
      { href: "#filters", label: "Выбор ученика" },
      { href: "#boards-list", label: "Сохранённые доски" },
    ],
  },
];

function getSectionLinks(pathname: string) {
  if (pathname === "/assignments/new") {
    return {
      match: pathname,
      title: "Конструктор задания",
      items: [
        { href: "#assignment-main", label: "Основные данные" },
        { href: "#assignment-items", label: "Задания" },
      ],
    };
  }
  if (/^\/students\/[^/]+$/.test(pathname)) {
    return {
      match: pathname,
      title: "Профиль ученика",
      items: [
        { href: "#mastery", label: "Карта тем" },
        { href: "#learning-plan", label: "План обучения" },
        { href: "#materials", label: "Материалы" },
      ],
    };
  }
  if (/^\/courses\/[^/]+$/.test(pathname)) {
    return {
      match: pathname,
      title: "Курс",
      items: [
        { href: "#overview", label: "Обзор" },
        { href: "#lessons", label: "Занятия" },
        { href: "#assignments", label: "Задания" },
        { href: "#students", label: "Участники" },
        { href: "#boards", label: "Доски" },
      ],
    };
  }
  if (/^\/assignments\/[^/]+$/.test(pathname)) {
    return {
      match: pathname,
      title: "Задание",
      items: [
        { href: "#content", label: "Условия" },
        { href: "#work", label: "Работа" },
        { href: "#feedback", label: "Проверка" },
      ],
    };
  }
  if (/^\/lessons\/[^/]+$/.test(pathname)) {
    return {
      match: pathname,
      title: "Занятие",
      items: [
        { href: "#call", label: "Комната" },
        { href: "#plan", label: "План занятия" },
        { href: "#materials", label: "Материалы" },
      ],
    };
  }
  if (/^\/boards\/[^/]+$/.test(pathname)) {
    return {
      match: pathname,
      title: "Доска",
      items: [
        { href: "#workspace", label: "Рабочая область" },
        { href: "#history", label: "История версий" },
      ],
    };
  }
  return sectionLinks.find((section) => pathname.startsWith(section.match));
}

export function Sidebar({
  user,
  open,
  collapsed,
  onClose,
  onToggleCollapsed,
}: {
  user: User;
  open: boolean;
  collapsed: boolean;
  onClose: () => void;
  onToggleCollapsed: () => void;
}) {
  const location = useLocation();
  useEffect(onClose, [location.pathname]);
  const subnav = getSectionLinks(location.pathname);
  const items = navigation.filter((item) => !item.roles || item.roles.includes(user.role));

  return (
    <>
      <button
        className={`sidebar-backdrop ${open ? "is-visible" : ""}`}
        aria-label="Закрыть меню"
        onClick={onClose}
      />
      <aside className={`sidebar${open ? " is-open" : ""}${collapsed ? " is-collapsed" : ""}`}>
        <button
          type="button"
          className="sidebar__collapse"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? "Развернуть боковую панель" : "Свернуть боковую панель"}
          title={collapsed ? "Развернуть боковую панель" : "Свернуть боковую панель"}
        >
          <Icon name="chevron" size={17} />
        </button>
        <div className="sidebar__brand-row">
          <NavLink className="brand" to="/" title="Edulens">
            <span className="brand__mark">E</span>
            <span>Edulens</span>
          </NavLink>
          <button className="icon-button sidebar__close" onClick={onClose} aria-label="Закрыть меню">
            <Icon name="close" />
          </button>
        </div>

        <div className="sidebar__scroll">
          <span className="sidebar__label">Рабочее пространство</span>
          <nav className="sidebar__nav" aria-label="Основная навигация">
            {items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) => `sidebar__link ${isActive ? "is-active" : ""}`}
              >
                <Icon name={item.icon} size={19} />
                <span>{item.label}</span>
              </NavLink>
            ))}
          </nav>

          <div className={`sidebar__subnav ${subnav ? "is-visible" : ""}`}>
            {subnav ? (
              <>
                <span className="sidebar__label">{subnav.title}</span>
                <nav aria-label={subnav.title}>
                  {subnav.items.map((item) => (
                    <a key={item.href} href={item.href} className="sidebar__sublink">
                      <span />
                      {item.label}
                    </a>
                  ))}
                </nav>
              </>
            ) : null}
          </div>
        </div>

        <footer className="sidebar__footer">
          <Link className="sidebar__profile" to="/profile" title="Открыть личный кабинет">
            <Avatar name={user.full_name} src={user.avatar_url} size="small" tone="violet" />
            <div>
              <strong>{user.full_name}</strong>
              <span>{user.role === "teacher" ? "Преподаватель" : user.role === "student" ? "Ученик" : "Администратор"}</span>
            </div>
          </Link>
        </footer>
      </aside>
    </>
  );
}
