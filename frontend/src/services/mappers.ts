import type {
  BackendCase,
  BackendCaseDifficulty,
  BackendCaseFinding,
  BackendCaseStatus,
  BackendConnectionNode,
  BackendContradiction,
  BackendEvidence,
  BackendReport,
  BackendReportVersion,
  BackendSuspect,
  BackendTimelineEvent,
} from '../types/api';
import type {
  CaseDifficulty,
  CaseStatus,
  ContradictionItem,
  EvidenceDoc,
  InvestigationCase,
  ReportData,
  SuspectProfile,
  TimelineEvent,
} from '../types/investigation';

export function mapDifficultyFromBackend(difficulty: BackendCaseDifficulty): CaseDifficulty {
  if (difficulty === 'Low') return 'Easy';
  if (difficulty === 'High' || difficulty === 'Critical') return 'Hard';
  return 'Medium';
}

export function mapDifficultyToBackend(difficulty: CaseDifficulty): BackendCaseDifficulty {
  if (difficulty === 'Easy') return 'Low';
  if (difficulty === 'Hard') return 'High';
  return 'Medium';
}

export function mapStatusFromBackend(status: BackendCaseStatus): CaseStatus {
  if (status === 'Review') return 'In Review';
  if (status === 'Closed' || status === 'Archived') return 'Closed';
  return 'Active';
}

export function mapStatusToBackend(status: CaseStatus): BackendCaseStatus {
  if (status === 'In Review') return 'Review';
  if (status === 'Closed') return 'Closed';
  return 'Active';
}

export function formatShortDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString('en-US', {
      month: 'short',
      day: '2-digit',
      year: 'numeric',
    });
  } catch {
    return iso;
  }
}

export function mapBackendEvidence(ev: BackendEvidence): EvidenceDoc {
  const statusMap: Record<string, EvidenceDoc['status']> = {
    Verified: 'Verified',
    'Witness Claim': 'Witness Claim',
    'Forensic Assay': 'Forensic Assay',
    Pending: 'Pending',
  };
  return {
    id: ev.id,
    fileName: ev.file_name,
    fileType: ev.file_type,
    sourceCategory: ev.source_category,
    status: statusMap[ev.verification_status] || 'Pending',
    summary:
      ev.summary ||
      `${ev.file_name} · ${(ev.extracted_claims || []).length} claims (${ev.epistemic_category})`,
    suspect: ev.suspect,
    location: ev.location,
    date: ev.created_at ? ev.created_at.slice(0, 10) : '',
    rawLines:
      ev.raw_lines && ev.raw_lines.length > 0
        ? ev.raw_lines
        : ev.raw_content
        ? ev.raw_content.split('\n')
        : [],
    extractedClaims: ev.extracted_claims || [],
  };
}

export function mapBackendSuspect(s: BackendSuspect): SuspectProfile {
  const riskMap: Record<string, SuspectProfile['riskLabel']> = {
    Unresolved: 'Unresolved',
    Low: 'Low',
    'Low-Moderate': 'Low-Moderate',
    Elevated: 'Elevated',
    High: 'Elevated',
  };
  return {
    id: s.id,
    name: s.name,
    role: s.role,
    relationship: s.relationship_to_case || 'Person of Interest',
    riskLabel: riskMap[s.risk_label] || 'Unresolved',
    bio: s.bio || '',
    motive: s.motive || 'None established.',
    opportunity: s.opportunity || 'Not evaluated.',
    alibiSummary: s.alibi_summary || 'No alibi recorded.',
    alibiStatus: s.alibi_status,
    conflictsCount: 0,
    supportingAlibi: s.supporting_alibi || 'None recorded.',
    opposingEvidence: s.opposing_evidence || 'None recorded.',
    confidenceAssessment: s.confidence_assessment || 'Pending evaluation.',
  };
}

export function mapBackendTimelineEvent(ev: BackendTimelineEvent): TimelineEvent {
  return {
    id: ev.id,
    dateLabel: ev.date_label,
    timeLabel: ev.time_label,
    title: ev.title,
    description: ev.description || '',
    actor: ev.actor_name,
    peopleInvolved:
      ev.people_involved && ev.people_involved.length > 0
        ? ev.people_involved
        : ev.actor_name
        ? [ev.actor_name]
        : [],
    location: ev.location_name,
    verification: ev.verification_status,
    evidenceId: ev.primary_evidence_id || ev.evidence_ids?.[0] || '',
    evidenceIds: ev.evidence_ids || (ev.primary_evidence_id ? [ev.primary_evidence_id] : []),
    sourceLocations: ev.source_locations || [],
    occurredAt: ev.occurred_at ?? null,
    occurredEndAt: ev.occurred_end_at ?? null,
    originalTimestamp: ev.original_timestamp_text || '',
    timezoneName: ev.timezone_name ?? null,
    timestampCertainty: ev.timestamp_certainty || 'exact',
    orderingUncertain: Boolean(ev.ordering_uncertain),
    orderingNote: ev.ordering_note || '',
    ambiguousWithEventIds: ev.ambiguous_with_event_ids || [],
  };
}

