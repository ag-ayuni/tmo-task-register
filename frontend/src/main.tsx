import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';

import { ApiError } from './api/client';
import App from './App';
import { AuthProvider } from './auth/AuthContext';
import { ConfirmProvider } from './components/Confirm';
import { DrillProvider } from './components/Drill';
import { reasonOf, toast, type Message } from './components/Toasts';
import { WorkGroupScopeProvider } from './components/WorkGroupScope';
// Self-hosted type (the Content-Security-Policy allows fonts from this site only): Archivo with its width
// axis for titles and figures, IBM Plex Sans for text, IBM Plex Mono for codes.
import '@fontsource-variable/archivo/wdth.css';
import '@fontsource/ibm-plex-sans/latin-400.css';
import '@fontsource/ibm-plex-sans/latin-500.css';
import '@fontsource/ibm-plex-sans/latin-600.css';
import '@fontsource/ibm-plex-sans/latin-700.css';
import '@fontsource/ibm-plex-mono/latin-400.css';
import '@fontsource/ibm-plex-mono/latin-500.css';
import './styles.css';
import { watchErrors } from './lib/reportError';
import { applyTheme, storedTheme } from './lib/theme';

applyTheme(storedTheme());
watchErrors();

const queryClient = new QueryClient({
  // 1.54: a page that cannot load its data says so once. Quiet for a refresh in the background (the page
  // keeps what it shows), and for an ended session (the sign-in page explains it).
  queryCache: new QueryCache({
    onError: (error, query) => {
      if (query.state.data !== undefined || query.meta?.silent) return;
      if (error instanceof ApiError && (error.code === 'not_authenticated' || error.code === 'password_change_required')) return;
      toast.error(reasonOf(error), 'This page could not load everything');
    },
  }),
  // Every successful change confirms itself with a short toast; its text comes from the mutation's meta.
  mutationCache: new MutationCache({
    onSuccess: (data, vars, _ctx, mutation) => {
      const meta = mutation.meta?.toast;
      // A function builds the text from the answer and what was sent (for example the task an approval
      // created, 1.50, or which status a task moved to, 1.52).
      const message = typeof meta === 'function' ? (meta as (d: unknown, v: unknown) => Message)(data, vars) : (meta as Message | undefined);
      if (message) toast.show(message);
    },
    // 1.52: every failed action says so in a toast too, with the server's reason (the form keeps its inline
    // message). A mutation with meta.silent shows nothing (background work, such as marking notices seen).
    onError: (error, vars, _ctx, mutation) => {
      if (mutation.meta?.silent) return;
      const title = mutation.meta?.errorTitle;
      const heading = typeof title === 'function' ? (title as (v: unknown) => string)(vars) : title;
      toast.error(reasonOf(error), typeof heading === 'string' ? heading : 'Not done');
    },
  }),
  defaultOptions: {
    queries: {
      // Retry network and server errors once; a "not found" or "not allowed" answer will not change on retry.
      retry: (failures, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failures < 1,
      refetchOnWindowFocus: false,
      // Data stays fresh for half a minute, so going back to a page shows it at once instead of a spinner.
      staleTime: 30_000,
    },
  },
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <WorkGroupScopeProvider>
            <ConfirmProvider>
              <DrillProvider>
                <App />
              </DrillProvider>
            </ConfirmProvider>
          </WorkGroupScopeProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
