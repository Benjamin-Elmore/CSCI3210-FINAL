import { Route, Routes } from 'react-router';
import Layout from './components/Layout';
import Library from './pages/Library';
import NotFound from './pages/NotFound';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Library />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
