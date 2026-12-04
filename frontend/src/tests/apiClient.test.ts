import { describe, expect, it } from 'vitest';
import axios from 'axios';
import { API_BASE_URL, ApiClientError, extractApiError } from '../services/apiClient';

describe('apiClient error handling and configuration', () => {
  it('defaults API_BASE_URL to /api when env override is unset', () => {
    expect(API_BASE_URL).toBe('/api');
  });

  it('extracts FastAPI detail error messages cleanly', () => {
    const fakeAxiosError = Object.assign(new Error('Request failed'), {
      isAxiosError: true,
      response: {
        status: 422,
        data: { detail: 'Invalid case payload' },
      },
    });
    const spy = axios.isAxiosError;
    expect(typeof spy).toBe('function');

    const normalized = extractApiError(fakeAxiosError);
    expect(normalized).toBeInstanceOf(ApiClientError);
    expect(normalized.status).toBe(422);
    expect(normalized.message).toBe('Invalid case payload');
  });

  it('extracts Express error payload messages cleanly', () => {
    const fakeAxiosError = Object.assign(new Error('Bad Request'), {
      isAxiosError: true,
      response: {
        status: 400,
        data: { error: 'Question is required.' },
      },
    });

    const normalized = extractApiError(fakeAxiosError);
    expect(normalized.status).toBe(400);
    expect(normalized.message).toBe('Question is required.');
  });
});
