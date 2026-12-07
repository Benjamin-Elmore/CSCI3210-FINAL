/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** API origin for the GitHub Pages build, e.g. https://compartment.onrender.com. Unset = same site. */
  readonly VITE_BACKEND_ORIGIN?: string;
  /** Path the app is served under on GitHub Pages, e.g. /CSCI3210-FINAL/. Unset = /. */
  readonly VITE_BASE_PATH?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
