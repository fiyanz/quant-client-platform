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
import { Settings } from './pages/Settings';

const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  const token = localStorage.getItem('token');
  if (!token || token === 'undefined' || token === 'null' || token.trim() === '') {
    localStorage.removeItem('token');
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};


function App() {
  return (
    <Router>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<ProtectedRoute><Layout /></ProtectedRoute>}>
          <Route index element={<Dashboard />} />
          <Route path="clients" element={<Clients />} />
          <Route path="accounts" element={<Accounts />} />
          <Route path="licenses" element={<Licenses />} />
          <Route path="releases" element={<Releases />} />
          <Route path="logs" element={<ValidationLogs />} />
          <Route path="audit-logs" element={<AuditLogs />} />
          <Route path="settings" element={<Settings />} />
        </Route>
      </Routes>
    </Router>
  );
}

export default App;
