import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { SEED_AUDIT_STREAM, SEED_CASES } from '../data/seedCases';
import { backendApi } from '../services/backendApi';
import {
  mapBackendCaseToWorkspaceCase,
  mapDifficultyToBackend,
  mapStatusToBackend,
} from '../services/mappers';
import type {
  BackendAlibiStatus,
  BackendSuspectRisk,
  ToastNotice,
} from '../types/api';
import type {
  AuditEntry,
  CaseDifficulty,
  CaseStatus,
  ChatTurn,
  ContradictionItem,
  EvidenceDoc,
  InvestigationCase,
  ReinvestigationDelta,
  ReportData,
  ScreenId,
  TimelineEvent,
  UploadQueueItem,
} from '../types/investigation';
import { useAuth } from './useAuth';
import { useTheme } from './useTheme';

export type WorkspaceDataMode = 'live' | 'demo';

export const SCREEN_ROUTES: Record<ScreenId, string> = {
  dashboard: '/',
  cases: '/cases',
  'case-details': '/cases',
  'evidence-upload': '/evidence/upload',
  'evidence-explorer': '/evidence',
  timeline: '/timeline',
  contradictions: '/contradictions',
  suspects: '/suspects',
  connections: '/connections',
  chat: '/chat',
  reports: '/reports',
  reinvestigation: '/reinvestigation',
};

export function pathnameToScreen(pathname: string): ScreenId {
  if (pathname === '/' || pathname === '/dashboard') return 'dashboard';
  if (pathname === '/cases') return 'cases';
  if (pathname.startsWith('/cases/')) return 'case-details';
  if (pathname.startsWith('/evidence/upload')) return 'evidence-upload';
  if (pathname.startsWith('/evidence')) return 'evidence-explorer';
  if (pathname.startsWith('/timeline')) return 'timeline';
  if (pathname.startsWith('/contradictions')) return 'contradictions';
  if (pathname.startsWith('/suspects')) return 'suspects';
  if (pathname.startsWith('/connections')) return 'connections';
  if (pathname.startsWith('/chat')) return 'chat';
  if (pathname.startsWith('/reports')) return 'reports';
  if (pathname.startsWith('/reinvestigation')) return 'reinvestigation';
  return 'dashboard';
}

export interface SaveCasePayload {
  editingId?: string;
  title: string;
  difficulty: CaseDifficulty;
  description: string;
  status: CaseStatus;
}

export interface SaveSuspectPayload {
  editingId?: string;
  name: string;
  role: string;
  relationship_to_case?: string;
  risk_label?: BackendSuspectRisk;
  alibi_status?: BackendAlibiStatus;
  alibi_summary?: string;
  supporting_alibi?: string;
  opposing_evidence?: string;
  confidence_assessment?: string;
}

interface InvestigationWorkspaceContextValue {
  dataMode: WorkspaceDataMode;
  enterDemoMode: () => void;
  exitDemoMode: () => void;
  cases: InvestigationCase[];
  isLoadingCases: boolean;
  casesError: string | null;
  refreshCases: () => Promise<void>;
  refreshActiveCaseDetails: (targetCaseId?: string) => Promise<void>;
  auditStream: AuditEntry[];
  activeScreen: ScreenId;
  activeCase: InvestigationCase | null;
  activeCaseId: string;
  setActiveCaseId: (id: string) => void;
  selectedEvidenceId: string | null;
  setSelectedEvidenceId: (id: string | null) => void;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;
  evidenceViewMode: 'cards' | 'table';
  setEvidenceViewMode: (mode: 'cards' | 'table') => void;
  showComparisonMatrix: boolean;
  toggleComparisonMatrix: () => void;
  createModalOpen: boolean;
  openCreateModal: (caseToEdit?: InvestigationCase | null) => void;
  closeCreateModal: () => void;
  editingCase: InvestigationCase | null;
  isDark: boolean;
  toggleTheme: () => void;
  totalContradictions: number;
  toasts: ToastNotice[];
  notify: (notice: Omit<ToastNotice, 'id'>) => void;
  dismissToast: (id: string) => void;
  navigateToScreen: (screen: ScreenId, options?: { caseId?: string; evidenceId?: string }) => void;
  saveCase: (payload: SaveCasePayload) => Promise<InvestigationCase | null>;
  deleteCase: (caseId: string) => Promise<void>;
  saveSuspect: (caseId: string, payload: SaveSuspectPayload) => Promise<boolean>;
  deleteSuspect: (caseId: string, suspectId: string) => Promise<void>;
  addQueueItem: (item: UploadQueueItem) => void;
  updateQueueItem: (id: string, patch: Partial<UploadQueueItem>) => void;
  commitExtractedEvidence: (doc: EvidenceDoc, events: TimelineEvent[]) => void;
  updateContradiction: (id: string, patch: Partial<ContradictionItem>) => void;
  addContradictions: (items: ContradictionItem[]) => void;
  addChatTurns: (userTurn: ChatTurn, assistantTurn: ChatTurn) => void;
  updateReport: (patch: Partial<ReportData>) => void;
  updateDelta: (patch: Partial<ReinvestigationDelta>) => void;
  commitReinvestigation: () => void;
  exportReportMarkdown: () => void;
}

