import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

import type { ApiErrorPayload, TokenResponse } from '@/types/api';
import { getCookie } from '@/utils/cookies';

const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1';
const SAFE_METHODS = new Set(['get', 'head', 'options']);

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, '');

export const API_ORIGIN = API_BASE_URL.replace(/\/api\/v1$/, '');

const CSRF_COOKIE_NAME = import.meta.env.VITE_CSRF_COOKIE_NAME || 'civicsense_csrf';
const CSRF_HEADER_NAME = import.meta.env.VITE_CSRF_HEADER_NAME || 'X-CSRF-Token';

/** Resolve a safe backend image path or http(s) URL; reject unsafe schemes. */
export function resolveMediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (trimmed.startsWith('https://') || trimmed.startsWith('http://')) {
    return trimmed;
  }
  if (trimmed.startsWith('/api/v1/uploads/images/')) {
    return `${API_ORIGIN}${trimmed}`;
  }
  return null;
}

/**
 * Short-lived access JWT kept strictly in memory (never stored in localStorage).
 */
let inMemoryAccessToken: string | null = null;
let onSessionRefreshed: ((payload: TokenResponse) => void) | null = null;
let onSessionExpired: (() => void) | null = null;
let refreshPromise: Promise<string | null> | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function registerAuthCallbacks(callbacks: {
  onRefreshed: (payload: TokenResponse) => void;
  onExpired: () => void;
}): void {
  onSessionRefreshed = callbacks.onRefreshed;
  onSessionExpired = callbacks.onExpired;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;

  constructor(message: string, status: number, code = 'API_ERROR', details?: unknown) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 15_000,
  headers: {
    Accept: 'application/json',
  },
});

function attachHeaders(config: InternalAxiosRequestConfig): InternalAxiosRequestConfig {
  if (inMemoryAccessToken) {
    config.headers.set('Authorization', `Bearer ${inMemoryAccessToken}`);
  }
  const method = (config.method || 'get').toLowerCase();
  if (!SAFE_METHODS.has(method)) {
    const csrfToken = getCookie(CSRF_COOKIE_NAME);
    if (csrfToken) {
      config.headers.set(CSRF_HEADER_NAME, csrfToken);
    }
  }
  return config;
}

apiClient.interceptors.request.use(attachHeaders);

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

/**
 * Single-flight refresh using the HttpOnly refresh cookie + double-submit CSRF header.
 */
export async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;

  const csrfToken = getCookie(CSRF_COOKIE_NAME);
  if (!csrfToken) {
    return null;
  }

  refreshPromise = axios
    .post<TokenResponse>(
      `${API_BASE_URL}/auth/refresh`,
      null,
      {
        withCredentials: true,
        headers: {
          Accept: 'application/json',
          [CSRF_HEADER_NAME]: csrfToken,
        },
      },
    )
    .then((resp) => {
      inMemoryAccessToken = resp.data.access_token;
      onSessionRefreshed?.(resp.data);
      return resp.data.access_token;
    })
    .catch(() => {
      inMemoryAccessToken = null;
      onSessionExpired?.();
      return null;
    })
    .finally(() => {
      refreshPromise = null;
    });

  return refreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorPayload>) => {
    const original = error.config as RetryableConfig | undefined;
    const status = error.response?.status ?? 0;
    const url = original?.url || '';

    const isAuthEndpoint =
      url.includes('/auth/login') ||
      url.includes('/auth/register') ||
      url.includes('/auth/refresh') ||
      url.includes('/auth/logout');

    if (status === 401 && original && !original._retry && !isAuthEndpoint) {
      original._retry = true;
      const newToken = await refreshAccessToken();
      if (newToken) {
        original.headers.set('Authorization', `Bearer ${newToken}`);
        return apiClient(original);
      }
    }

    const payload = error.response?.data?.error;
    if (payload) {
      return Promise.reject(
        new ApiClientError(payload.message, status, payload.code, payload.details),
      );
    }

    const message =
      status === 0
        ? 'Network error: unable to reach the CivicSense server.'
        : error.message || 'An unexpected API error occurred.';
    return Promise.reject(new ApiClientError(message, status, 'NETWORK_ERROR'));
  },
);
