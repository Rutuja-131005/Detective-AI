import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ContradictionCenterView } from '../components/ContradictionCenterView';
import { backendApi } from '../services/backendApi';
import type { InvestigationCase } from '../types/investigation';

const SAMPLE_CASE: InvestigationCase = {
  id: 'CASE-CTR-UI',
  title: 'Contradiction UI Case',
  subtitle: 'Test',
  scope: 'Test',
  description: 'Test',
  difficulty: 'Medium',
  status: 'Active',
  updatedAt: 'Nov 28, 2026',
  extractionProgress: 100,
  docsCount: 2,
  timelineCount: 0,
  suspectsCount: 1,
  conflictsCount: 0,
  findings: [],
  evidence: [],
  uploadQueue: [],
  timeline: [],
  contradictions: [],
  suspects: [],
  connections: [],
  chatHistory: [],
  report: {
    version: 'v1.0',
    updatedAt: 'Nov 28, 2026',
    confidence: 'Medium',
    headline: 'Headline',
    summary: 'Summary',
    entities: [],
    evidenceWindowSummary: '',
    hypothesis: '',
    supportingEvidence: '',
    counterEvidence: '',
    unresolvedQuestions: '',
  },
  reinvestigation: {
    previousVersion: 'v0.0',
    previousDate: 'N/A',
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

describe('ContradictionCenterView live detection & classification', () => {
  it('runs discrepancy scan, renders categories & hearsay safeguards, and updates status', async () => {
    vi.spyOn(backendApi, 'listContradictions').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 1,
    });

    const detectedCtr = {
      id: 'CTR-901',
      case_id: 'CASE-CTR-UI',
      suspect_id: 'SUS-1',
      event_id: null,
      primary_claim_id: 'CLM-1',
      conflicting_claim_id: 'CLM-2',
      suspect_name: 'Marcus Vance',
      status: 'Potential' as const,
      severity: 'High',
      contradiction_type: 'ALIBI_CONTRADICTION',
      explanation: 'Alibi at West Terrace overlaps badge swipe at Wine Cellar #2.',
      resolution_note: 'Investigator review required; does not establish guilt.',
      contradiction_metadata: {
        hearsay_involved: true,
        safeguard_note: 'Hearsay involved; verify electronic badge log.',
        detection_method: 'deterministic',
      },
      epistemic_category: 'HYPOTHESIS',
      is_ai_generated: true,
      reviewed_by_id: null,
      reviewed_at: null,
      created_at: '2026-11-28T22:00:00Z',
    };

    const detectSpy = vi.spyOn(backendApi, 'detectContradictions').mockResolvedValue({
      case_id: 'CASE-CTR-UI',
      scanned_claims: 4,
      newly_flagged: 1,
      already_recorded: 0,
      explained_count: 0,
      suppressed_false_positives: 1,
      contradictions: [detectedCtr],
      message: 'Scanned 4 claim(s): 1 new conflict(s), 1 explainable variance(s) suppressed.',
    });

    vi.spyOn(backendApi, 'getContradictionDetails').mockResolvedValue({
      ...detectedCtr,
      primary_claim: {
        id: 'CLM-1',
        case_id: 'CASE-CTR-UI',
        evidence_document_id: 'EV-1',
        claim_text: 'Stayed at West Terrace 21:00-21:30.',
        source_excerpt: 'West Terrace',
        source_location_label: 'Para 1',
        epistemic_category: 'EXTRACTED_CLAIM',
        is_ai_generated: true,
      },
      conflicting_claim: {
        id: 'CLM-2',
        case_id: 'CASE-CTR-UI',
        evidence_document_id: 'EV-2',
        claim_text: 'Badge MC-04 opened Wine Cellar #2 at 21:14:08.',
        source_excerpt: 'Wine Cellar #2',
        source_location_label: 'Row 4',
        epistemic_category: 'EXTRACTED_CLAIM',
        is_ai_generated: true,
      },
      additional_claims: [],
    });

    const updateSpy = vi
      .spyOn(backendApi, 'updateContradictionVerification')
      .mockResolvedValue({ ...detectedCtr, status: 'Explained' });

    render(
      <ContradictionCenterView
        activeCase={SAMPLE_CASE}
        dataMode="live"
        onUpdateContradiction={() => {}}
        onAddContradictions={() => {}}
        onNavigate={() => {}}
      />
    );

    const scanBtn = await screen.findByRole('button', { name: 'Run Discrepancy Scan' });
    fireEvent.click(scanBtn);

    await waitFor(() => {
      expect(detectSpy).toHaveBeenCalledWith('CASE-CTR-UI');
    });
    expect(await screen.findByText('ALIBI_CONTRADICTION')).toBeInTheDocument();
    expect(screen.getByText('Hearsay Involved')).toBeInTheDocument();
    expect(screen.getByText(/Badge MC-04 opened Wine Cellar #2/)).toBeInTheDocument();

    const statusSelect = screen.getByLabelText('Status for CTR-901');
    fireEvent.change(statusSelect, { target: { value: 'Explained' } });

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith('CASE-CTR-UI', 'CTR-901', {
        status: 'Explained',
        mark_human_verified: false,
      });
    });
  });
});
