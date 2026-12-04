import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { SEED_AUDIT_STREAM, SEED_CASES } from '../data/seedCases';
import { useTheme } from './useTheme';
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

const STORAGE_KEY = 'ai_detective_workbench_v1';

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

interface InvestigationWorkspaceContextValue {
  cases: InvestigationCase[];
  auditStream: AuditEntry[];
  activeScreen: ScreenId;
  activeCase: InvestigationCase;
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
  navigateToScreen: (screen: ScreenId, options?: { caseId?: string; evidenceId?: string }) => void;
  saveCase: (payload: SaveCasePayload) => void;
  deleteCase: (caseId: string) => void;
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
  const { isDark, toggleTheme } = useTheme(true);

  const [cases, setCases] = useState<InvestigationCase[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed.cases) && parsed.cases.length > 0) {
          return parsed.cases;
        }
      }
    } catch {
      // fallback to seed cases
    }
    return SEED_CASES;
  });

  const [auditStream, setAuditStream] = useState<AuditEntry[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed.auditStream) && parsed.auditStream.length > 0) {
          return parsed.auditStream;
        }
      }
    } catch {
      // fallback to seed audit stream
    }
    return SEED_AUDIT_STREAM;
  });

  const [activeCaseId, setActiveCaseId] = useState<string>('CASE-002');
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string | null>(null);
  const [globalSearch, setGlobalSearch] = useState<string>('');
  const [evidenceViewMode, setEvidenceViewMode] = useState<'cards' | 'table'>('cards');
  const [showComparisonMatrix, setShowComparisonMatrix] = useState<boolean>(true);
  const [createModalOpen, setCreateModalOpen] = useState<boolean>(false);
  const [editingCase, setEditingCase] = useState<InvestigationCase | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ cases, auditStream }));
    } catch {
      // ignore storage quota errors
    }
  }, [cases, auditStream]);

  const activeScreen = useMemo(
    () => pathnameToScreen(location.pathname),
    [location.pathname]
  );

  const activeCase = useMemo(
    () => cases.find((c) => c.id === activeCaseId) || cases[0],
    [cases, activeCaseId]
  );

  const totalContradictions = useMemo(
    () => cases.reduce((acc, c) => acc + c.conflictsCount, 0),
    [cases]
  );

  const pushAudit = useCallback((entry: Omit<AuditEntry, 'id'>) => {
    setAuditStream((prev) => [{ id: `AUD-${Date.now()}`, ...entry }, ...prev.slice(0, 14)]);
  }, []);

  const navigateToScreen = useCallback(
    (screen: ScreenId, options?: { caseId?: string; evidenceId?: string }) => {
      const targetCaseId = options?.caseId || activeCase.id;
      if (options?.caseId) {
        setActiveCaseId(options.caseId);
      }
      if (options?.evidenceId) {
        setSelectedEvidenceId(options.evidenceId);
      }

      if (screen === 'case-details') {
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
    [activeCase.id, navigate]
  );

  const updateActiveCase = useCallback(
    (updater: (c: InvestigationCase) => InvestigationCase) => {
      setCases((prev) => prev.map((c) => (c.id === activeCase.id ? updater(c) : c)));
    },
    [activeCase.id]
  );

  const saveCase = useCallback(
    (payload: SaveCasePayload) => {
      if (payload.editingId) {
        setCases((prev) =>
          prev.map((c) =>
            c.id === payload.editingId
              ? {
                  ...c,
                  title: payload.title,
                  difficulty: payload.difficulty,
                  description: payload.description,
                  status: payload.status,
                  updatedAt: 'Dec 03, 2026',
                }
              : c
          )
        );
        pushAudit({
          caseId: payload.editingId,
          message: `Updated dossier ${payload.editingId} (${payload.title})`,
          meta: 'Just now · Case Management',
          severity: 'cyan',
        });
      } else {
        const nextNum = cases.length + 1;
        const newId = `CASE-${String(nextNum).padStart(3, '0')}`;
        const template = SEED_CASES[1];
        const created: InvestigationCase = {
          ...template,
          id: newId,
          title: payload.title,
          subtitle: 'Active Forensic Workspace',
          scope: payload.description.slice(0, 56),
          description: payload.description,
          difficulty: payload.difficulty,
          status: payload.status,
          updatedAt: 'Dec 03, 2026',
          extractionProgress: 10,
          docsCount: 0,
          timelineCount: 0,
          suspectsCount: 0,
          conflictsCount: 0,
          findings: [
            {
              type: 'Open Question',
              refs: 'PENDING',
              description:
                'Upload initial forensic documents to populate extracted claims and timeline.',
            },
          ],
          evidence: [],
          uploadQueue: [],
          timeline: [],
          contradictions: [],
          suspects: [],
          connections: [],
          chatHistory: [],
          report: {
            version: 'v0.1',
            updatedAt: 'Dec 03, 2026',
            confidence: 'Initial Draft',
            headline: `${payload.title} — Investigation Dossier`,
            summary: payload.description,
            entities: ['Pending ingestion'],
            evidenceWindowSummary: 'No evidence documents indexed yet.',
            hypothesis: 'Awaiting initial evidence upload and extraction.',
            supportingEvidence: 'None indexed yet.',
            counterEvidence: 'None indexed yet.',
            unresolvedQuestions: '1. Ingest initial evidence logs or witness transcripts.',
          },
          reinvestigation: {
            previousVersion: 'v0.1',
            previousDate: 'Dec 03, 2026',
            previousSummary: '0 documents · 0 contradictions.',
            newEvidenceId: 'EV-001',
            newEvidenceFile: 'Pending_Upload.txt',
            newEvidenceSummary: 'Upload post-report evidence to compute deltas.',
            newRelationships: 'None computed yet.',
            updatedContradictions: 'None computed yet.',
            changedAssessments: 'None computed yet.',
            committed: false,
          },
        };
        setCases((prev) => [created, ...prev]);
        setActiveCaseId(newId);
        pushAudit({
          caseId: newId,
          message: `Created dossier ${newId}: ${payload.title}`,
          meta: 'Just now · New Investigation',
          severity: 'verified',
        });
      }
    },
    [cases.length, pushAudit]
  );

  const deleteCase = useCallback(
    (caseId: string) => {
      setCases((prev) => {
        const remaining = prev.filter((c) => c.id !== caseId);
        if (remaining.length > 0 && activeCaseId === caseId) {
          setActiveCaseId(remaining[0].id);
        }
        return remaining.length > 0 ? remaining : SEED_CASES;
      });
      pushAudit({
        caseId,
        message: `Removed dossier ${caseId}`,
        meta: 'Just now · Archive Action',
        severity: 'warning',
      });
    },
    [activeCaseId, pushAudit]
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
      updateActiveCase((c) => ({
        ...c,
        docsCount: c.docsCount + 1,
        timelineCount: c.timelineCount + events.length,
        extractionProgress: Math.min(100, c.extractionProgress + 6),
        evidence: [doc, ...c.evidence],
        timeline: [...c.timeline, ...events],
        reinvestigation: {
          ...c.reinvestigation,
          newEvidenceId: doc.id,
          newEvidenceFile: doc.fileName,
          newEvidenceSummary: doc.summary,
        },
      }));
      pushAudit({
        caseId: activeCase.id,
        message: `Indexed ${doc.id} (${doc.fileName}) in ${activeCase.id}`,
        meta: `Just now · ${doc.extractedClaims.length} claims, ${events.length} timeline events`,
        severity: 'verified',
      });
    },
    [activeCase.id, pushAudit, updateActiveCase]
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
      updateActiveCase((c) => ({
        ...c,
        conflictsCount: c.conflictsCount + items.length,
        contradictions: [...items, ...c.contradictions],
      }));
      pushAudit({
        caseId: activeCase.id,
        message: `Flagged ${items.length} new contradiction(s) in ${activeCase.id}`,
        meta: 'Just now · Claim Cross-Check',
        severity: 'contradiction',
      });
    },
    [activeCase.id, pushAudit, updateActiveCase]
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
      pushAudit({
        caseId: activeCase.id,
        message: `Re-synthesized Report ${activeCase.report.version} for ${activeCase.id}`,
        meta: 'Just now · Evidence Synthesis',
        severity: 'cyan',
      });
    },
    [activeCase.id, activeCase.report.version, pushAudit, updateActiveCase]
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
    updateActiveCase((c) => {
      const nextVer = 'v1.3';
      return {
        ...c,
        docsCount: c.docsCount + 1,
        contradictions: c.contradictions.map((ct, idx) =>
          idx === 0
            ? {
                ...ct,
                status: 'Possible',
                note: c.reinvestigation.updatedContradictions,
              }
            : ct
        ),
        suspects: c.suspects.map((s, idx) =>
          idx === 0
            ? {
                ...s,
                alibiStatus: 'Verified',
                confidenceAssessment: c.reinvestigation.changedAssessments,
              }
            : s
        ),
        report: {
          ...c.report,
          version: nextVer,
          updatedAt: 'Dec 03, 2026',
          confidence: 'Updated via Reinvestigation (v1.3)',
          hypothesis: `${c.report.hypothesis} Post-report update (${c.reinvestigation.newEvidenceId}): ${c.reinvestigation.changedAssessments}`,
          supportingEvidence: `${c.report.supportingEvidence} Included ${c.reinvestigation.newEvidenceId} (${c.reinvestigation.newEvidenceFile}).`,
        },
        reinvestigation: {
          ...c.reinvestigation,
          committed: true,
        },
      };
    });
    pushAudit({
      caseId: activeCase.id,
      message: `Committed Report v1.3 for ${activeCase.id} with ${activeCase.reinvestigation.newEvidenceId}`,
      meta: 'Just now · Reinvestigation Delta',
      severity: 'cyan',
    });
    navigateToScreen('reports');
  }, [activeCase.id, activeCase.reinvestigation.newEvidenceId, navigateToScreen, pushAudit, updateActiveCase]);

  const exportReportMarkdown = useCallback(() => {
    const r = activeCase.report;
    const md = [
      `# ${r.headline}`,
      `Case: ${activeCase.id} | Report ${r.version} | Confidence: ${r.confidence}`,
      '',
      `## Summary`,
      r.summary,
      '',
      `## Important Entities`,
      ...r.entities.map((e) => `- ${e}`),
      '',
      `## Evidence & Timeline Summary`,
      r.evidenceWindowSummary,
      '',
      `## Working Hypothesis`,
      r.hypothesis,
      '',
      `### Supporting Evidence`,
      r.supportingEvidence,
      '',
      `### Counter-Evidence`,
      r.counterEvidence,
      '',
      `### Unresolved Questions`,
      r.unresolvedQuestions,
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
    cases,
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
    navigateToScreen,
    saveCase,
    deleteCase,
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