const InvestigationWorkspaceContext = createContext<InvestigationWorkspaceContextValue | null>(
  null
);

export const InvestigationWorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  const { isDark, toggleTheme } = useTheme(true);

  const [dataMode, setDataMode] = useState<WorkspaceDataMode>('live');
  const [cases, setCases] = useState<InvestigationCase[]>([]);
  const [isLoadingCases, setIsLoadingCases] = useState<boolean>(false);
  const [casesError, setCasesError] = useState<string | null>(null);
  const [auditStream, setAuditStream] = useState<AuditEntry[]>([]);
  const [activeCaseId, setActiveCaseId] = useState<string>('');
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string | null>(null);
  const [globalSearch, setGlobalSearch] = useState<string>('');
  const [evidenceViewMode, setEvidenceViewMode] = useState<'cards' | 'table'>('cards');
  const [showComparisonMatrix, setShowComparisonMatrix] = useState<boolean>(true);
  const [createModalOpen, setCreateModalOpen] = useState<boolean>(false);
  const [editingCase, setEditingCase] = useState<InvestigationCase | null>(null);
  const [toasts, setToasts] = useState<ToastNotice[]>([]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const notify = useCallback((notice: Omit<ToastNotice, 'id'>) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [{ id, ...notice }, ...prev.slice(0, 4)]);
    if (notice.tone === 'success' || notice.tone === 'info') {
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 4500);
    }
  }, []);

  const pushAudit = useCallback((entry: Omit<AuditEntry, 'id'>) => {
    setAuditStream((prev) => [{ id: `AUD-${Date.now()}`, ...entry }, ...prev.slice(0, 14)]);
  }, []);

  const hydrateCaseChildren = useCallback(async (caseId: string) => {
    const [caseRes, evRes, susRes, tlRes, ctrRes, rptRes, connRes, findRes] = await Promise.all([
      backendApi.getCase(caseId),
      backendApi.listEvidence(caseId, { page: 1, page_size: 50 }),
      backendApi.listSuspects(caseId, { page: 1, page_size: 50 }),
      backendApi.getTimeline(caseId, { page: 1, page_size: 50 }),
      backendApi.listContradictions(caseId, { page: 1, page_size: 50 }),
      backendApi.listReports(caseId, { page: 1, page_size: 10 }),
      backendApi.getCaseConnections(caseId).catch(() => []),
      backendApi.getCaseFindings(caseId).catch(() => []),
    ]);

    let activeReport = rptRes.items[0] || null;
    let activeVersion = null;
    if (activeReport) {
      try {
        const detail = await backendApi.getReportDetails(caseId, activeReport.id);
        activeReport = detail;
        activeVersion = detail.active_version || null;
      } catch {
        // leave version null if not generated yet
      }
    }

    const mapped = mapBackendCaseToWorkspaceCase(caseRes, {
      evidence: evRes.items,
      suspects: susRes.items,
      timeline: tlRes.items,
      contradictions: ctrRes.items,
      report: activeReport,
      reportVersion: activeVersion,
      connections: connRes,
      findings: findRes,
      docsTotal: evRes.total,
      suspectsTotal: susRes.total,
      timelineTotal: tlRes.total,
      contradictionsTotal: ctrRes.total,
    });

    setCases((prev) => {
      const exists = prev.some((c) => c.id === caseId);
      return exists ? prev.map((c) => (c.id === caseId ? mapped : c)) : [mapped, ...prev];
    });
  }, []);

  const refreshCases = useCallback(async () => {
    if (dataMode === 'demo') {
      setCases(SEED_CASES);
      setAuditStream(SEED_AUDIT_STREAM);
      setCasesError(null);
      return;
    }

    if (!isAuthenticated) {
      setCases([]);
      setAuditStream([]);
      setCasesError(null);
      return;
    }

    setIsLoadingCases(true);
    setCasesError(null);
    try {
      const res = await backendApi.listCases({ page: 1, page_size: 50 });
      const enriched = await Promise.all(
        res.items.map(async (bc) => {
          try {
            const [evRes, susRes, tlRes, ctrRes] = await Promise.all([
              backendApi.listEvidence(bc.id, { page: 1, page_size: 50 }),
              backendApi.listSuspects(bc.id, { page: 1, page_size: 50 }),
              backendApi.getTimeline(bc.id, { page: 1, page_size: 50 }),
              backendApi.listContradictions(bc.id, { page: 1, page_size: 50 }),
            ]);
            return mapBackendCaseToWorkspaceCase(bc, {
              evidence: evRes.items,
              suspects: susRes.items,
              timeline: tlRes.items,
              contradictions: ctrRes.items,
              docsTotal: evRes.total,
              suspectsTotal: susRes.total,
              timelineTotal: tlRes.total,
              contradictionsTotal: ctrRes.total,
            });
          } catch {
            return mapBackendCaseToWorkspaceCase(bc);
          }
        })
      );
      setCases(enriched);
      setActiveCaseId((prev) =>
        prev && enriched.some((c) => c.id === prev) ? prev : enriched[0]?.id || ''
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to load cases from backend.';
      setCasesError(msg);
      setCases([]);
    } finally {
      setIsLoadingCases(false);
    }
  }, [dataMode, isAuthenticated]);

  const refreshActiveCaseDetails = useCallback(
    async (targetCaseId?: string) => {
      const id = targetCaseId || activeCaseId;
      if (!id || dataMode === 'demo' || !isAuthenticated) return;
      try {
        await hydrateCaseChildren(id);
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Unable to refresh case details.';
        notify({ tone: 'error', title: 'Case Sync Failed', message: msg });
      }
    },
    [activeCaseId, dataMode, hydrateCaseChildren, isAuthenticated, notify]
  );

  useEffect(() => {
    if (isAuthenticated && dataMode === 'demo') {
      setDataMode('live');
    }
  }, [isAuthenticated, dataMode]);

  useEffect(() => {
    void refreshCases();
  }, [refreshCases]);

  const enterDemoMode = useCallback(() => {
    setDataMode('demo');
    setCases(SEED_CASES);
    setAuditStream(SEED_AUDIT_STREAM);
    setActiveCaseId(SEED_CASES[1]?.id || SEED_CASES[0]?.id || '');
    notify({
      tone: 'info',
      title: 'Offline Demo Mode Active',
      message: 'Displaying isolated sample dossiers. Sign in to connect to FastAPI.',
    });
  }, [notify]);

  const exitDemoMode = useCallback(() => {
    setDataMode('live');
    setCases([]);
    setAuditStream([]);
    setActiveCaseId('');
  }, []);

  const activeScreen = useMemo(
    () => pathnameToScreen(location.pathname),
    [location.pathname]
  );

  const activeCase = useMemo(
    () => cases.find((c) => c.id === activeCaseId) || cases[0] || null,
    [cases, activeCaseId]
  );

  const totalContradictions = useMemo(
    () => cases.reduce((acc, c) => acc + c.conflictsCount, 0),
    [cases]
  );

  const navigateToScreen = useCallback(
    (screen: ScreenId, options?: { caseId?: string; evidenceId?: string }) => {
      const targetCaseId = options?.caseId || activeCase?.id || '';
      if (options?.caseId) {
        setActiveCaseId(options.caseId);
      }
      if (options?.evidenceId) {
        setSelectedEvidenceId(options.evidenceId);
      }

      if (screen === 'case-details' && targetCaseId) {
        navigate(`/cases/${encodeURIComponent(targetCaseId)}`);
      } else if (screen === 'evidence-explorer' && options?.evidenceId) {
        navigate(`/evidence?id=${encodeURIComponent(options.evidenceId)}`);
      } else {
        navigate(SCREEN_ROUTES[screen]);
      }

      if (typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    },
    [activeCase?.id, navigate]
  );

  const updateActiveCase = useCallback(
    (updater: (c: InvestigationCase) => InvestigationCase) => {
      if (!activeCase) return;
      setCases((prev) => prev.map((c) => (c.id === activeCase.id ? updater(c) : c)));
    },
    [activeCase]
  );

  const saveCase = useCallback(
    async (payload: SaveCasePayload): Promise<InvestigationCase | null> => {
      if (dataMode === 'demo') {
        if (payload.editingId) {
          let updatedCase: InvestigationCase | null = null;
          setCases((prev) =>
            prev.map((c) => {
              if (c.id !== payload.editingId) return c;
              updatedCase = {
                ...c,
                title: payload.title,
                difficulty: payload.difficulty,
                description: payload.description,
                status: payload.status,
              };
              return updatedCase;
            })
          );
          notify({ tone: 'success', title: 'Demo Updated', message: `Updated ${payload.title}` });
          return updatedCase;
        }
        const newId = `DEMO-${String(cases.length + 1).padStart(3, '0')}`;
        const created: InvestigationCase = {
          ...SEED_CASES[1],
          id: newId,
          title: payload.title,
          subtitle: 'Offline Demo Workspace',
          scope: payload.description.slice(0, 60),
          description: payload.description,
          difficulty: payload.difficulty,
          status: payload.status,
          evidence: [],
          suspects: [],
          timeline: [],
          contradictions: [],
          uploadQueue: [],
          docsCount: 0,
          timelineCount: 0,
          suspectsCount: 0,
          conflictsCount: 0,
        };
        setCases((prev) => [created, ...prev]);
        setActiveCaseId(newId);
        notify({ tone: 'success', title: 'Demo Case Created', message: created.title });
        return created;
      }

      try {
        if (payload.editingId) {
          const updated = await backendApi.updateCase(payload.editingId, {
            title: payload.title,
            difficulty: mapDifficultyToBackend(payload.difficulty),
            status: mapStatusToBackend(payload.status),
            description: payload.description,
          });
          await hydrateCaseChildren(updated.id);
          pushAudit({
            caseId: updated.id,
            message: `Updated dossier ${updated.id} (${updated.title})`,
            meta: 'Just now · Case Management',
            severity: 'cyan',
          });
          notify({
            tone: 'success',
            title: 'Case Updated',
            message: `${updated.id} saved to database.`,
          });
          return mapBackendCaseToWorkspaceCase(updated);
        }

        const created = await backendApi.createCase({
          title: payload.title,
          difficulty: mapDifficultyToBackend(payload.difficulty),
          status: mapStatusToBackend(payload.status),
          description: payload.description,
          scope: payload.description.slice(0, 120),
        });
        const mapped = mapBackendCaseToWorkspaceCase(created);
        setCases((prev) => [mapped, ...prev]);
        setActiveCaseId(mapped.id);
        pushAudit({
          caseId: mapped.id,
          message: `Created dossier ${mapped.id}: ${mapped.title}`,
          meta: 'Just now · New Investigation',
          severity: 'verified',
        });
        notify({
          tone: 'success',
          title: 'Case Created',
          message: `Created ${mapped.id} (${mapped.title}).`,
        });
        return mapped;
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Unable to save case.';
        notify({ tone: 'error', title: 'Save Case Failed', message: msg });
        throw err;
      }
    },
    [cases.length, dataMode, hydrateCaseChildren, notify, pushAudit]
  );

  const deleteCase = useCallback(
    async (caseId: string) => {
      if (dataMode === 'live') {
        try {
          await backendApi.deleteCase(caseId);
        } catch (err) {
          const msg = err instanceof Error ? err.message : 'Failed to delete case.';
          notify({ tone: 'error', title: 'Delete Failed', message: msg });
          throw err;
        }
      }

      setCases((prev) => {
        const remaining = prev.filter((c) => c.id !== caseId);
        if (activeCaseId === caseId) {
          setActiveCaseId(remaining[0]?.id || '');
        }
        return remaining;
      });
      pushAudit({
        caseId,
        message: `Removed dossier ${caseId}`,
        meta: 'Just now · Case Management',
        severity: 'warning',
      });
      notify({ tone: 'success', title: 'Case Deleted', message: `Archived ${caseId}.` });
    },
    [activeCaseId, dataMode, notify, pushAudit]
  );

  const saveSuspect = useCallback(
    async (caseId: string, payload: SaveSuspectPayload): Promise<boolean> => {
      if (dataMode === 'demo') {
        notify({
          tone: 'warning',
          title: 'Demo Mode',
          message: 'Sign in to persist suspects to FastAPI.',
        });
        return false;
      }
      try {
        if (payload.editingId) {
          await backendApi.updateSuspect(caseId, payload.editingId, {
            role: payload.role,
            relationship_to_case: payload.relationship_to_case,
            risk_label: payload.risk_label,
            alibi_status: payload.alibi_status,
            alibi_summary: payload.alibi_summary,
            supporting_alibi: payload.supporting_alibi,
            opposing_evidence: payload.opposing_evidence,
            confidence_assessment: payload.confidence_assessment,
          });
          notify({
            tone: 'success',
            title: 'Suspect Updated',
            message: `Updated ${payload.name}.`,
          });
        } else {
          await backendApi.addSuspect(caseId, {
            case_id: caseId,
            name: payload.name,
            role: payload.role,
            relationship_to_case: payload.relationship_to_case || '',
            risk_label: payload.risk_label || 'Unresolved',
            alibi_status: payload.alibi_status || 'Unverified',
            alibi_summary: payload.alibi_summary || '',
            supporting_alibi: payload.supporting_alibi || '',
            opposing_evidence: payload.opposing_evidence || '',
            confidence_assessment: payload.confidence_assessment || '',
          });
          notify({
            tone: 'success',
            title: 'Suspect Added',
            message: `Added ${payload.name} to ${caseId}.`,
          });
        }
        await hydrateCaseChildren(caseId);
        return true;
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Unable to save suspect.';
        notify({ tone: 'error', title: 'Suspect Save Failed', message: msg });
        throw err;
      }
    },
    [dataMode, hydrateCaseChildren, notify]
  );

  const deleteSuspect = useCallback(
    async (caseId: string, suspectId: string) => {
      if (dataMode === 'demo') return;
      try {
        await backendApi.deleteSuspect(caseId, suspectId);
        await hydrateCaseChildren(caseId);
        notify({ tone: 'success', title: 'Suspect Removed', message: `Deleted ${suspectId}.` });
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Unable to delete suspect.';
        notify({ tone: 'error', title: 'Delete Suspect Failed', message: msg });
        throw err;
      }
    },
    [dataMode, hydrateCaseChildren, notify]
  );

  const addQueueItem = useCallback(
    (item: UploadQueueItem) => {
      updateActiveCase((c) => ({
        ...c,
        uploadQueue: [item, ...c.uploadQueue],
      }));
    },
    [updateActiveCase]
  );

  const updateQueueItem = useCallback(
    (id: string, patch: Partial<UploadQueueItem>) => {
      updateActiveCase((c) => ({
        ...c,
        uploadQueue: c.uploadQueue.map((q) => (q.id === id ? { ...q, ...patch } : q)),
      }));
    },
    [updateActiveCase]
  );

  const commitExtractedEvidence = useCallback(
    (doc: EvidenceDoc, events: TimelineEvent[]) => {
      if (!activeCase) return;
      updateActiveCase((c) => ({
        ...c,
        docsCount: c.docsCount + 1,
        timelineCount: c.timelineCount + events.length,
        evidence: [doc, ...c.evidence],
        timeline: [...c.timeline, ...events],
      }));
      pushAudit({
        caseId: activeCase.id,
        message: `Indexed ${doc.id} (${doc.fileName}) in ${activeCase.id}`,
        meta: `Just now · ${doc.extractedClaims.length} claims`,
        severity: 'verified',
      });
    },
    [activeCase, pushAudit, updateActiveCase]
  );

  const updateContradiction = useCallback(
    (id: string, patch: Partial<ContradictionItem>) => {
      updateActiveCase((c) => ({
        ...c,
        contradictions: c.contradictions.map((ct) => (ct.id === id ? { ...ct, ...patch } : ct)),
      }));
    },
    [updateActiveCase]
  );

  const addContradictions = useCallback(
    (items: ContradictionItem[]) => {
      if (!activeCase) return;
      updateActiveCase((c) => ({
        ...c,
        conflictsCount: c.conflictsCount + items.length,
        contradictions: [...items, ...c.contradictions],
      }));
    },
    [activeCase, updateActiveCase]
  );

  const addChatTurns = useCallback(
    (userTurn: ChatTurn, assistantTurn: ChatTurn) => {
      updateActiveCase((c) => ({
        ...c,
        chatHistory: [...c.chatHistory, userTurn, assistantTurn],
      }));
    },
    [updateActiveCase]
  );

  const updateReport = useCallback(
    (patch: Partial<ReportData>) => {
      updateActiveCase((c) => ({
        ...c,
        report: { ...c.report, ...patch },
      }));
    },
    [updateActiveCase]
  );

  const updateDelta = useCallback(
    (patch: Partial<ReinvestigationDelta>) => {
      updateActiveCase((c) => ({
        ...c,
        reinvestigation: { ...c.reinvestigation, ...patch },
      }));
    },
    [updateActiveCase]
  );

  const commitReinvestigation = useCallback(() => {
    if (!activeCase) return;
    updateActiveCase((c) => ({
      ...c,
      reinvestigation: { ...c.reinvestigation, committed: true },
    }));
    navigateToScreen('reports');
  }, [activeCase, navigateToScreen, updateActiveCase]);

  const exportReportMarkdown = useCallback(() => {
    if (!activeCase) return;
    const r = activeCase.report;
    const md = [
      `# ${r.headline}`,
      `Case: ${activeCase.id} | Report ${r.version} | Confidence: ${r.confidence}`,
      '',
      `## Summary`,
      r.summary,
    ].join('\n');

    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activeCase.id}_Report_${r.version}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }, [activeCase]);

  const value: InvestigationWorkspaceContextValue = {
    dataMode,
    enterDemoMode,
    exitDemoMode,
    cases,
    isLoadingCases,
    casesError,
    refreshCases,
    refreshActiveCaseDetails,
    auditStream,
    activeScreen,
    activeCase,
    activeCaseId,
    setActiveCaseId,
    selectedEvidenceId,
    setSelectedEvidenceId,
    globalSearch,
    setGlobalSearch,
    evidenceViewMode,
    setEvidenceViewMode,
    showComparisonMatrix,
    toggleComparisonMatrix: () => setShowComparisonMatrix((v) => !v),
    createModalOpen,
    openCreateModal: (caseToEdit = null) => {
      setEditingCase(caseToEdit);
      setCreateModalOpen(true);
    },
    closeCreateModal: () => {
      setCreateModalOpen(false);
      setEditingCase(null);
    },
    editingCase,
    isDark,
    toggleTheme,
    totalContradictions,
    toasts,
    notify,
    dismissToast,
    navigateToScreen,
    saveCase,
    deleteCase,
    saveSuspect,
    deleteSuspect,
    addQueueItem,
    updateQueueItem,
    commitExtractedEvidence,
    updateContradiction,
    addContradictions,
    addChatTurns,
    updateReport,
    updateDelta,
    commitReinvestigation,
    exportReportMarkdown,
  };

  return (
    <InvestigationWorkspaceContext.Provider value={value}>
      {children}
    </InvestigationWorkspaceContext.Provider>
  );
};

export function useInvestigationWorkspace(): InvestigationWorkspaceContextValue {
  const ctx = useContext(InvestigationWorkspaceContext);
  if (!ctx) {
    throw new Error('useInvestigationWorkspace must be used inside InvestigationWorkspaceProvider');
  }
  return ctx;
}
