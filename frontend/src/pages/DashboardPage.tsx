import { useAuth } from "../auth/AuthContext";
import { StudentDashboardPage } from "./dashboard/StudentDashboardPage";
import { TeacherDashboardPage } from "./dashboard/TeacherDashboardPage";

export function DashboardPage() {
  const { user } = useAuth();
  if (user?.role === "student") {
    return <StudentDashboardPage />;
  }
  if (user?.role === "teacher") {
    return <TeacherDashboardPage />;
  }
  return (
    <div className="page-state">
      <strong>Кабинет администратора пока не входит в frontend MVP</strong>
      <p>Для управления пользователями используйте Swagger.</p>
    </div>
  );
}
