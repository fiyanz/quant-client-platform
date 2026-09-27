import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { Layout } from './components/Layout';
import { Login } from './pages/Login';
import { Dashboard } from './pages/Dashboard';
import { Clients } from './pages/Clients';
import { Accounts } from './pages/Accounts';
import { Licenses } from './pages/Licenses';
import { Releases } from './pages/Releases';
import { ValidationLogs } from './pages/ValidationLogs';
import { AuditLogs } from './pages/AuditLogs';
import { ActionHistory } from './pages/ActionHistory';
import { Settings } from './pages/Settings';
import { ErrorBoundary } from './components/ErrorBoundary';
import { clearToken, isAuthenticated } from './api/client';

const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  if (!isAuthenticated()) {
    clearToken();
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

// A per-section boundary so a crash in one panel leaves the rest of the console
// usable, instead of blanking the whole app.
const SectionBoundary = ({ children }: { children: React.ReactNode }) => (
  <ErrorBoundary label="Halaman ini gagal ditampilkan">
    {children}
  </ErrorBoundary>
);

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<ProtectedRoute><Layout /></ProtectedRoute>}>
          <Route index element={<SectionBoundary><Dashboard /></SectionBoundary>} />
          <Route path="clients" element={<SectionBoundary><Clients /></SectionBoundary>} />
          <Route path="accounts" element={<SectionBoundary><Accounts /></SectionBoundary>} />
          <Route path="licenses" element={<SectionBoundary><Licenses /></SectionBoundary>} />
          <Route path="releases" element={<SectionBoundary><Releases /></SectionBoundary>} />
          <Route path="logs" element={<SectionBoundary><ValidationLogs /></SectionBoundary>} />
          <Route path="audit-logs" element={<SectionBoundary><AuditLogs /></SectionBoundary>} />
          <Route
            path="riwayat-tindakan"
            element={<SectionBoundary><ActionHistory /></SectionBoundary>}
          />
          <Route path="settings" element={<SectionBoundary><Settings /></SectionBoundary>} />
        </Route>
      </Routes>
    </Router>
  );
}

export default App;
