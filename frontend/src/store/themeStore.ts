import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type ThemeMode = 'light' | 'dark' | 'system';

interface ThemeState {
  mode: ThemeMode;
  resolved: 'light' | 'dark';
  setMode: (mode: ThemeMode) => void;
  toggle: () => void;
  /** Read persisted mode + system preference and apply class to <html>. */
  init: () => void;
}

const prefersDark = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-color-scheme: dark)').matches;

const applyTheme = (resolved: 'light' | 'dark') => {
  const root = document.documentElement;
  root.classList.toggle('dark', resolved === 'dark');
  root.style.colorScheme = resolved;
};

let mediaQuery: MediaQueryList | null = null;

export const useThemeStore = create<ThemeState>()(
  persist(
    (set, get) => ({
      mode: 'dark',
      resolved: 'dark',

      setMode: (mode) => {
        const resolved: 'light' | 'dark' =
          mode === 'system' ? (prefersDark() ? 'dark' : 'light') : mode;
        applyTheme(resolved);
        set({ mode, resolved });
      },

      toggle: () => {
        const next = get().resolved === 'dark' ? 'light' : 'dark';
        applyTheme(next);
        set({ mode: next, resolved: next });
      },

      init: () => {
        const { mode } = get();
        const resolved: 'light' | 'dark' =
          mode === 'system' ? (prefersDark() ? 'dark' : 'light') : mode;
        applyTheme(resolved);
        set({ resolved });

        if (mediaQuery) mediaQuery.removeEventListener('change', handleSystem);
        mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
        mediaQuery.addEventListener('change', handleSystem);
      },
    }),
    {
      name: 'sv-theme',
      partialize: (state) => ({ mode: state.mode }),
    },
  ),
);

function handleSystem() {
  const { mode, setMode } = useThemeStore.getState();
  if (mode === 'system') setMode('system');
}
