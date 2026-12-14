import { FormEvent, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { AuthArt } from "../components/auth/AuthArt";
import { Icon } from "../components/ui/Icon";

export function RegisterPage() {
  const { user, loading, register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirmation, setPasswordConfirmation] = useState("");
  const [role, setRole] = useState<"teacher" | "student">("teacher");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!loading && user) return <Navigate to="/" replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== passwordConfirmation) {
      setError("Пароли не совпадают");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await register({ email, full_name: fullName, password, role });
      navigate("/", { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось создать аккаунт");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="login-page">
      <AuthArt />
      <section className="login-panel">
        <form className="login-form" onSubmit={submit}>
          <div>
            <span className="eyebrow">Новый аккаунт</span>
            <h2>Регистрация в Edulens</h2>
          </div>
          {error ? <div className="form-error"><Icon name="alert" size={18} />{error}</div> : null}
          <fieldset className="auth-role-picker">
            <legend>Тип аккаунта</legend>
            <label className={role === "teacher" ? "is-selected" : ""}><input type="radio" name="role" value="teacher" checked={role === "teacher"} onChange={() => setRole("teacher")} /><span>Преподаватель</span></label>
            <label className={role === "student" ? "is-selected" : ""}><input type="radio" name="role" value="student" checked={role === "student"} onChange={() => setRole("student")} /><span>Ученик</span></label>
          </fieldset>
          <label className="field"><span>Имя и фамилия</span><input value={fullName} onChange={(event) => setFullName(event.target.value)} autoComplete="name" minLength={2} required /></label>
          <label className="field"><span>Электронная почта</span><input value={email} onChange={(event) => setEmail(event.target.value)} type="email" autoComplete="email" required /></label>
          <label className="field"><span>Пароль</span><input value={password} onChange={(event) => setPassword(event.target.value)} type="password" autoComplete="new-password" minLength={10} required /></label>
          <label className="field"><span>Повторите пароль</span><input value={passwordConfirmation} onChange={(event) => setPasswordConfirmation(event.target.value)} type="password" autoComplete="new-password" minLength={10} required /></label>
          <button className="button button--primary button--large" disabled={submitting}>{submitting ? "Создаём аккаунт…" : "Зарегистрироваться"}</button>
          <p className="auth-switch">Уже есть аккаунт? <Link to="/login">Войти</Link></p>
        </form>
      </section>
    </main>
  );
}
