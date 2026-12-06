import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import {
  AUTH_EXPIRED_EVENT,
  AUTH_TOKEN_STORAGE_KEY,
  AUTH_USER_STORAGE_KEY,
  apiClient,
} from '../services/apiClient';
import { backendApi } from '../services/backendApi';
import type {
  AuthUser,
  BackendCase,
  BackendEvidence,
  BackendEvidenceContent,
  BackendSuspect,
} from '../types/api';

describe('AI Detective Frontend-Backend Integration', () => {
  const mockUser: AuthUser = {
    id: 'USR-TEST-1',
    email: 'elena@aidetective.local',
    username: 'elena',
    full_name: 'Dr. Elena Vance',
    role: 'LEAD_DETECTIVE',
    is_active: true,
    created_at: '2026-12-04T10:00:00Z',
    updated_at: '2026-12-04T10:00:00Z',
  };

  let storedCases: BackendCase[];
  let storedSuspects: Record<string, BackendSuspect[]>;
  let storedEvidence: Record<string, BackendEvidence[]>;

  beforeEach(() => {
    localStorage.clear();
    storedCases = [];
    storedSuspects = {};
    storedEvidence = {};

    vi.spyOn(backendApi, 'login').mockImplementation(async ({ identifier, password }) => {
      if (password !== 'StrongPass123!') {
        throw new Error('Invalid username/email or password.');
      }
      return {
        access_token: 'jwt-test-token-123',
        token_type: 'bearer',
        expires_at: '2026-12-05T10:00:00Z',
        user: { ...mockUser, username: identifier },
      };
    });

    vi.spyOn(backendApi, 'getMe').mockResolvedValue(mockUser);
    vi.spyOn(backendApi, 'logout').mockResolvedValue({ ok: true, message: 'Logged out.' });

    vi.spyOn(backendApi, 'listCases').mockImplementation(async () => ({
      items: storedCases,
      total: storedCases.length,
      page: 1,
      page_size: 50,
      total_pages: storedCases.length > 0 ? 1 : 0,
    }));

    vi.spyOn(backendApi, 'createCase').mockImplementation(async (payload) => {
      const created: BackendCase = {
        id: payload.id || 'CASE-LIVE-1',
        owner_id: mockUser.id,
        title: payload.title,
        subtitle: payload.subtitle || 'Active Forensic Workspace',
        scope: payload.scope || payload.description || '',
        description: payload.description || '',
        difficulty: payload.difficulty || 'Medium',
        status: payload.status || 'Active',
        extraction_progress: 0,
        created_at: '2026-12-04T10:00:00Z',
        updated_at: '2026-12-04T10:00:00Z',
      };
      storedCases = [created, ...storedCases];
      return created;
    });

    vi.spyOn(backendApi, 'getCase').mockImplementation(async (caseId) => {
      const found = storedCases.find((c) => c.id === caseId);
      if (!found) throw new Error(`Case '${caseId}' was not found.`);
      return found;
    });

    vi.spyOn(backendApi, 'listSuspects').mockImplementation(async (caseId) => {
      const list = storedSuspects[caseId] || [];
      return {
        items: list,
        total: list.length,
        page: 1,
        page_size: 50,
        total_pages: list.length > 0 ? 1 : 0,
      };
    });

    vi.spyOn(backendApi, 'addSuspect').mockImplementation(async (caseId, payload) => {
      const created: BackendSuspect = {
        id: `SUS-${(storedSuspects[caseId]?.length || 0) + 1}`,
        case_id: caseId,
        name: payload.name,
        role: payload.role,
        relationship_to_case: payload.relationship_to_case || 'Person of Interest',
        risk_label: payload.risk_label || 'Unresolved',
        bio: '',
        motive: '',
        opportunity: '',
        alibi_summary: payload.alibi_summary || 'Pending verification',
        alibi_status: payload.alibi_status || 'Unverified',
        supporting_alibi: '',
        opposing_evidence: '',
        confidence_assessment: payload.confidence_assessment || 'Pending',
        created_at: '2026-12-04T10:00:00Z',
        updated_at: '2026-12-04T10:00:00Z',
      };
      storedSuspects[caseId] = [...(storedSuspects[caseId] || []), created];
      return created;
    });

    vi.spyOn(backendApi, 'listEvidence').mockImplementation(async (caseId) => {
      const list = storedEvidence[caseId] || [];
      return {
        items: list,
        total: list.length,
        page: 1,
        page_size: 50,
        total_pages: list.length > 0 ? 1 : 0,
      };
    });

    vi.spyOn(backendApi, 'uploadEvidenceFiles').mockImplementation(
      async (caseId, files, options) => {
        options?.onProgress?.(100);
        const uploaded: BackendEvidence[] = await Promise.all(
          files.map(async (f, idx) => {
            const text = await f.text();
            return {
              id: `EV-LIVE-${idx + 1}`,
              case_id: caseId,
              file_name: f.name,
              file_type: f.name.split('.').pop()?.toUpperCase() || 'TXT',
              mime_type: f.type || 'text/plain',
              byte_size: f.size,
              source_category: options?.source_category || 'Document',
              source_uri: `${caseId}/${f.name}`,
              source_sha256: `sha256-${idx}`,
              verification_status: 'Pending',
              epistemic_category: 'ORIGINAL_SOURCE',
              raw_content: text,
              raw_lines: text.split('\n'),
              summary: '',
              suspect: options?.suspect || 'Unidentified',
              location: options?.location || 'Unspecified',
              provenance_metadata: { ai_extraction_status: 'PENDING_AI_ENGINE' },
              extracted_claims: [],
              created_at: '2026-12-04T10:00:00Z',
              updated_at: '2026-12-04T10:00:00Z',
            };
          })
        );
        storedEvidence[caseId] = [...uploaded, ...(storedEvidence[caseId] || [])];
        return {
          uploaded,
          ai_extraction_status: 'PENDING_AI_ENGINE',
          message: `Stored ${uploaded.length} evidence file(s). AI claim extraction status: PENDING_AI_ENGINE.`,
        };
      }
    );

    vi.spyOn(backendApi, 'getEvidenceContent').mockImplementation(async (caseId, evId) => {
      const found = (storedEvidence[caseId] || []).find((e) => e.id === evId);
      if (!found) throw new Error('Evidence not found.');
      const res: BackendEvidenceContent = {
        id: found.id,
        case_id: found.case_id,
        file_name: found.file_name,
        file_type: found.file_type,
        source_sha256: found.source_sha256,
        verification_status: found.verification_status,
        epistemic_category: found.epistemic_category,
        ai_extraction_status: 'PENDING_AI_ENGINE',
        raw_content: found.raw_content,
        raw_lines: found.raw_lines,
        claims: [],
      };
      return res;
    });

    vi.spyOn(backendApi, 'getTimeline').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 0,
    });
    vi.spyOn(backendApi, 'listContradictions').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 0,
    });
    vi.spyOn(backendApi, 'listReports').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 0,
    });
    vi.spyOn(backendApi, 'getCaseConnections').mockResolvedValue([]);
    vi.spyOn(backendApi, 'getCaseFindings').mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('opens live dashboard directly without authentication barrier and never leaks seed cases', async () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(
      () => {
        expect(screen.getByText('No Cases in Your Workspace')).toBeInTheDocument();
      },
      { timeout: 5000 }
    );
    expect(screen.queryByText(/Blackwood Manor Disappearance/i)).not.toBeInTheDocument();
  });

  it('creates cases, adds suspects, uploads files, and displays them in evidence explorer', async () => {
    // Seed valid stored auth session
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'jwt-test-token-123');
    localStorage.setItem(AUTH_USER_STORAGE_KEY, JSON.stringify(mockUser));

    render(
      <MemoryRouter initialEntries={['/cases']}>
        <AppRoutes />
      </MemoryRouter>
    );

    // 1. Create a case
    await waitFor(() => {
      expect(screen.getByText('No Cases Created Yet')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByRole('button', { name: /Create New Case/i })[0]);
    fireEvent.change(screen.getByPlaceholderText('Case Title'), {
      target: { value: 'Dock 9 Telemetry Audit' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Save Case/i }));

    await waitFor(() => {
      expect(screen.getByText('Dock 9 Telemetry Audit')).toBeInTheDocument();
    });

    // 2. Navigate to Suspects and add a suspect
    fireEvent.click(screen.getByRole('button', { name: /^Suspects$/i }));
    await waitFor(() => {
      expect(screen.getByText('No Suspects Recorded')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByRole('button', { name: /Add Suspect/i })[0]);
    fireEvent.change(screen.getByLabelText('Suspect Name'), {
      target: { value: 'Marcus Vance' },
    });
    fireEvent.change(screen.getByLabelText('Suspect Role'), {
      target: { value: 'Night Watchman' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Save Suspect/i }));

    await waitFor(() => {
      expect(screen.getAllByText('Marcus Vance').length).toBeGreaterThan(0);
    });

    // 3. Navigate to Evidence Upload and upload a valid file
    fireEvent.click(screen.getByRole('button', { name: /^Evidence Explorer$/i }));
    await waitFor(() => {
      expect(screen.getByText('No Evidence Documents Indexed')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /^Upload$/i }));

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const csvFile = new File(['2026-12-04T01:10Z,GATE_9,BADGE_77'], 'gate_9_log.csv', {
      type: 'text/csv',
    });
    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    await waitFor(() => {
      expect(screen.getByText('gate_9_log.csv')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Process Evidence/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/PENDING_AI_ENGINE/i).length).toBeGreaterThan(0);
    });

    // 4. Open Evidence Explorer and verify uploaded file + raw source lines appear
    fireEvent.click(screen.getByRole('button', { name: /View in Explorer/i }));

    await waitFor(() => {
      expect(screen.getAllByText('gate_9_log.csv').length).toBeGreaterThan(0);
      expect(screen.getByText('2026-12-04T01:10Z,GATE_9,BADGE_77')).toBeInTheDocument();
    });
  });

  it('redirects /login straight to open dashboard with default Lead Investigator profile', async () => {
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Lead Investigator')).toBeInTheDocument();
      expect(screen.getByText('No Cases in Your Workspace')).toBeInTheDocument();
    });
    expect(apiClient.defaults.baseURL).toBe('/api');
  });
});
