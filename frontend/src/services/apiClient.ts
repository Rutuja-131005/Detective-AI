import axios, { AxiosError, type AxiosInstance, type InternalAxiosRequestConfig } from 'axios';

export interface ApiErrorPayload {
  error?: string;
  detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
  message?: string;
  code?: string;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(message: string, status = 500, code?: string) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
  }
}

export const AUTH_TOKEN_STORAGE_KEY = 'ai_detective_auth_token';
export const AUTH_USER_STORAGE_KEY = 'ai_detective_auth_user';
export const AUTH_EXPIRED_EVENT = 'ai-detective:auth-expired';

const rawBaseUrl =
  typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_BASE_URL
    ? String(import.meta.env.VITE_API_BASE_URL).replace(/\/+$/, '')
    : '/api';

export const API_BASE_URL = rawBaseUrl || '/api';

export function getStoredAuthToken(): string | null {
  try {
    return typeof localStorage !== 'undefined'
      ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
      : null;
  } catch {
    return null;
  }
}

export function setStoredAuthToken(token: string | null): void {
  try {
    if (typeof localStorage === 'undefined') return;
    if (token) {
      localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage access errors
  }
}

export function extractApiError(error: unknown, fallback = 'Request failed.'): ApiClientError {
  if (error instanceof ApiClientError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<ApiErrorPayload>;
    const status = axiosErr.response?.status ?? 500;
    const data = axiosErr.response?.data;
    const code = typeof data?.code === 'string' ? data.code : axiosErr.code;

    let detailMessage: string | undefined;
    if (typeof data?.detail === 'string') {
      detailMessage = data.detail;
    } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
      detailMessage = data.detail
        .map((item) => item?.msg)
        .filter((msg): msg is string => Boolean(msg))
        .join('; ');
    }

    const message =
      (typeof data?.error === 'string' && data.error) ||
      detailMessage ||
      (typeof data?.message === 'string' && data.message) ||
      (axiosErr.code === 'ECONNABORTED'
        ? 'The request timed out. Please try again.'
        : axiosErr.message || fallback);
    return new ApiClientError(message, status, code);
  }

  if (error instanceof Error) {
    return new ApiClientError(error.message || fallback);
  }

  return new ApiClientError(fallback);
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45_000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = getStoredAuthToken();
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    const normalized = extractApiError(error);
    if (
      normalized.status === 401 &&
      typeof window !== 'undefined' &&
      normalized.code !== 'INVALID_CREDENTIALS'
    ) {
      const hadToken = Boolean(getStoredAuthToken());
      if (hadToken) {
        setStoredAuthToken(null);
        window.dispatchEvent(
          new CustomEvent(AUTH_EXPIRED_EVENT, {
            detail: { message: normalized.message, code: normalized.code },
          })
        );
      }
    }
    return Promise.reject(normalized);
  }
);
