import { apiClient } from './apiClient';
import type {
  AuthUser,
  BackendAlibiStatus,
  BackendCase,
  BackendCaseDifficulty,
  BackendCaseFinding,
  BackendCaseStatus,
  BackendConnectionNode,
  BackendContradiction,
  BackendContradictionDetail,
  BackendContradictionDetectionResponse,
  BackendEventSourceEvidence,
  BackendEvidence,
  BackendEvidenceContent,
  BackendEvidenceProcessingResult,
  BackendEvidenceUploadBatch,
  BackendAgentRunResponse,
  BackendFullInvestigationRun,
  BackendInvestigationAnswer,
  BackendInvestigationSession,
  BackendInvestigationStatus,
  BackendReinvestigationResponse,
  BackendReport,
  BackendReportDetail,
  BackendReportVersion,
  BackendSuspect,
  BackendSuspectAssessment,
  BackendSuspectEvaluationBatch,
  BackendSuspectRisk,
  BackendTimelineEvent,
  BackendTimelineGrouped,
  PaginatedResponse,
  SelfRegisterRole,
  TokenResponse,
} from '../types/api';

export const backendApi = {
  // 1. Authentication
  async register(payload: {
    email: string;
    username: string;
    full_name: string;
    password: string;
    role: SelfRegisterRole;
  }): Promise<TokenResponse> {
    const { data } = await apiClient.post<TokenResponse>('/auth/register', payload);
    return data;
  },

  async login(payload: { identifier: string; password: string }): Promise<TokenResponse> {
    const { data } = await apiClient.post<TokenResponse>('/auth/login', payload);
    return data;
  },

  async logout(): Promise<{ ok: boolean; message: string }> {
    const { data } = await apiClient.post<{ ok: boolean; message: string }>('/auth/logout');
    return data;
  },

  async getMe(): Promise<AuthUser> {
    const { data } = await apiClient.get<AuthUser>('/auth/me');
    return data;
  },

  // 2. Cases
  async listCases(params?: {
    page?: number;
    page_size?: number;
    status?: BackendCaseStatus;
    difficulty?: BackendCaseDifficulty;
    search?: string;
  }): Promise<PaginatedResponse<BackendCase>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendCase>>('/cases', { params });
    return data;
  },

  async createCase(payload: {
    id?: string;
    title: string;
    subtitle?: string;
    scope?: string;
    description?: string;
    difficulty?: BackendCaseDifficulty;
    status?: BackendCaseStatus;
  }): Promise<BackendCase> {
    const { data } = await apiClient.post<BackendCase>('/cases', payload);
    return data;
  },

  async getCase(caseId: string): Promise<BackendCase> {
    const { data } = await apiClient.get<BackendCase>(`/cases/${encodeURIComponent(caseId)}`);
    return data;
  },

  async updateCase(
    caseId: string,
    payload: Partial<{
      title: string;
      subtitle: string;
      scope: string;
      description: string;
      difficulty: BackendCaseDifficulty;
      status: BackendCaseStatus;
      extraction_progress: number;
    }>
  ): Promise<BackendCase> {
    const { data } = await apiClient.patch<BackendCase>(
      `/cases/${encodeURIComponent(caseId)}`,
      payload
    );
    return data;
  },

  async deleteCase(caseId: string): Promise<void> {
    await apiClient.delete(`/cases/${encodeURIComponent(caseId)}`);
  },

  async getCaseConnections(caseId: string): Promise<BackendConnectionNode[]> {
    const { data } = await apiClient.get<BackendConnectionNode[]>(
      `/cases/${encodeURIComponent(caseId)}/connections`
    );
    return data;
  },

  async getCaseFindings(caseId: string): Promise<BackendCaseFinding[]> {
    const { data } = await apiClient.get<BackendCaseFinding[]>(
      `/cases/${encodeURIComponent(caseId)}/findings`
    );
    return data;
  },

  // 3. Suspects
  async listSuspects(
    caseId: string,
    params?: {
      page?: number;
      page_size?: number;
      alibi_status?: BackendAlibiStatus;
      risk_label?: BackendSuspectRisk;
      search?: string;
    }
  ): Promise<PaginatedResponse<BackendSuspect>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendSuspect>>(
      `/cases/${encodeURIComponent(caseId)}/suspects`,
      { params }
    );
    return data;
  },

  async addSuspect(
    caseId: string,
    payload: {
      case_id: string;
      name: string;
      role: string;
      relationship_to_case?: string;
      risk_label?: BackendSuspectRisk;
      bio?: string;
      motive?: string;
      opportunity?: string;
      alibi_summary?: string;
      alibi_status?: BackendAlibiStatus;
      supporting_alibi?: string;
      opposing_evidence?: string;
      confidence_assessment?: string;
    }
  ): Promise<BackendSuspect> {
    const { data } = await apiClient.post<BackendSuspect>(
      `/cases/${encodeURIComponent(caseId)}/suspects`,
      payload
    );
    return data;
  },

  async updateSuspect(
    caseId: string,
    suspectId: string,
    payload: Partial<{
      role: string;
      relationship_to_case: string;
      risk_label: BackendSuspectRisk;
      alibi_summary: string;
      alibi_status: BackendAlibiStatus;
      supporting_alibi: string;
      opposing_evidence: string;
      confidence_assessment: string;
    }>
  ): Promise<BackendSuspect> {
    const { data } = await apiClient.patch<BackendSuspect>(
      `/cases/${encodeURIComponent(caseId)}/suspects/${encodeURIComponent(suspectId)}`,
      payload
    );
    return data;
  },

  async deleteSuspect(caseId: string, suspectId: string): Promise<void> {
    await apiClient.delete(
      `/cases/${encodeURIComponent(caseId)}/suspects/${encodeURIComponent(suspectId)}`
    );
  },

  async evaluateSuspects(
    caseId: string,
    payload?: {
      suspect_ids?: string[];
      investigation_session_id?: string;
      report_version_id?: string;
      investigation_version_label?: string;
    }
  ): Promise<BackendSuspectEvaluationBatch> {
    const { data } = await apiClient.post<BackendSuspectEvaluationBatch>(
      `/cases/${encodeURIComponent(caseId)}/suspects/evaluate`,
      payload || {}
    );
    return data;
  },

  async listSuspectAssessments(
    caseId: string,
    suspectId: string
  ): Promise<BackendSuspectAssessment[]> {
    const { data } = await apiClient.get<BackendSuspectAssessment[]>(
      `/cases/${encodeURIComponent(caseId)}/suspects/${encodeURIComponent(suspectId)}/assessments`
    );
    return data;
  },

  // 4. Evidence
  async uploadEvidenceFiles(
    caseId: string,
    files: File[],
    options?: {
      source_category?: string;
      verification_status?: string;
      suspect?: string;
      location?: string;
      onProgress?: (percent: number) => void;
    }
  ): Promise<BackendEvidenceUploadBatch> {
    const formData = new FormData();
    for (const file of files) {
      formData.append('files', file);
    }
    if (options?.source_category) formData.append('source_category', options.source_category);
    if (options?.verification_status) {
      formData.append('verification_status', options.verification_status);
    }
    if (options?.suspect) formData.append('suspect', options.suspect);
    if (options?.location) formData.append('location', options.location);

    const { data } = await apiClient.post<BackendEvidenceUploadBatch>(
      `/cases/${encodeURIComponent(caseId)}/evidence/upload`,
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (evt) => {
          if (evt.total && options?.onProgress) {
            options.onProgress(Math.round((evt.loaded * 100) / evt.total));
          }
        },
      }
    );
    return data;
  },

  async listEvidence(
    caseId: string,
    params?: {
      page?: number;
      page_size?: number;
      verification_status?: string;
      file_type?: string;
      source_category?: string;
      search?: string;
    }
  ): Promise<PaginatedResponse<BackendEvidence>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendEvidence>>(
      `/cases/${encodeURIComponent(caseId)}/evidence`,
      { params }
    );
    return data;
  },

  async getEvidenceContent(caseId: string, evidenceId: string): Promise<BackendEvidenceContent> {
    const { data } = await apiClient.get<BackendEvidenceContent>(
      `/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(evidenceId)}/content`
    );
    return data;
  },

  async downloadEvidenceBlob(caseId: string, evidenceId: string): Promise<Blob> {
    const { data } = await apiClient.get<Blob>(
      `/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(evidenceId)}/download`,
      { responseType: 'blob' }
    );
    return data;
  },

  async deleteEvidence(caseId: string, evidenceId: string): Promise<void> {
    await apiClient.delete(
      `/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(evidenceId)}`
    );
  },

  async processEvidence(
    caseId: string,
    evidenceId: string,
    force = false
  ): Promise<BackendEvidenceProcessingResult> {
    const { data } = await apiClient.post<BackendEvidenceProcessingResult>(
      `/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(evidenceId)}/process`,
      null,
      { params: { force } }
    );
    return data;
  },

  // 5. Investigations
  async listInvestigations(
    caseId: string,
    params?: { page?: number; page_size?: number }
  ): Promise<PaginatedResponse<BackendInvestigationSession>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendInvestigationSession>>(
      `/cases/${encodeURIComponent(caseId)}/investigations`,
      { params }
    );
    return data;
  },

  async startInvestigation(
    caseId: string,
    payload: { title: string; session_type?: string; context_summary?: string }
  ): Promise<BackendInvestigationSession> {
    const { data } = await apiClient.post<BackendInvestigationSession>(
      `/cases/${encodeURIComponent(caseId)}/investigations`,
      payload
    );
    return data;
  },

  async getInvestigationStatus(
    caseId: string,
    sessionId: string
  ): Promise<BackendInvestigationStatus> {
    const { data } = await apiClient.get<BackendInvestigationStatus>(
      `/cases/${encodeURIComponent(caseId)}/investigations/${encodeURIComponent(sessionId)}/status`
    );
    return data;
  },

  async submitQuestion(
    caseId: string,
    sessionId: string,
    questionText: string
  ): Promise<{
    qa: BackendInvestigationAnswer;
    answer_status: string;
    ai_engine_status: string;
    message: string;
  }> {
    const { data } = await apiClient.post(
      `/cases/${encodeURIComponent(caseId)}/investigations/${encodeURIComponent(sessionId)}/questions`,
      { question_text: questionText }
    );
    return data;
  },

  async getInvestigationAnswers(
    caseId: string,
    sessionId: string,
    params?: { page?: number; page_size?: number }
  ): Promise<PaginatedResponse<BackendInvestigationAnswer>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendInvestigationAnswer>>(
      `/cases/${encodeURIComponent(caseId)}/investigations/${encodeURIComponent(sessionId)}/answers`,
      { params }
    );
    return data;
  },

  // 6. Timeline
  async getTimeline(
    caseId: string,
    params?: {
      page?: number;
      page_size?: number;
      start_date?: string;
      end_date?: string;
      date_label?: string;
      verification_status?: string;
      actor?: string;
      location?: string;
    }
  ): Promise<PaginatedResponse<BackendTimelineEvent>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendTimelineEvent>>(
      `/cases/${encodeURIComponent(caseId)}/timeline`,
      { params }
    );
    return data;
  },

  async getGroupedTimeline(
    caseId: string,
    params?: {
      start_date?: string;
      end_date?: string;
      date_label?: string;
      verification_status?: string;
      actor?: string;
      location?: string;
    }
  ): Promise<BackendTimelineGrouped> {
    const { data } = await apiClient.get<BackendTimelineGrouped>(
      `/cases/${encodeURIComponent(caseId)}/timeline/grouped`,
      { params }
    );
    return data;
  },

  async rebuildTimeline(caseId: string): Promise<BackendTimelineGrouped> {
    const { data } = await apiClient.post<BackendTimelineGrouped>(
      `/cases/${encodeURIComponent(caseId)}/timeline/rebuild`
    );
    return data;
  },

  async getEventSourceEvidence(
    caseId: string,
    eventId: string
  ): Promise<BackendEventSourceEvidence> {
    const { data } = await apiClient.get<BackendEventSourceEvidence>(
      `/cases/${encodeURIComponent(caseId)}/timeline/events/${encodeURIComponent(eventId)}/evidence`
    );
    return data;
  },

  // 7. Contradictions
  async listContradictions(
    caseId: string,
    params?: {
      page?: number;
      page_size?: number;
      status?: string;
      severity?: string;
      suspect_name?: string;
    }
  ): Promise<PaginatedResponse<BackendContradiction>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendContradiction>>(
      `/cases/${encodeURIComponent(caseId)}/contradictions`,
      { params }
    );
    return data;
  },

  async getContradictionDetails(
    caseId: string,
    contradictionId: string
  ): Promise<BackendContradictionDetail> {
    const { data } = await apiClient.get<BackendContradictionDetail>(
      `/cases/${encodeURIComponent(caseId)}/contradictions/${encodeURIComponent(contradictionId)}`
    );
    return data;
  },

  async updateContradictionVerification(
    caseId: string,
    contradictionId: string,
    payload: { status: string; mark_human_verified?: boolean }
  ): Promise<BackendContradiction> {
    const { data } = await apiClient.patch<BackendContradiction>(
      `/cases/${encodeURIComponent(caseId)}/contradictions/${encodeURIComponent(contradictionId)}/verification`,
      payload
    );
    return data;
  },

  async addContradictionNote(
    caseId: string,
    contradictionId: string,
    payload: { note: string; append?: boolean }
  ): Promise<BackendContradiction> {
    const { data } = await apiClient.post<BackendContradiction>(
      `/cases/${encodeURIComponent(caseId)}/contradictions/${encodeURIComponent(contradictionId)}/notes`,
      payload
    );
    return data;
  },

  async detectContradictions(
    caseId: string,
    options?: { use_semantic?: boolean; clock_drift_minutes?: number }
  ): Promise<BackendContradictionDetectionResponse> {
    const { data } = await apiClient.post<BackendContradictionDetectionResponse>(
      `/cases/${encodeURIComponent(caseId)}/contradictions/detect`,
      null,
      { params: options }
    );
    return data;
  },

  // 8. Reports
  async generateReport(
    caseId: string,
    payload: { report_id?: string; title?: string; session_id?: string }
  ): Promise<{
    report: BackendReport;
    version: BackendReportVersion;
    generation_status: string;
    message: string;
  }> {
    const { data } = await apiClient.post(
      `/cases/${encodeURIComponent(caseId)}/reports/generate`,
      payload
    );
    return data;
  },

  async listReports(
    caseId: string,
    params?: { page?: number; page_size?: number; status?: string }
  ): Promise<PaginatedResponse<BackendReport>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendReport>>(
      `/cases/${encodeURIComponent(caseId)}/reports`,
      { params }
    );
    return data;
  },

  async getReportDetails(caseId: string, reportId: string): Promise<BackendReportDetail> {
    const { data } = await apiClient.get<BackendReportDetail>(
      `/cases/${encodeURIComponent(caseId)}/reports/${encodeURIComponent(reportId)}`
    );
    return data;
  },

  async listReportVersions(
    caseId: string,
    reportId: string,
    params?: { page?: number; page_size?: number }
  ): Promise<PaginatedResponse<BackendReportVersion>> {
    const { data } = await apiClient.get<PaginatedResponse<BackendReportVersion>>(
      `/cases/${encodeURIComponent(caseId)}/reports/${encodeURIComponent(reportId)}/versions`,
      { params }
    );
    return data;
  },

  async exportReportMarkdown(caseId: string, reportId: string, versionNumber?: number): Promise<Blob> {
    const { data } = await apiClient.get<Blob>(
      `/cases/${encodeURIComponent(caseId)}/reports/${encodeURIComponent(reportId)}/export`,
      { params: { format: 'markdown', version_number: versionNumber }, responseType: 'blob' }
    );
    return data;
  },

  async exportReportPdf(caseId: string, reportId: string, versionNumber?: number): Promise<Blob> {
    const { data } = await apiClient.get<Blob>(
      `/cases/${encodeURIComponent(caseId)}/reports/${encodeURIComponent(reportId)}/export`,
      { params: { format: 'pdf', version_number: versionNumber }, responseType: 'blob' }
    );
    return data;
  },

  async synthesizeReport(
    caseId: string,
    payload: { report_id?: string; title?: string; session_id?: string }
  ): Promise<{
    report: BackendReport;
    version: BackendReportVersion;
    generation_status: string;
    message: string;
  }> {
    const { data } = await apiClient.post(
      `/cases/${encodeURIComponent(caseId)}/reports/synthesize`,
      payload
    );
    return data;
  },

  async runFullInvestigation(
    caseId: string,
    payload?: { title?: string; report_title?: string; use_semantic_contradictions?: boolean; generate_report?: boolean }
  ): Promise<BackendFullInvestigationRun> {
    const { data } = await apiClient.post<BackendFullInvestigationRun>(
      `/cases/${encodeURIComponent(caseId)}/investigations/run`,
      payload || {}
    );
    return data;
  },

  async runAgentInvestigation(
    caseId: string,
    payload?: {
      question?: string;
      max_iterations?: number;
      include_timeline?: boolean;
      include_contradictions?: boolean;
      include_connections?: boolean;
      include_suspects?: boolean;
    }
  ): Promise<BackendAgentRunResponse> {
    const { data } = await apiClient.post<BackendAgentRunResponse>(
      `/cases/${encodeURIComponent(caseId)}/investigations/agent-run`,
      payload || { max_iterations: 2 }
    );
    return data;
  },

  async runReinvestigation(
    caseId: string,
    payload?: { new_evidence_ids?: string[]; report_id?: string; title?: string }
  ): Promise<BackendReinvestigationResponse> {
    const { data } = await apiClient.post<BackendReinvestigationResponse>(
      `/cases/${encodeURIComponent(caseId)}/investigations/reinvestigate`,
      payload || {}
    );
    return data;
  },
};
