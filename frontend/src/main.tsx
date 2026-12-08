import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, HashRouter } from 'react-router';
import App from './App';
import { AuthProvider } from './auth';
import { ToastProvider } from './components/Toast';

const root = document.getElementById('root');
if (!root) throw new Error('Missing #root element');

// GitHub Pages (VITE_BASE_PATH set) can only serve real files, so a reload of /CSCI3210-FINAL/documents/12
// would come back as a 404 and log a console error. There the route lives after the '#'
// (/CSCI3210-FINAL/#/documents/12), and Pages always serves index.html. Locally Django serves every route.
const app = (
  <AuthProvider>
    <ToastProvider>
      <App />
    </ToastProvider>
  </AuthProvider>
);

createRoot(root).render(
  <StrictMode>
    {import.meta.env.VITE_BASE_PATH ? <HashRouter>{app}</HashRouter> : <BrowserRouter>{app}</BrowserRouter>}
  </StrictMode>,
);
