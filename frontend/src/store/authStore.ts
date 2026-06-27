import { create } from 'zustand';
import { persist } from 'zustand/middleware';

import type { User } from '@/types';

interface AuthState {
  user: User | null;
  token: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  /** Hydrate session from a login/refresh response. */
  setAuth: (payload: { user: User; token: string; refreshToken: string }) => void;
  /** Update only the user object (e.g. after profile edits). */
  setUser: (user: User) => void;
  /** Update tokens only. */
  setTokens: (token: string, refreshToken: string) => void;
  /** Tear down the local session. */
  logout: () => void;
  /** Check a coarse role gate. */
  hasRole: (roles: User['role'] | User['role'][]) => boolean;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      token: null,
      refreshToken: null,
      isAuthenticated: false,

      setAuth: ({ user, token, refreshToken }) =>
        set({ user, token, refreshToken, isAuthenticated: true }),

      setUser: (user) => set({ user }),

      setTokens: (token, refreshToken) => set({ token, refreshToken }),

      logout: () =>
        set({
          user: null,
          token: null,
          refreshToken: null,
          isAuthenticated: false,
        }),

      hasRole: (roles) => {
        const role = get().user?.role;
        if (!role) return false;
        return Array.isArray(roles) ? roles.includes(role) : roles === role;
      },
    }),
    {
      name: 'sv-auth',
      // Only persist the non-sensitive bits needed to restore the UI shell;
      // the access token lives in localStorage via the api module and is the
      // source of truth for gating.
      partialize: (state) => ({
        user: state.user,
        token: state.token,
        refreshToken: state.refreshToken,
        isAuthenticated: state.isAuthenticated,
      }),
    },
  ),
);
