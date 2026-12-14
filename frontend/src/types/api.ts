export type SelfRegisterRole = 'ANALYST' | 'LEAD_DETECTIVE' | 'VIEWER';
export type UserRole = 'ADMIN' | 'LEAD_DETECTIVE' | 'ANALYST' | 'REVIEWER' | 'VIEWER';

export interface AuthUser {
  id: string;
  email: string;
  username: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: AuthUser;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type BackendCaseDifficulty = 'Low' | 'Medium' | 'High' | 'Critical';
export type BackendCaseStatus = 'Active' | 'Review' | 'Archived' | 'Closed';

export interface BackendCase {
  id: string;
  owner_id: string;
  title: string;
  subtitle: string;
  scope: string;
  description: string;
  difficulty: BackendCaseDifficulty;
  status: BackendCaseStatus;
  extraction_progress: number;
  current_report_version_id?: string | null;
  created_at: string;
  updated_at: string;
}

export type BackendAlibiStatus = 'Verified' | 'Disputed' | 'Unverified';
export type BackendSuspectRisk = 'Unresolved' | 'Low' | 'Low-Moderate' | 'Elevated' | 'High';

export interface BackendSuspect {
  id: string;
  case_id: string;
  entity_id?: string | null;
  name: string;
  role: string;
  relationship_to_case: string;
  risk_label: BackendSuspectRisk;
  bio: string;
  motive: string;
  opportunity: string;
  alibi_summary: string;
  alibi_status: BackendAlibiStatus;
  supporting_alibi: string;
  opposing_evidence: string;
  confidence_assessment: string;
  created_at: string;
  updated_at: string;
}

export interface BackendSuspectAssessment {
  id: string;
  case_id: string;
  suspect_id: string;
  investigation_session_id?: string | null;
  report_version_id?: string | null;
  investigation_version_label: string;
  assessment_version: number;
  assessment_status: string;
  confidence_tier: string;
  rubric_score: number;
  alibi_consistency: string;
  independent_source_count: number;
  duplicate_sources_collapsed: number;
  analysis_payload: Record<string, unknown>;
  confidence_factors: Array<{
    factor: string;
    impact: string;
    weight_contribution: number;
    explanation: string;
    citations: string[];
  }>;
  evidence_references: Array<Record<string, unknown>>;
  explanation: string;
  epistemic_category: string;
  is_ai_generated: boolean;
  created_at: string;
}

export interface BackendSuspectEvaluationBatch {
  case_id: string;
  investigation_session_id?: string | null;
  report_version_id?: string | null;
  investigation_version_label: string;
  evaluated_count: number;
  inconclusive_count: number;
  assessments: BackendSuspectAssessment[];
  message: string;
}

export interface BackendEvidenceClaim {
  id: string;
  case_id: string;
  evidence_document_id: string;
  claim_text: string;
  source_excerpt: string;
  source_page?: number | null;
  source_paragraph?: number | null;
  source_row?: number | null;
  source_line_start?: number | null;
  source_line_end?: number | null;
  source_location_label: string;
  epistemic_category: string;
  is_ai_generated: boolean;
}

export interface BackendEvidence {
  id: string;
  case_id: string;
  file_name: string;
  file_type: string;
  mime_type: string;
  byte_size: number;
  source_category: string;
  source_uri: string;
  source_sha256?: string | null;
  verification_status: string;
  processing_status?: string;
  processing_error?: string | null;
  epistemic_category: string;
  raw_content: string;
  raw_lines: string[];
  summary: string;
  suspect: string;
  location: string;
  provenance_metadata: Record<string, unknown>;
  extracted_claims: Array<{ text: string; citation: string }>;
  created_at: string;
  updated_at: string;
}

export interface BackendEvidenceContent {
  id: string;
  case_id: string;
  file_name: string;
  file_type: string;
  source_sha256?: string | null;
  verification_status: string;
  processing_status?: string;
  processing_error?: string | null;
  epistemic_category: string;
  ai_extraction_status: string;
  raw_content: string;
  raw_lines: string[];
  claims: BackendEvidenceClaim[];
}

export interface BackendEvidenceUploadBatch {
  uploaded: BackendEvidence[];
  ai_extraction_status: string;
  message: string;
}

export interface BackendInvestigationSession {
  id: string;
  case_id: string;
  started_by_id: string;
  baseline_report_version_id?: string | null;
  title: string;
  session_type: string;
  status: string;
  model_name?: string | null;
  context_summary: string;
  started_at: string;
  ended_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface BackendInvestigationStatus {
  session_id: string;
  case_id: string;
  title: string;
  session_type: string;
  status: string;
  ai_engine_status: string;
  qa_count: number;
  pending_qa_count: number;
  evidence_count: number;
  baseline_report_version_id?: string | null;
  started_at: string;
  ended_at?: string | null;
}

export interface BackendInvestigationAnswer {
  id: string;
  case_id: string;
  session_id: string;
  asked_by_id: string;
  turn_index: number;
  question_text: string;
  verified_observations: string;
  extracted_claims_summary: string;
  assumptions: string;
  hypotheses: string;
  speculation: string;
  cited_evidence_ids: string[];
  cited_claim_ids: string[];
  answer_status: string;
  created_at: string;
}

export interface BackendTimelineEvent {
  id: string;
  case_id: string;
  primary_evidence_id?: string | null;
  occurred_at?: string | null;
  occurred_end_at?: string | null;
  original_timestamp_text?: string;
  timezone_name?: string | null;
  timestamp_certainty?: 'exact' | 'approximate' | 'missing' | 'conflicting';
  date_label: string;
  time_label: string;
  title: string;
  description: string;
  actor_name: string;
  people_involved?: string[];
  location_name: string;
  ordering_uncertain?: boolean;
  ordering_note?: string;
  ambiguous_with_event_ids?: string[];
  evidence_ids?: string[];
  source_locations?: string[];
  verification_status: 'verified' | 'witness' | 'conflicting' | 'approximate' | 'unknown';
  epistemic_category: string;
  created_at: string;
}

export interface BackendTimelineUnorderablePair {
  event_a_id: string;
  event_b_id: string;
  reason: string;
}

export interface BackendTimelineGroup {
  date_key: string;
  date_label: string;
  is_undated: boolean;
  has_conflicts: boolean;
  has_uncertainty: boolean;
  events: BackendTimelineEvent[];
  unorderable_pairs: BackendTimelineUnorderablePair[];
}

export interface BackendTimelineGrouped {
  case_id: string;
  summary: {
    total_events: number;
    exact_count: number;
    approximate_count: number;
    missing_count: number;
    conflicting_count: number;
    uncertain_ordering_count: number;
  };
  groups: BackendTimelineGroup[];
}

export interface BackendEvidenceProcessingResult {
  evidence_id: string;
  case_id: string;
  processing_status: string;
  processing_error?: string | null;
  chunks_stored: number;
  embeddings_stored: number;
  claims_extracted: number;
  entities_extracted: number;
  events_extracted: number;
  relationships_extracted: number;
  uncertainties_recorded: number;
  already_processed: boolean;
  message: string;
}

export interface BackendEventSourceEvidence {
  event_id: string;
  case_id: string;
  primary_evidence?: BackendEvidence | null;
  supporting_evidence: Array<{
    support_role: string;
    claim: BackendEvidenceClaim;
    evidence_document: BackendEvidence;
  }>;
}

export interface BackendContradiction {
  id: string;
  case_id: string;
  suspect_id?: string | null;
  event_id?: string | null;
  primary_claim_id: string;
  conflicting_claim_id: string;
  suspect_name: string;
  status: 'Potential' | 'Confirmed' | 'Unresolved' | 'Explained' | 'Possible' | 'Resolved' | 'Dismissed';
  severity: string;
  contradiction_type: string;
  explanation: string;
  resolution_note: string;
  contradiction_metadata?: {
    detection_method?: string;
    confidence?: number;
    is_explainable?: boolean;
    explainability_reason?: string;
    hearsay_involved?: boolean;
    safeguard_note?: string;
    source_documents?: Array<{
      side: string;
      evidence_id: string;
      file_name: string;
      source_location: string;
    }>;
  };
  epistemic_category: string;
  is_ai_generated: boolean;
  reviewed_by_id?: string | null;
  reviewed_at?: string | null;
  created_at: string;
}

export interface BackendContradictionDetectionResponse {
  case_id: string;
  scanned_claims: number;
  newly_flagged: number;
  already_recorded: number;
  explained_count: number;
  suppressed_false_positives: number;
  contradictions: BackendContradiction[];
  message: string;
}

export interface BackendContradictionDetail extends BackendContradiction {
  primary_claim: BackendEvidenceClaim;
  conflicting_claim: BackendEvidenceClaim;
  additional_claims: BackendEvidenceClaim[];
}

export interface BackendReportVersion {
  id: string;
  report_id: string;
  case_id: string;
  version_number: number;
  version_label: string;
  headline: string;
  executive_summary: string;
  confidence_assessment: string;
  verified_observations: string;
  extracted_claims_summary: string;
  assumptions: string;
  hypotheses: string;
  speculation: string;
  counter_evidence: string;
  unresolved_questions: string;
  reinvestigation_delta_summary: string;
  structured_sections?: Record<string, unknown>;
  reinvestigation_diff?: Record<string, unknown>;
  created_at: string;
}

export interface BackendReasoningStep {
  id: string;
  case_id: string;
  investigation_id: string;
  step_order: number;
  step_name: string;
  input_references: string[];
  retrieved_evidence_ids: string[];
  processing_result: string;
  explanation: string;
  status: string;
  created_at: string;
}

export interface BackendFullInvestigationRun {
  case_id: string;
  session: BackendInvestigationSession;
  investigation_version_label: string;
  processed_documents_count: number;
  timeline_events_count: number;
  contradictions_flagged: number;
  connected_links_count: number;
  suspects_evaluated: number;
  competing_explanations: Array<Record<string, unknown>>;
  unresolved_questions: string[];
  investigation_summary: string;
  report_id?: string | null;
  report_version_id?: string | null;
  reasoning_steps: BackendReasoningStep[];
  message: string;
}

export interface BackendReinvestigationResponse {
  case_id: string;
  session: BackendInvestigationSession;
  previous_version_id?: string | null;
  previous_version_label: string;
  new_version_id: string;
  new_version_label: string;
  report_id: string;
  new_evidence_ids: string[];
  related_existing_evidence_ids: string[];
  delta_summary: string;
  diff_details: Record<string, unknown>;
  reasoning_steps: BackendReasoningStep[];
  message: string;
}

export interface BackendReport {
  id: string;
  case_id: string;
  created_by_id: string;
  title: string;
  status: string;
  latest_version_number: number;
  active_version_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface BackendReportDetail extends BackendReport {
  active_version?: BackendReportVersion | null;
  versions_count: number;
}

export interface BackendConnectionNode {
  id: string;
  tier: 'actor' | 'event' | 'document';
  category_label: string;
  title: string;
  accent: 'cyan' | 'verified' | 'contradiction' | 'primary';
  rel_title: string;
  rel_description: string;
  supporting_sources: string[];
  linked_to_ids: string[];
}

export interface BackendCaseFinding {
  type: 'Verified Fact' | 'Conflict Detected' | 'Open Question';
  refs: string;
  description: string;
}

export interface ToastNotice {
  id: string;
  tone: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message: string;
}

export interface BackendAgentToolCallRecord {
  step_index: number;
  agent_role: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  status: string;
  latency_ms: number;
  estimated_tokens: number;
  evidence_ids: string[];
  summary: string;
}

export interface BackendCriticVerificationResult {
  passed: boolean;
  iterations_used: number;
  verified_citations: string[];
  rejected_citations: string[];
  prompt_injection_detected: boolean;
  injection_findings: string[];
  epistemic_checks_passed: boolean;
  downgraded_to_inconclusive: boolean;
  critique_notes: string[];
}

export interface BackendAgentStepLog {
  agent_role: string;
  action: string;
  input_summary: string;
  output_summary: string;
  evidence_ids: string[];
  status: string;
  latency_ms: number;
}

export interface BackendAgentRunResponse {
  case_id: string;
  session_id: string;
  version_label: string;
  status: 'COMPLETED' | 'INCONCLUSIVE' | string;
  most_likely_suspect: string | null;
  confidence_label: string;
  epistemic_summary: string;
  verified_facts: string[];
  hypotheses: string[];
  uncertainties: string[];
  citations: Array<{
    evidence_id: string;
    claim_id?: string | null;
    file_name: string;
    source_location: string;
    quoted_excerpt: string;
    citation_section: string;
  }>;
  rejected_citations: string[];
  prompt_injection_blocked: boolean;
  tool_calls: BackendAgentToolCallRecord[];
  critic_result: BackendCriticVerificationResult;
  agent_steps: BackendAgentStepLog[];
  total_latency_ms: number;
  total_estimated_tokens: number;
  estimated_cost_usd: number;
  reasoning_step_count: number;
}
