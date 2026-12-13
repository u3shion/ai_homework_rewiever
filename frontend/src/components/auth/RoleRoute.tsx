import type { ReactElement } from "react";

import type { UserRole } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { AccessDeniedPage } from "../../pages/AccessDeniedPage";
import { PageLoader } from "../ui/AsyncState";

export function RoleRoute({ roles, children }: { roles: UserRole[]; children: ReactElement }) {
  const { user, loading } = useAuth();
  if (loading) return <PageLoader />;
  if (!user || !roles.includes(user.role)) return <AccessDeniedPage />;
  return children;
}
