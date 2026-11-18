import * as Sentry from '@sentry/react';
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './app/App';
import './design-system/tokens.css';

Sentry.init({
  dsn: import.meta.env.VITE_SENTRY_DSN || 'https://f17220b230fc795ad4371b40510a0ecf@o4512454006931456.ingest.us.sentry.io/4512454145867776',
  integrations: [
    Sentry.browserTracingIntegration(),
    Sentry.replayIntegration(),
  ],
  tracesSampleRate: 1.0,
  replaysSessionSampleRate: 0.1,
  replaysOnErrorSampleRate: 1.0,
  environment: import.meta.env.MODE || 'development',
  release: 'aura-frontend@0.1.0',
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
