import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import App from './App';
import { AuthProvider } from './auth';
import { ToastProvider } from './components/Toast';

const root = document.getElementById('root');
if (!root) throw new Error('Missing #root element');

createRoot(root).render(
  <StrictMode>
    {/* On GitHub Pages the app lives under /CSCI3210-FINAL/; locally it is at the site root. */}
    <BrowserRouter basename={import.meta.env.VITE_BASE_PATH ?? '/'}>
      <AuthProvider>
        <ToastProvider>
          <App />
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