export function mapBackendContradiction(ct: BackendContradiction): ContradictionItem {
  const statusMap: Record<BackendContradiction['status'], ContradictionItem['status']> = {
    Potential: 'Potential',
    Confirmed: 'Confirmed',
    Unresolved: 'Unresolved',
    Explained: 'Explained',
    Possible: 'Possible',
    Resolved: 'Resolved',
    Dismissed: 'Explained',
  };
  return {
    id: ct.id,
    suspect: ct.suspect_name,
    status: statusMap[ct.status] || 'Potential',
    category: ct.contradiction_type,
    severity: ct.severity,
    claimA: `Primary Claim (${ct.primary_claim_id})`,
    sourceA: ct.primary_claim_id,
    claimB: `Conflicting Claim (${ct.conflicting_claim_id})`,
    sourceB: ct.conflicting_claim_id,
    explanation: ct.explanation,
    note: ct.resolution_note || 'Pending investigator note',
    safeguardNote: ct.contradiction_metadata?.safeguard_note || '',
    hearsayInvolved: Boolean(ct.contradiction_metadata?.hearsay_involved),
    detectionMethod: ct.contradiction_metadata?.detection_method || '',
  };
}

export function mapBackendReport(
  report: BackendReport | null,
  version: BackendReportVersion | null
): ReportData {
  if (!report || !version) {
    return {
      version: 'Pending',
      updatedAt: 'Not generated',
      confidence: 'PENDING_AI_ENGINE',
      headline: 'No investigation report generated yet',
      summary: 'Generate a report version to compile indexed evidence and epistemic sections.',
      entities: [],
      evidenceWindowSummary: 'Awaiting report generation.',
      hypothesis: '',
      supportingEvidence: '',
      counterEvidence: '',
      unresolvedQuestions: '',
    };
  }
  return {
    version: version.version_label,
    updatedAt: formatShortDate(version.created_at),
    confidence: version.confidence_assessment,
    headline: version.headline,
    summary:
      version.executive_summary ||
      'Report draft created. AI narrative synthesis is pending engine execution (PENDING_AI_ENGINE).',
    entities: [],
    evidenceWindowSummary: version.verified_observations || 'Pending verification.',
    hypothesis: version.hypotheses || 'Pending AI synthesis.',
    supportingEvidence: version.extracted_claims_summary || 'Pending evidence synthesis.',
    counterEvidence: version.counter_evidence || 'None recorded.',
    unresolvedQuestions: version.unresolved_questions || 'None recorded.',
  };
}

export function mapBackendCaseToWorkspaceCase(
  bc: BackendCase,
  details?: {
    evidence?: BackendEvidence[];
    suspects?: BackendSuspect[];
    timeline?: BackendTimelineEvent[];
    contradictions?: BackendContradiction[];
    report?: BackendReport | null;
    reportVersion?: BackendReportVersion | null;
    connections?: BackendConnectionNode[];
    findings?: BackendCaseFinding[];
    docsTotal?: number;
    suspectsTotal?: number;
    timelineTotal?: number;
    contradictionsTotal?: number;
  }
): InvestigationCase {
  const evidence = (details?.evidence || []).map(mapBackendEvidence);
  const suspects = (details?.suspects || []).map(mapBackendSuspect);
  const timeline = (details?.timeline || []).map(mapBackendTimelineEvent);
  const contradictions = (details?.contradictions || []).map(mapBackendContradiction);
  const connections = (details?.connections || []).map((n) => ({
    id: n.id,
    tier: n.tier,
    categoryLabel: n.category_label,
    title: n.title,
    subtitle: n.category_label,
    accent: n.accent,
    relTitle: n.rel_title,
    relDescription: n.rel_description,
    supportingSources: n.supporting_sources,
    linkedToIds: n.linked_to_ids,
  }));
  const findings = (details?.findings || []).map((f) => ({
    type: f.type,
    refs: f.refs,
    description: f.description,
  }));

  return {
    id: bc.id,
    title: bc.title,
    subtitle: bc.subtitle || 'Active Forensic Workspace',
    scope: bc.scope || bc.description.slice(0, 80),
    description: bc.description,
    difficulty: mapDifficultyFromBackend(bc.difficulty),
    status: mapStatusFromBackend(bc.status),
    updatedAt: formatShortDate(bc.updated_at),
    extractionProgress: bc.extraction_progress,
    docsCount: details?.docsTotal ?? evidence.length,
    timelineCount: details?.timelineTotal ?? timeline.length,
    suspectsCount: details?.suspectsTotal ?? suspects.length,
    conflictsCount: details?.contradictionsTotal ?? contradictions.length,
    findings,
    evidence,
    uploadQueue: [],
    timeline,
    contradictions,
    suspects,
    connections,
    chatHistory: [],
    report: mapBackendReport(details?.report ?? null, details?.reportVersion ?? null),
    reinvestigation: {
      previousVersion: details?.reportVersion?.version_label || 'v0.0',
      previousDate: details?.reportVersion ? formatShortDate(details.reportVersion.created_at) : 'N/A',
      previousSummary: 'No prior baseline committed.',
      newEvidenceId: '',
      newEvidenceFile: '',
      newEvidenceSummary: '',
      newRelationships: '',
      updatedContradictions: '',
      changedAssessments: '',
      committed: false,
    },
  };
}
