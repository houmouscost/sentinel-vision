import axios, {
  type AxiosInstance,
  type AxiosRequestConfig,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from 'axios';
import type { ApiError, AuthTokens, Paginated } from '@/types';

/**
 * API base URL. In dev, Vite proxies `/api` to the backend (see vite.config.ts).
 * In production (nginx), `/api` is reverse-proxied to the backend service.
 */
const BASE_URL = '/api';

export const ACCESS_TOKEN_KEY = 'sv_access_token';
export const REFRESH_TOKEN_KEY = 'sv_refresh_token';

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setTokens(tokens: AuthTokens): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, tokens.accessToken);
  localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refreshToken);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

/** Whether we are currently in the middle of a token refresh cycle. */
let isRefreshing = false;
let refreshPromise: Promise<string> | null = null;
/** Queue of requests waiting for the refreshed token. */
let requestQueue: Array<(token: string) => void> = [];

function flushQueue(token: string): void {
  requestQueue.forEach((cb) => cb(token));
  requestQueue = [];
}

async function refreshAccessToken(): Promise<string> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    throw new Error('No refresh token available');
  }
  const res = await axios.post<AuthTokens>(
    `${BASE_URL}/auth/refresh`,
    { refreshToken },
    { skipAuthRefresh: true } as AxiosRequestConfig,
  );
  setTokens(res.data);
  return res.data.accessToken;
}

export const api: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

/* ----------------------------- Request auth ---------------------------- */
api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = getAccessToken();
    if (token && !config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error),
);

/* ----------------------- 401 -> refresh + retry ------------------------ */
api.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error) => {
    const originalRequest = error?.config as
      | (InternalAxiosRequestConfig & {
          _retry?: boolean;
          skipAuthRefresh?: boolean;
        })
      | undefined;

    // Not a 401, or already retried, or refresh explicitly skipped.
    if (
      !error?.response ||
      error.response.status !== 401 ||
      !originalRequest ||
      originalRequest._retry ||
      originalRequest.skipAuthRefresh
    ) {
      return Promise.reject(normalizeError(error));
    }

    // If no refresh token, bail and clear session.
    if (!getRefreshToken()) {
      clearTokens();
      return Promise.reject(normalizeError(error));
    }

    originalRequest._retry = true;

    // Coalesce concurrent refresh attempts into a single promise.
    if (!isRefreshing) {
      isRefreshing = true;
      refreshPromise = refreshAccessToken()
        .finally(() => {
          isRefreshing = false;
        });
    }

    try {
      const newToken = await (refreshPromise as Promise<string>);
      flushQueue(newToken);
      originalRequest.headers!.Authorization = `Bearer ${newToken}`;
      return api(originalRequest);
    } catch (refreshError) {
      flushQueue('');
      clearTokens();
      // Surface an event so the app can redirect to login.
      window.dispatchEvent(new CustomEvent('auth:logout'));
      return Promise.reject(normalizeError(refreshError));
    }
  },
);

/* --------------------------- Error helpers ----------------------------- */
export function normalizeError(error: unknown): ApiError {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as Partial<ApiError> | undefined;
    return {
      statusCode: error.response?.status ?? 0,
      message:
        data?.message ?? error.message ?? 'An unexpected error occurred',
      code: data?.code,
      details: data?.details,
    };
  }
  if (error instanceof Error) {
    return { statusCode: 0, message: error.message };
  }
  return { statusCode: 0, message: 'An unknown error occurred' };
}

/* --------------------------- Typed helpers ----------------------------- */
export const http = {
  get: <T>(url: string, config?: AxiosRequestConfig) =>
    api.get<T>(url, config).then((r) => r.data),
  post: <T>(url: string, body?: unknown, config?: AxiosRequestConfig) =>
    api.post<T>(url, body, config).then((r) => r.data),
  put: <T>(url: string, body?: unknown, config?: AxiosRequestConfig) =>
    api.put<T>(url, body, config).then((r) => r.data),
  patch: <T>(url: string, body?: unknown, config?: AxiosRequestConfig) =>
    api.patch<T>(url, body, config).then((r) => r.data),
  delete: <T>(url: string, config?: AxiosRequestConfig) =>
    api.delete<T>(url, config).then((r) => r.data),
};

export type PaginatedResponse<T> = Paginated<T>;

declare module 'axios' {
  interface AxiosRequestConfig {
    skipAuthRefresh?: boolean;
  }
}

export default api;
