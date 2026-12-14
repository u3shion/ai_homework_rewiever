import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { PageLoader } from "../components/ui/AsyncState";

export function LogoutPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    void logout()
      .catch(() => undefined)
      .finally(() => navigate("/login", { replace: true }));
  }, []);

  return <PageLoader />;
}
