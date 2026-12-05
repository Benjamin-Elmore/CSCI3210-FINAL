import { Route, Routes } from 'react-router';
import Layout from './components/Layout';
import RequireAuth from './components/RequireAuth';
import Audit from './pages/Audit';
import StatsPage from './pages/Stats';
import DocumentForm from './pages/DocumentForm';
import DocumentPage from './pages/DocumentPage';
import FilePage from './pages/FilePage';
import History from './pages/History';
import Library from './pages/Library';
import Login from './pages/Login';
import NotFound from './pages/NotFound';
import Profile from './pages/Profile';
import ReadIns from './pages/ReadIns';
import Register from './pages/Register';
import Users from './pages/Users';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<RequireAuth><Library /></RequireAuth>} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route path="profile" element={<RequireAuth><Profile /></RequireAuth>} />
        <Route path="documents/new" element={<RequireAuth><DocumentForm key="new" /></RequireAuth>} />
        <Route path="documents/:id" element={<RequireAuth><DocumentPage /></RequireAuth>} />
        <Route path="documents/:id/edit" element={<RequireAuth><DocumentForm /></RequireAuth>} />
        <Route path="documents/:id/files/:fileId" element={<RequireAuth><FilePage /></RequireAuth>} />
        <Route path="documents/:id/revisions" element={<RequireAuth><History /></RequireAuth>} />
        <Route path="documents/:id/revisions/:number" element={<RequireAuth><History /></RequireAuth>} />
        <Route path="read-ins" element={<RequireAuth roles={['lead', 'security_officer']}><ReadIns /></RequireAuth>} />
        <Route path="admin/users" element={<RequireAuth roles={['security_officer']}><Users /></RequireAuth>} />
        <Route path="admin/stats" element={<RequireAuth roles={['security_officer']} metrics><StatsPage /></RequireAuth>} />
        <Route path="admin/audit" element={<RequireAuth roles={['security_officer']} metrics><Audit /></RequireAuth>} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
