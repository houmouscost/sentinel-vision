import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import App from './App';
import { useThemeStore } from './store/themeStore';
import { wsClient } from './lib/ws';
import './index.css';

// Initialise theme before first paint to avoid FOUC.
useThemeStore.getState().init();
// If a session already exists, open the realtime socket.
if (localStorage.getItem('sv_access_token')) {
  wsClient.configure({ getToken: () => localStorage.getItem('sv_access_token') });
  wsClient.connect();
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
