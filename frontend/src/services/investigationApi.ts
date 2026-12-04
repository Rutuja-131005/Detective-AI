import { apiClient } from './apiClient';
import type { InvestigationCase } from '../types/investigation';

export interface HealthResponse {
  status: string;
  ok?: boolean;
  service?: string;
  database?: string;
  pgvector?: boolean;
}

export interface EvidenceExtractionResponse {
  summary: string;
  sourceStatus: string;
  suspect: string;
  location: string;
  extractedClaims: Array<{ text: string; citation: string }>;
  timelineEvents: Array<{
    time: string;
    title: string;
    actor: string;
    location: string;
    verification: string;
  }>;
  entities: string[];
}

export interface ContradictionScanItem {
  suspect: string;
  status: string;
  claimA: string;
  sourceA: string;
  claimB: string;
  sourceB: string;
  explanation: string;
  note: string;
}

export interface InvestigationChatResponse {
  verifiedFacts: string;
  assumptionsAndGaps: string;
  speculation: string;
  citedIds: string[];
}

export interface ReportSynthesisResponse {
  confidence: string;
  summary: string;
  evidenceWindowSummary: string;
  hypothesis: string;
  supportingEvidence: string;
  counterEvidence: string;
  unresolvedQuestions: string;
}

export interface ReinvestigationDeltaResponse {
  newRelationships: string;
  updatedContradictions: string;
  changedAssessments: string;
  updatedHypothesis: string;
  updatedConfidence: string;
}

export const investigationApi = {
  async checkHealth(): Promise<HealthResponse> {
    const { data } = await apiClient.get<HealthResponse>('/health');
    return data;
  },

  async extractEvidence(payload: {
    caseTitle: string;
    fileName: string;
    fileType: string;
    rawContent: string;
  }): Promise<EvidenceExtractionResponse> {
    const { data } = await apiClient.post<EvidenceExtractionResponse>('/evidence/extract', payload);
    return data;
  },

  async scanContradictions(activeCase: InvestigationCase): Promise<ContradictionScanItem[]> {
    const { data } = await apiClient.post<ContradictionScanItem[]>('/investigate/contradictions', {
      caseContext: {
        id: activeCase.id,
        title: activeCase.title,
        evidence: activeCase.evidence,
        timeline: activeCase.timeline,
        existingContradictions: activeCase.contradictions,
      },
    });
    return data;
  },

  async askInvestigationChat(
    activeCase: InvestigationCase,
    question: string
  ): Promise<InvestigationChatResponse> {
    const { data } = await apiClient.post<InvestigationChatResponse>('/investigate/chat', {
      caseContext: {
        id: activeCase.id,
        title: activeCase.title,
        description: activeCase.description,
        evidence: activeCase.evidence,
        timeline: activeCase.timeline,
        contradictions: activeCase.contradictions,
        suspects: activeCase.suspects,
      },
      history: activeCase.chatHistory.map((turn) => ({
        role: turn.role,
        text: turn.role === 'user' ? turn.question || '' : turn.verifiedFacts || '',
      })),
      question,
    });
    return data;
  },

  async synthesizeReport(
    activeCase: InvestigationCase,
    nextVersion: string
  ): Promise<ReportSynthesisResponse> {
    const { data } = await apiClient.post<ReportSynthesisResponse>('/investigate/report', {
      caseContext: {
        id: activeCase.id,
        title: activeCase.title,
        evidence: activeCase.evidence,
        timeline: activeCase.timeline,
        contradictions: activeCase.contradictions,
        suspects: activeCase.suspects,
      },
      nextVersion,
    });
    return data;
  },

  async recomputeReinvestigation(activeCase: InvestigationCase): Promise<ReinvestigationDeltaResponse> {
    const { data } = await apiClient.post<ReinvestigationDeltaResponse>(
      '/investigate/reinvestigate',
      {
        caseContext: {
          id: activeCase.id,
          title: activeCase.title,
          report: activeCase.report,
          contradictions: activeCase.contradictions,
          suspects: activeCase.suspects,
        },
        newEvidence: {
          id: activeCase.reinvestigation.newEvidenceId,
          fileName: activeCase.reinvestigation.newEvidenceFile,
          summary: activeCase.reinvestigation.newEvidenceSummary,
        },
      }
    );
    return data;
  },
};
