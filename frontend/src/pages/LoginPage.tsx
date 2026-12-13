import { FormEvent, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { Icon } from "../components/ui/Icon";

export function LoginPage() {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("demo.teacher@example.com");
  const [password, setPassword] = useState("Demo12345!");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!loading && user) {
    return <Navigate to="/" replace />;
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(email, password);
      navigate("/", { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось войти");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="login-page">
      <section className="login-art">
        <div className="login-art__brand"><span>E</span>Edulens</div>
        <div className="login-art__content">
          <span className="eyebrow eyebrow--inverse">Обучение, которое видно</span>
          <h1>Понимайте прогресс ученика после каждого занятия.</h1>
          <p>Записи, домашние работы, карта знаний и персональный план — в одном спокойном рабочем пространстве.</p>
          <div className="login-art__signal">
            <div><strong>72%</strong><span>усвоение темы</span></div>
            <div className="mini-chart"><i /><i /><i /><i /><i /></div>
          </div>
        </div>
        <p className="login-art__caption">Локальная AI-аналитика · данные остаются под вашим контролем</p>
      </section>
      <section className="login-panel">
        <form className="login-form" onSubmit={submit}>
          <div>
            <span className="eyebrow">Добро пожаловать</span>
            <h2>Вход в Edulens</h2>
            <p>Используйте аккаунт преподавателя или ученика.</p>
          </div>
          {error ? <div className="form-error"><Icon name="alert" size={18} />{error}</div> : null}
          <label className="field">
            <span>Электронная почта</span>
            <input value={email} onChange={(event) => setEmail(event.target.value)} type="email" autoComplete="email" required />
          </label>
          <label className="field">
            <span>Пароль</span>
            <input value={password} onChange={(event) => setPassword(event.target.value)} type="password" autoComplete="current-password" required />
          </label>
          <button className="button button--primary button--large" disabled={submitting}>
            {submitting ? "Входим…" : "Войти"}
          </button>
          <div className="demo-switcher">
            <span>Демо-вход:</span>
            <button type="button" onClick={() => setEmail("demo.teacher@example.com")}>Преподаватель</button>
            <button type="button" onClick={() => setEmail("demo.student@example.com")}>Ученик</button>
          </div>
        </form>
      </section>
    </main>
  );
}
