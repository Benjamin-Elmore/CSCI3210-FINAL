import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Two builds from one source:
// - default: served by Django under /static/ (python run.py; committed in backend/frontend_dist);
// - GitHub Pages: VITE_BASE_PATH=/CSCI3210-FINAL/ and VITE_BACKEND_ORIGIN=https://<api>.onrender.com.
const BASE_PATH = process.env.VITE_BASE_PATH;
const BACKEND_ORIGIN = (process.env.VITE_BACKEND_ORIGIN ?? '').replace(/\/$/, '');
const UMAMI_ID = process.env.VITE_UMAMI_WEBSITE_ID ?? '';
const UMAMI_SCRIPT = 'https://cloud.umami.is/script.js';

// GitHub Pages can't send headers, so the Pages build carries its Content Security Policy in a <meta> tag
// (Django sends the header for the default build). No default-src/object-src: Chrome's PDF viewer, framed
// from the API host, won't run under them. Scripts and styles stay limited to this site (+ Umami).
function pagesHead() {
  return {
    name: 'pages-head',
    transformIndexHtml(html) {
      if (!BACKEND_ORIGIN) return html;
      const umamiOrigin = UMAMI_ID ? new URL(UMAMI_SCRIPT).origin : '';
      const csp = [
        `script-src 'self' ${umamiOrigin}`.trim(),
        "style-src 'self'",
        "font-src 'self'",
        `img-src 'self' data: ${BACKEND_ORIGIN}`,
        `connect-src 'self' ${BACKEND_ORIGIN} ${umamiOrigin}`.trim(),
        `frame-src ${BACKEND_ORIGIN}`,
        "base-uri 'self'",
        "form-action 'self'",
      ].join('; ');
      // A <meta> policy only covers what comes after it, so it goes right after <meta charset>.
      let out = html.replace(
        '<meta charset="utf-8">',
        `<meta charset="utf-8">\n  <meta http-equiv="Content-Security-Policy" content="${csp}">`,
      );
      if (UMAMI_ID) {
        out = out.replace('</head>', `  <script defer src="${UMAMI_SCRIPT}" data-website-id="${UMAMI_ID}"></script>\n</head>`);
      }
      return out;
    },
  };
}

export default defineConfig(({ command }) => ({
  base: command === 'build' ? (BASE_PATH ?? '/static/') : '/',
  plugins: [react(), pagesHead()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: {
    outDir: process.env.BUILD_OUT_DIR || '../backend/frontend_dist',
    emptyOutDir: true,
    sourcemap: false,
    modulePreload: { polyfill: false },
    assetsInlineLimit: 0,
    rollupOptions: {
      output: {
        entryFileNames: 'assets/app-[hash].js',
        chunkFileNames: 'assets/app-[hash].js',
        assetFileNames: 'assets/[name]-[hash][extname]',
      },
    },
  },
}));
