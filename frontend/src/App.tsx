import { BrowserRouter, Route, Routes } from "react-router-dom";

import { AuthProvider } from "./auth/AuthContext";
import { AppShell } from "./components/layout/AppShell";
import { RoleRoute } from "./components/auth/RoleRoute";
import { ScrollPositionManager } from "./components/routing/ScrollPositionManager";
import { AssignmentsPage } from "./pages/AssignmentsPage";
import { AssignmentDetailsPage } from "./pages/AssignmentDetailsPage";
import { CreateAssignmentPage } from "./pages/CreateAssignmentPage";
import { BoardEditorPage } from "./pages/BoardEditorPage";
import { BoardsPage } from "./pages/BoardsPage";
import { CoursesPage } from "./pages/CoursesPage";
import { CourseDetailsPage } from "./pages/CourseDetailsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LessonsPage } from "./pages/LessonsPage";
import { LessonDetailsPage } from "./pages/LessonDetailsPage";
import { LoginPage } from "./pages/LoginPage";
import { LogoutPage } from "./pages/LogoutPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { ProgressPage } from "./pages/ProgressPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RegisterPage } from "./pages/RegisterPage";
import { StudentsPage } from "./pages/StudentsPage";
import { StudentDetailsPage } from "./pages/StudentDetailsPage";

export default function App() {
  return (
    <BrowserRouter>
      <ScrollPositionManager />
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/logout" element={<LogoutPage />} />
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="courses" element={<CoursesPage />} />
            <Route path="courses/:courseId" element={<CourseDetailsPage />} />
            <Route path="students" element={<RoleRoute roles={["teacher"]}><StudentsPage /></RoleRoute>} />
            <Route path="students/:studentId" element={<RoleRoute roles={["teacher"]}><StudentDetailsPage /></RoleRoute>} />
            <Route path="lessons" element={<LessonsPage />} />
            <Route path="lessons/:lessonId" element={<LessonDetailsPage />} />
            <Route path="assignments" element={<AssignmentsPage />} />
            <Route path="assignments/new" element={<RoleRoute roles={["teacher"]}><CreateAssignmentPage /></RoleRoute>} />
            <Route path="assignments/:assignmentId" element={<AssignmentDetailsPage />} />
            <Route path="progress" element={<RoleRoute roles={["student"]}><ProgressPage /></RoleRoute>} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="boards" element={<BoardsPage />} />
            <Route path="boards/:boardId" element={<BoardEditorPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
