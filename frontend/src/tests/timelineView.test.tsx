import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { TimelineView } from '../components/TimelineView';
import { backendApi } from '../services/backendApi';
import type { InvestigationCase } from '../types/investigation';

const SAMPLE_CASE: InvestigationCase = {
  id: 'CASE-TL-UI',
  title: 'Timeline UI Integration Case',
  subtitle: 'Test Workspace',
  scope: 'Test',
  description: 'Test',
  difficulty: 'Medium',
  status: 'Active',
  updatedAt: 'Nov 28, 2026',
  extractionProgress: 100,
  docsCount: 1,
  timelineCount: 2,
  suspectsCount: 0,
  conflictsCount: 1,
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

describe('TimelineView backend integration', () => {
  it('renders grouped timeline events, uncertainty warnings, and rebuilds timeline', async () => {
    const groupedSpy = vi.spyOn(backendApi, 'getGroupedTimeline').mockResolvedValue({
      case_id: 'CASE-TL-UI',
      summary: {
        total_events: 2,
        exact_count: 0,
        approximate_count: 1,
        missing_count: 1,
        conflicting_count: 0,
        uncertain_ordering_count: 2,
      },
      groups: [
        {
          date_key: '2026-11-28',
          date_label: 'Nov 28, 2026',
          is_undated: false,
          has_conflicts: false,
          has_uncertainty: true,
          unorderable_pairs: [
            {
              event_a_id: 'EVT-1',
              event_b_id: 'EVT-2',
              reason: 'Overlapping approximate timestamps cannot be reliably ordered.',
            },
          ],
          events: [
            {
              id: 'EVT-1',
              case_id: 'CASE-TL-UI',
              primary_evidence_id: 'EV-1',
              occurred_at: '2026-11-28T21:15:00Z',
              occurred_end_at: null,
              original_timestamp_text: 'around 21:15 UTC',
              timezone_name: 'UTC',
              timestamp_certainty: 'approximate',
              date_label: 'Nov 28, 2026',
              time_label: '~21:15 UTC',
              title: 'Approx Corridor Sighting',
              description: 'Guard noted silhouette around 21:15 UTC.',
              actor_name: 'Marcus Bell',
              people_involved: ['Marcus Bell'],
              location_name: 'East Corridor',
              ordering_uncertain: true,
              ordering_note: 'Approximate time window.',
              ambiguous_with_event_ids: ['EVT-2'],
              evidence_ids: ['EV-1'],
              source_locations: ['Para 2'],
              verification_status: 'approximate',
              epistemic_category: 'EXTRACTED_CLAIM',
              created_at: '2026-11-28T22:00:00Z',
            },
          ],
        },
        {
          date_key: 'UNDATED',
          date_label: 'Undated / Missing Timestamp',
          is_undated: true,
          has_conflicts: false,
          has_uncertainty: true,
          unorderable_pairs: [],
          events: [
            {
              id: 'EVT-2',
              case_id: 'CASE-TL-UI',
              primary_evidence_id: 'EV-2',
              occurred_at: null,
              occurred_end_at: null,
              original_timestamp_text: '',
              timezone_name: null,
              timestamp_certainty: 'missing',
              date_label: 'Date Unknown',
              time_label: 'Timestamp Missing',
              title: 'Unlocked Side Latch',
              description: 'No timestamp recorded.',
              actor_name: 'Unidentified',
              people_involved: [],
              location_name: 'Vault Side Door',
              ordering_uncertain: true,
              ordering_note: 'Timestamp missing.',
              ambiguous_with_event_ids: [],
              evidence_ids: ['EV-2'],
              source_locations: ['Line 1'],
              verification_status: 'unknown',
              epistemic_category: 'EXTRACTED_CLAIM',
              created_at: '2026-11-28T22:00:00Z',
            },
          ],
        },
      ],
    });

    vi.spyOn(backendApi, 'getEventSourceEvidence').mockResolvedValue({
      event_id: 'EVT-1',
      case_id: 'CASE-TL-UI',
      primary_evidence: null,
      supporting_evidence: [],
    });

    const rebuildSpy = vi.spyOn(backendApi, 'rebuildTimeline').mockResolvedValue({
      case_id: 'CASE-TL-UI',
      summary: {
        total_events: 1,
        exact_count: 1,
        approximate_count: 0,
        missing_count: 0,
        conflicting_count: 0,
        uncertain_ordering_count: 0,
      },
      groups: [],
    });

    render(<TimelineView activeCase={SAMPLE_CASE} dataMode="live" onNavigate={() => {}} />);

    await waitFor(() => {
      expect(screen.getAllByText('Approx Corridor Sighting').length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText('Undated / Missing Timestamp')).toBeInTheDocument();
    expect(screen.getByText(/Overlapping approximate timestamps/)).toBeInTheDocument();
    expect(groupedSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Rebuild Timeline' }));
    await waitFor(() => {
      expect(rebuildSpy).toHaveBeenCalledWith('CASE-TL-UI');
    });
  });
});
