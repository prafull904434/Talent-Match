import { HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { Spinner, ToastProvider } from "./components/ui";
import Layout from "./components/Layout";
import AuthPage from "./pages/AuthPage";
import CandidateHome from "./pages/candidate/CandidateHome";
import Recommendations from "./pages/candidate/Recommendations";
import SkillGap from "./pages/candidate/SkillGap";
import CompareCompanies from "./pages/candidate/CompareCompanies";
import CompanyHome from "./pages/company/CompanyHome";
import JobsPage from "./pages/company/JobsPage";
import Shortlist from "./pages/company/Shortlist";
import TalentPool from "./pages/company/TalentPool";
import AuditLog from "./pages/company/AuditLog";
import ChatPage from "./pages/ChatPage";
import InsightsPage from "./pages/InsightsPage";
import BrowseJobs from "./pages/BrowseJobs";

function Protected({ role, children }) {
  const { user, ready } = useAuth();
  if (!ready) return <Spinner label="Loading…" />;
  if (!user) return <Navigate to="/login" replace />;
  if (role && user.role !== role) return <Navigate to="/" replace />;
  return <Layout>{children}</Layout>;
}

function Home() {
  const { user, ready } = useAuth();
  if (!ready) return <Spinner label="Loading…" />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={user.role === "company" ? "/company" : "/candidate"} replace />;
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <HashRouter>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/login" element={<AuthPage mode="login" />} />
            <Route path="/register" element={<AuthPage mode="register" />} />

            <Route path="/candidate" element={<Protected role="candidate"><CandidateHome /></Protected>} />
            <Route path="/candidate/matches" element={<Protected role="candidate"><Recommendations /></Protected>} />
            <Route path="/candidate/skill-gap" element={<Protected role="candidate"><SkillGap /></Protected>} />
            <Route path="/candidate/compare" element={<Protected role="candidate"><CompareCompanies /></Protected>} />

            <Route path="/company" element={<Protected role="company"><CompanyHome /></Protected>} />
            <Route path="/company/jobs" element={<Protected role="company"><JobsPage /></Protected>} />
            <Route path="/company/jobs/:jobId" element={<Protected role="company"><Shortlist /></Protected>} />
            <Route path="/company/talent" element={<Protected role="company"><TalentPool /></Protected>} />
            <Route path="/company/audit" element={<Protected role="company"><AuditLog /></Protected>} />

            <Route path="/jobs" element={<Protected><BrowseJobs /></Protected>} />
            <Route path="/chat" element={<Protected><ChatPage /></Protected>} />
            <Route path="/insights" element={<Protected><InsightsPage /></Protected>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </HashRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
