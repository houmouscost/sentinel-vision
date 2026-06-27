import { useCallback } from 'react';

import { http, normalizeError, setTokens, clearTokens } from '@/lib/api';
import { useAuthStore } from '@/store/authStore';
import type { ApiError, AuthTokens, LoginCredentials, User } from '@/types';

interface LoginResponse {
  user: User;
  tokens: AuthTokens;
}

/**
 * Wraps the auth store with API calls. Components should use this hook rather
 * than calling the store directly so that token persistence + UI state stay in
 * sync.
 */
export function useAuth() {
  const { user, isAuthenticated, hasRole, setAuth, logout } = useAuthStore();

  const login = useCallback(
    async (credentials: LoginCredentials) => {
      try {
        const res = await http.post<LoginResponse>('/auth/login', credentials);
        setTokens(res.tokens);
        setAuth({
          user: res.user,
          token: res.tokens.accessToken,
          refreshToken: res.tokens.refreshToken,
        });
        return res.user;
      } catch (err) {
        throw normalizeError(err as Error) as ApiError;
      }
    },
    [setAuth],
  );

  const signOut = useCallback(async () => {
    try {
      await http.post('/auth/logout').catch(() => undefined);
    } finally {
      clearTokens();
      logout();
    }
  }, [logout]);

  const refreshProfile = useCallback(async () => {
    const me = await http.get<User>('/auth/me');
    useAuthStore.getState().setUser(me);
    return me;
  }, []);

  return {
    user,
    isAuthenticated,
    role: user?.role ?? null,
    hasRole,
    login,
    signOut,
    logout,
    refreshProfile,
  };
}

export default useAuth;
