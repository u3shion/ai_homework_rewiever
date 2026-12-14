import { useLocation, useNavigate } from "react-router-dom";

export function BackButton({ fallback, label = "Назад" }: { fallback: string; label?: string }) {
  const location = useLocation();
  const navigate = useNavigate();

  const goBack = () => {
    if (location.key !== "default") {
      navigate(-1);
      return;
    }
    navigate(fallback, { replace: true });
  };

  return <button type="button" className="back-link" onClick={goBack}>← {label}</button>;
}
