/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_AURA_USE_REAL_BACKEND?: string;
  readonly VITE_AURA_USE_MOCK?: string;
  readonly VITE_AURA_BACKEND_URL?: string;
  readonly VITE_SENTRY_DSN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
