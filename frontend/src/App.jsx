import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import ComparePage from "./pages/Compare.jsx";
import DatasetAnalysisPage from "./pages/DatasetAnalysis.jsx";
import DatasetsPage from "./pages/Datasets.jsx";
import DeploymentsPage from "./pages/Deployments.jsx";
import DriftPage from "./pages/Drift.jsx";
import ExperimentsPage from "./pages/Experiments.jsx";
import IncidentsPage from "./pages/Incidents.jsx";
import LoginPage from "./pages/Login.jsx";
import ModelDetailPage from "./pages/ModelDetail.jsx";
import MonitoringPage from "./pages/Monitoring.jsx";
import OverviewPage from "./pages/Overview.jsx";
import RegisterPage from "./pages/Register.jsx";
import RegistryPage from "./pages/Registry.jsx";
import ReportsPage from "./pages/Reports.jsx";
import RetrainingPage from "./pages/Retraining.jsx";
import SettingsPage from "./pages/Settings.jsx";
import TrainingPage from "./pages/Training.jsx";

function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="grid min-h-screen place-items-center">
        <div className="flex items-center gap-3 text-sm text-slate-400">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/20 border-t-accent-cyan" />
          Restoring session…
        </div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

export default function App() {
  const { user } = useAuth();

  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route path="/register" element={user ? <Navigate to="/" replace /> : <RegisterPage />} />

      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<OverviewPage />} />
        <Route path="/datasets" element={<DatasetsPage />} />
        <Route path="/datasets/:id" element={<DatasetAnalysisPage />} />
        <Route path="/training" element={<TrainingPage />} />
        <Route path="/experiments" element={<ExperimentsPage />} />
        <Route path="/registry" element={<RegistryPage />} />
        <Route path="/registry/:id" element={<ModelDetailPage />} />
        <Route path="/deployments" element={<DeploymentsPage />} />
        <Route path="/monitoring" element={<MonitoringPage />} />
        <Route path="/drift" element={<DriftPage />} />
        <Route path="/incidents" element={<IncidentsPage />} />
        <Route path="/retraining" element={<RetrainingPage />} />
        <Route path="/compare" element={<ComparePage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
