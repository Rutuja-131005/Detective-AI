export type ScreenId =
  | 'dashboard'
  | 'cases'
  | 'case-details'
  | 'evidence-upload'
  | 'evidence-explorer'
  | 'timeline'
  | 'contradictions'
  | 'suspects'
  | 'connections'
  | 'chat'
  | 'reports'
  | 'reinvestigation';

export type CaseDifficulty = 'Easy' | 'Medium' | 'Hard';
export type CaseStatus = 'Active' | 'In Review' | 'Closed';

export interface EvidenceClaim {
  text: string;
  citation: string;
}

export interface EvidenceDoc {
  id: string;
  fileName: string;
  fileType: string;
  sourceCategory: string;
  status: 'Verified' | 'Witness Claim' | 'Forensic Assay' | 'Pending';
  summary: string;
  suspect: string;
  location: string;
  date: string;
  rawLines: string[];
  extractedClaims: EvidenceClaim[];
}

export interface UploadQueueItem {
  id: string;
  fileName: string;
  fileType: string;
  progress: number;
  status: 'Completed' | 'Extracting' | 'Error';
  uploadDate: string;
  extractionSummary: string;
  rawContent?: string;
  linkedEvId?: string;
}

export type VerificationStatus =
  | 'verified'
  | 'witness'
  | 'conflicting'
  | 'approximate'
  | 'unknown';

export interface TimelineEvent {
  id: string;
  dateLabel: string;
  timeLabel: string;
  title: string;
  description?: string;
  actor: string;
  peopleInvolved?: string[];
  location: string;
  verification: VerificationStatus;
  evidenceId: string;
  evidenceIds?: string[];
  sourceLocations?: string[];
  occurredAt?: string | null;
  occurredEndAt?: string | null;
  originalTimestamp?: string;
  timezoneName?: string | null;
  timestampCertainty?: 'exact' | 'approximate' | 'missing' | 'conflicting';
  orderingUncertain?: boolean;
  orderingNote?: string;
  ambiguousWithEventIds?: string[];
  contradictionId?: string;
}

export interface ContradictionItem {
  id: string;
  suspect: string;
  status: 'Potential' | 'Confirmed' | 'Unresolved' | 'Explained' | 'Possible' | 'Resolved';
  category?: string;
  severity?: string;
  claimA: string;
  sourceA: string;
  claimB: string;
  sourceB: string;
  explanation: string;
  note: string;
  safeguardNote?: string;
  hearsayInvolved?: boolean;
  detectionMethod?: string;
}

export interface SuspectProfile {
  id: string;
  name: string;
  role: string;
  relationship: string;
  riskLabel: 'Unresolved' | 'Low-Moderate' | 'Low' | 'Elevated';
  bio: string;
  motive: string;
  opportunity: string;
  alibiSummary: string;
  alibiStatus: 'Verified' | 'Disputed' | 'Unverified';
  conflictsCount: number;
  supportingAlibi: string;
  opposingEvidence: string;
  confidenceAssessment: string;
}

export interface ConnectionNode {
  id: string;
  tier: 'actor' | 'event' | 'document';
  categoryLabel: string;
  title: string;
  subtitle: string;
  accent: 'cyan' | 'primary' | 'verified' | 'contradiction' | 'neutral';
  relTitle: string;
  relDescription: string;
  supportingSources: string[];
  linkedToIds: string[];
}

export interface ChatTurn {
  id: string;
  role: 'user' | 'assistant';
  author: string;
  question?: string;
  verifiedFacts?: string;
  assumptionsAndGaps?: string;
  speculation?: string;
  citedIds?: string[];
  timestamp: string;
}

export interface ReportData {
  version: string;
  updatedAt: string;
  confidence: string;
  headline: string;
  summary: string;
  entities: string[];
  evidenceWindowSummary: string;
  hypothesis: string;
  supportingEvidence: string;
  counterEvidence: string;
  unresolvedQuestions: string;
}

export interface ReinvestigationDelta {
  previousVersion: string;
  previousDate: string;
  previousSummary: string;
  newEvidenceId: string;
  newEvidenceFile: string;
  newEvidenceSummary: string;
  newRelationships: string;
  updatedContradictions: string;
  changedAssessments: string;
  committed: boolean;
}

export interface CaseFinding {
  type: 'Verified Fact' | 'Conflict Detected' | 'Open Question';
  refs: string;
  description: string;
}

export interface InvestigationCase {
  id: string;
  title: string;
  subtitle: string;
  scope: string;
  description: string;
  difficulty: CaseDifficulty;
  status: CaseStatus;
  updatedAt: string;
  extractionProgress: number;
  docsCount: number;
  timelineCount: number;
  suspectsCount: number;
  conflictsCount: number;
  findings: CaseFinding[];
  evidence: EvidenceDoc[];
  uploadQueue: UploadQueueItem[];
  timeline: TimelineEvent[];
  contradictions: ContradictionItem[];
  suspects: SuspectProfile[];
  connections: ConnectionNode[];
  chatHistory: ChatTurn[];
  report: ReportData;
  reinvestigation: ReinvestigationDelta;
}

export interface AuditEntry {
  id: string;
  caseId: string;
  message: string;
  meta: string;
  severity: 'contradiction' | 'verified' | 'warning' | 'cyan';
  highlightRef?: string;
}
