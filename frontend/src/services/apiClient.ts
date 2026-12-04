import axios, { AxiosError, type AxiosInstance } from 'axios';

export interface ApiErrorPayload {
  error?: string;
  detail?: string;
  message?: string;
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

const rawBaseUrl =
  typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_BASE_URL
    ? String(import.meta.env.VITE_API_BASE_URL).replace(/\/+$/, '')
    : '/api';

export const API_BASE_URL = rawBaseUrl || '/api';

export function extractApiError(error: unknown, fallback = 'Request failed.'): ApiClientError {
  if (error instanceof ApiClientError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<ApiErrorPayload>;
    const status = axiosErr.response?.status ?? 500;
    const data = axiosErr.response?.data;
    const message =
      (typeof data?.error === 'string' && data.error) ||
      (typeof data?.detail === 'string' && data.detail) ||
      (typeof data?.message === 'string' && data.message) ||
      (axiosErr.code === 'ECONNABORTED'
        ? 'The request timed out. Please try again.'
        : axiosErr.message || fallback);
    return new ApiClientError(message, status, axiosErr.code);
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

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => Promise.reject(extractApiError(error))
);
