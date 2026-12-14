import { ChangeEvent, FormEvent, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, apiRequest } from "../api/client";
import type { User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { Toast, type ToastNotice } from "../components/ui/Toast";

function splitName(fullName: string): [string, string] {
  const [firstName = "", ...rest] = fullName.trim().split(/\s+/);
  return [firstName, rest.join(" ")];
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409) return "Эта электронная почта уже используется.";
    if (error.status === 400 && error.message.includes("Current password")) {
      return "Текущий пароль указан неверно.";
    }
    return error.message;
  }
  return "Не удалось сохранить изменения. Попробуйте ещё раз.";
}

export function ProfilePage() {
  const { user, logout, setCurrentUser } = useAuth();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const initialName = useMemo(() => splitName(user?.full_name ?? ""), [user?.full_name]);
  const [firstName, setFirstName] = useState(initialName[0]);
  const [lastName, setLastName] = useState(initialName[1]);
  const [email, setEmail] = useState(user?.email ?? "");
  const [profileSaving, setProfileSaving] = useState(false);
  const [avatarSaving, setAvatarSaving] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordConfirmation, setPasswordConfirmation] = useState("");
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  if (!user) return null;

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    const fullName = `${firstName.trim()} ${lastName.trim()}`.trim();
    setProfileSaving(true);
    try {
      const updated = await apiRequest<User>("/users/me", {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName, email }),
      });
      setCurrentUser(updated);
      setToast({ id: Date.now(), tone: "success", message: "Данные профиля сохранены" });
    } catch (error) {
      setToast({ id: Date.now(), tone: "error", message: errorMessage(error) });
    } finally {
      setProfileSaving(false);
    }
  }

  async function changeAvatar(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!(["image/jpeg", "image/png", "image/webp"].includes(file.type))) {
      setToast({ id: Date.now(), tone: "error", message: "Выберите изображение JPG, PNG или WebP" });
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setToast({ id: Date.now(), tone: "error", message: "Размер изображения не должен превышать 5 МБ" });
      return;
    }
    const data = new FormData();
    data.append("file", file);
    setAvatarSaving(true);
    try {
      const updated = await apiRequest<User>("/users/me/avatar", {
        method: "POST",
        body: data,
      });
      setCurrentUser(updated);
      setToast({ id: Date.now(), tone: "success", message: "Аватар обновлён" });
    } catch (error) {
      setToast({ id: Date.now(), tone: "error", message: errorMessage(error) });
    } finally {
      setAvatarSaving(false);
    }
  }

  async function removeAvatar() {
    setAvatarSaving(true);
    try {
      await apiRequest("/users/me/avatar", { method: "DELETE" });
      setCurrentUser({ ...user!, avatar_url: null });
      setToast({ id: Date.now(), tone: "success", message: "Аватар удалён" });
    } catch (error) {
      setToast({ id: Date.now(), tone: "error", message: errorMessage(error) });
    } finally {
      setAvatarSaving(false);
    }
  }

  async function changePassword(event: FormEvent) {
    event.preventDefault();
    if (newPassword !== passwordConfirmation) {
      setToast({ id: Date.now(), tone: "error", message: "Новые пароли не совпадают" });
      return;
    }
    setPasswordSaving(true);
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentUser(null);
      navigate("/login", { replace: true });
    } catch (error) {
      setToast({ id: Date.now(), tone: "error", message: errorMessage(error) });
    } finally {
      setPasswordSaving(false);
    }
  }

  async function signOut() {
    setLoggingOut(true);
    try {
      await logout();
      navigate("/login", { replace: true });
    } finally {
      setLoggingOut(false);
    }
  }

  const roleLabel = user.role === "teacher" ? "Преподаватель" : user.role === "student" ? "Ученик" : "Администратор";

  return (
    <div className="page-enter profile-page">
      <Toast notice={toast} onClose={() => setToast(null)} />
      <header className="page-header">
        <div className="page-header__copy"><h1>Личный кабинет</h1></div>
      </header>

      <div className="profile-layout">
        <section className="card profile-card">
          <div className="profile-avatar-row">
            <Avatar name={user.full_name} src={user.avatar_url} size="large" tone="violet" />
            <div className="profile-avatar-copy">
              <strong>{user.full_name}</strong>
              <span>{roleLabel}</span>
              <small>JPG, PNG или WebP, до 5 МБ</small>
            </div>
            <div className="profile-avatar-actions">
              <input ref={fileInputRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={changeAvatar} />
              <button className="button button--secondary" type="button" disabled={avatarSaving} onClick={() => fileInputRef.current?.click()}>
                <Icon name="camera" size={18} /> {avatarSaving ? "Загружаем…" : "Сменить аватар"}
              </button>
              {user.avatar_url ? <button className="button button--ghost" type="button" disabled={avatarSaving} onClick={() => void removeAvatar()}>Удалить</button> : null}
            </div>
          </div>

          <form className="profile-form" onSubmit={saveProfile}>
            <label className="field"><span>Имя</span><input value={firstName} onChange={(event) => setFirstName(event.target.value)} autoComplete="given-name" required /></label>
            <label className="field"><span>Фамилия</span><input value={lastName} onChange={(event) => setLastName(event.target.value)} autoComplete="family-name" required /></label>
            <label className="field profile-form__wide"><span>Электронная почта</span><input value={email} onChange={(event) => setEmail(event.target.value)} type="email" autoComplete="email" required /></label>
            <div className="profile-form__footer">
              <button className="button button--primary" disabled={profileSaving}>{profileSaving ? "Сохраняем…" : "Сохранить"}</button>
            </div>
          </form>
        </section>

        <div className="profile-side">
          <section className="card profile-security-card">
            <header><h2>Смена пароля</h2><p>После смены пароля потребуется войти заново.</p></header>
            <form onSubmit={changePassword}>
              <label className="field"><span>Текущий пароль</span><input value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} type="password" autoComplete="current-password" required /></label>
              <label className="field"><span>Новый пароль</span><input value={newPassword} onChange={(event) => setNewPassword(event.target.value)} type="password" autoComplete="new-password" minLength={10} required /></label>
              <label className="field"><span>Повторите новый пароль</span><input value={passwordConfirmation} onChange={(event) => setPasswordConfirmation(event.target.value)} type="password" autoComplete="new-password" minLength={10} required /></label>
              <button className="button button--secondary" disabled={passwordSaving}>{passwordSaving ? "Меняем…" : "Изменить пароль"}</button>
            </form>
          </section>

          <section className="card profile-logout-card">
            <div><h2>Выход из аккаунта</h2><p>Вы вернётесь на страницу входа.</p></div>
            <button className="button button--danger" type="button" disabled={loggingOut} onClick={() => void signOut()}>
              <Icon name="logout" size={18} /> {loggingOut ? "Выходим…" : "Выйти"}
            </button>
          </section>
        </div>
      </div>
    </div>
  );
}
