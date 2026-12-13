import { apiRequest } from "../api/client";
import type { User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Avatar } from "../components/ui/Avatar";
import { EmptyState, ErrorState, PageLoader } from "../components/ui/AsyncState";
import { Badge } from "../components/ui/Badge";
import { Card, CardBody } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { useApiQuery } from "../hooks/useApiQuery";

export function StudentsPage() {
  const { user } = useAuth();
  const query = useApiQuery(() => user?.role === "teacher" ? apiRequest<User[]>("/teachers/me/students") : Promise.resolve([]), [user?.role]);
  if (query.loading) return <PageLoader />;
  if (query.error) return <ErrorState message={query.error} onRetry={() => void query.refetch()} />;
  const students = query.data ?? [];
  return (
    <div className="page-enter">
      <PageHeader title="Ученики"/>
      <Card><CardBody>
        {students.length ? <div className="people-grid">{students.map((student, index) => (
          <Link className="person-card" to={`/students/${student.id}`} key={student.id}>
            <Avatar name={student.full_name} size="large" tone={index % 2 ? "violet" : "orange"} />
            <div><h3>{student.full_name}</h3><p>{student.email}</p></div>
            <Badge tone="success">Активен</Badge>
          </Link>
        ))}</div> : <EmptyState title="Ученики не найдены" text="Свяжите ученика с преподавателем в административном разделе." />}
      </CardBody></Card>
    </div>
  );
}
import { Link } from "react-router-dom";

