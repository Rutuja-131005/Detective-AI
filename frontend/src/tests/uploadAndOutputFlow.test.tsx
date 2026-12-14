import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EvidenceUploadView } from '../components/EvidenceUploadView';
import { backendApi } from '../services/backendApi';
import type { InvestigationCase } from '../types/investigation';

vi.mock('../services/backendApi', async (importOriginal) => {
  const mod = await importOriginal<typeof import('../services/backendApi')>();
  return {
    ...mod,
    backendApi: {
      ...mod.backendApi,
      uploadEvidenceFiles: vi.fn(),
      runFullInvestigation: vi.fn(),
      runAgentInvestigation: vi.fn(),
      exportReportPdf: vi.fn(),
      exportReportMarkdown: vi.fn(),
    },
  };
});

const sampleCase: InvestigationCase = {
  id: 'CASE-UP-1',
  title: 'Upload & Output Case',
  subtitle: 'TEST-UP',
  scope: 'Server Room',
  description: 'Testing document upload -> investigation output flow',
  difficulty: 'Medium',
  status: 'Active',
  updatedAt: 'Dec 14, 2026',
  extractionProgress: 0,
  docsCount: 0,
  suspectsCount: 1,
  timelineCount: 0,
  conflictsCount: 0,
  findings: [],
  evidence: [],
  uploadQueue: [],
  timeline: [],
  suspects: [],
  contradictions: [],
  connections: [],
  chatHistory: [],
  report: {
    version: 'v1.0',
    updatedAt: 'Dec 14, 2026',
    confidence: 'Pending',
    headline: 'Pending',
    summary: '',
    entities: [],
    evidenceWindowSummary: '',
    hypothesis: '',
    supportingEvidence: '',
    counterEvidence: '',
    unresolvedQuestions: '',
  },
  reinvestigation: {
    previousVersion: 'v1.0',
    previousDate: 'Dec 14, 2026',
    previousSummary: '',
    newEvidenceId: '',
    newEvidenceFile: '',
    newEvidenceSummary: '',
    newRelationships: '',
    updatedContradictions: '',
    changedAssessments: '',
    committed: false,
  },
};

describe('EvidenceUploadView input -> output workflow', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('uploads document input, executes investigation, and renders verified output & export actions', async () => {
    vi.mocked(backendApi.uploadEvidenceFiles).mockResolvedValue({
      uploaded: [
        {
          id: 'EV-9911',
          case_id: 'CASE-UP-1',
          file_name: 'badge_log.txt',
          file_type: 'TXT',
          source_category: 'Access Log',
          verification_status: 'Verified',
          processing_status: 'COMPLETED',
          epistemic_category: 'ORIGINAL_SOURCE',
          summary: 'Badge entry log at 16:15',
          suspect: 'Rohan Kulkarni',
          location: 'Server Room',
          created_at: '2026-12-14T10:00:00Z',
          updated_at: '2026-12-14T10:00:00Z',
        },
      ],
      ai_extraction_status: 'COMPLETED',
      message: 'Stored 1 evidence file(s). Processing status: COMPLETED.',
    } as never);

    vi.mocked(backendApi.runFullInvestigation).mockResolvedValue({
      case_id: 'CASE-UP-1',
      session: {
        id: 'SES-100',
        case_id: 'CASE-UP-1',
        started_by_id: 'USR-1',
        title: 'AI Run',
        session_type: 'Initial',
        status: 'Completed',
        context_summary: '',
        started_at: '2026-12-14T10:00:00Z',
        created_at: '2026-12-14T10:00:00Z',
        updated_at: '2026-12-14T10:00:00Z',
      },
      investigation_version_label: 'v1.0',
      processed_documents_count: 1,
      timeline_events_count: 2,
      contradictions_flagged: 1,
      connected_links_count: 1,
      suspects_evaluated: 1,
      competing_explanations: [],
      unresolved_questions: [],
      investigation_summary: 'Summary generated.',
      report_id: 'RPT-100',
      report_version_id: 'RV-100',
      reasoning_steps: [],
      message: 'Investigation finished.',
    });

    vi.mocked(backendApi.runAgentInvestigation).mockResolvedValue({
      case_id: 'CASE-UP-1',
      session_id: 'SES-101',
      version_label: 'agent-v1',
      status: 'COMPLETED',
      most_likely_suspect: 'Rohan Kulkarni',
      confidence_label: 'Moderate',
      epistemic_summary: 'Evaluated 1 document via audited tools.',
      verified_facts: ['Recorded artifact badge_log.txt verified [EV-9911: Document Header].'],
      hypotheses: ['Primary suspect hypothesis: Rohan Kulkarni.'],
      uncertainties: ['Confirm backup DVR sync.'],
      citations: [
        {
          evidence_id: 'EV-9911',
          file_name: 'badge_log.txt',
          source_location: 'Document Header',
          quoted_excerpt: 'Badge entry log at 16:15',
          citation_section: 'VERIFIED_OBSERVATION',
        },
      ],
      rejected_citations: [],
      prompt_injection_blocked: false,
      tool_calls: [],
      critic_result: {
        passed: true,
        iterations_used: 1,
        verified_citations: ['EV-9911'],
        rejected_citations: [],
        prompt_injection_detected: false,
        injection_findings: [],
        epistemic_checks_passed: true,
        downgraded_to_inconclusive: false,
        critique_notes: ['All emitted citations verified.'],
      },
      agent_steps: [],
      total_latency_ms: 120.5,
      total_estimated_tokens: 420,
      estimated_cost_usd: 0.00025,
      reasoning_step_count: 3,
    });

    const onRefreshCase = vi.fn().mockResolvedValue(undefined);
    const onNavigate = vi.fn();

    render(
      <EvidenceUploadView
        activeCase={sampleCase}
        onAddQueueItem={vi.fn()}
        onUpdateQueueItem={vi.fn()}
        onCommitExtractedEvidence={vi.fn()}
        onRefreshCase={onRefreshCase}
        onNavigate={onNavigate}
      />
    );

    const focusInput = screen.getByLabelText('Investigation Focus Question');
    fireEvent.change(focusInput, { target: { value: 'Who entered at 16:15?' } });

    const runBtn = screen.getByRole('button', { name: /Run AI Investigation & Get Output/i });
    fireEvent.click(runBtn);

    await waitFor(() => {
      expect(screen.getByLabelText('Investigation output summary')).toBeInTheDocument();
    });

    expect(screen.getByText(/Primary Finding: Rohan Kulkarni \(Moderate\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Critic Verifier: Passed/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download Output (PDF)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download Output (Markdown)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /\[EV-9911\] badge_log\.txt/i })).toBeInTheDocument();
    expect(onRefreshCase).toHaveBeenCalledWith('CASE-UP-1');
  });
});
