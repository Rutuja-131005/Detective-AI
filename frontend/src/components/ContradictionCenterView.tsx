import React, { useEffect, useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import { mapBackendContradiction } from '../services/mappers';
import type { BackendContradictionDetail, ToastNotice } from '../types/api';
import type { ContradictionItem, InvestigationCase, ScreenId } from '../types/investigation';
import {
  EmptyStatePanel,
  ErrorBanner,
  LoadingPanel,
  PendingAnalysisBadge,
} from './StatusFeedback';

interface ContradictionCenterViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  onUpdateContradiction: (id: string, patch: Partial<ContradictionItem>) => void;
  onAddContradictions: (items: ContradictionItem[]) => void;
  onRefreshCase?: (caseId: string) => Promise<void>;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

export const ContradictionCenterView: React.FC<ContradictionCenterViewProps> = ({
  activeCase,
  dataMode = 'live',
  onUpdateContradiction,
  onRefreshCase,
  onNotify,
  onNavigate,
}) => {
  const [contradictions, setContradictions] = useState<ContradictionItem[]>(activeCase.contradictions);
  const [detailsMap, setDetailsMap] = useState<Record<string, BackendContradictionDetail>>({});
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [isLoading, setIsLoading] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  const [noteInputs, setNoteInputs] = useState<Record<string, string>>({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [isScanning, setIsScanning] = useState(false);
  const [scanSummary, setScanSummary] = useState<string | null>(null);

  useEffect(() => {
    if (dataMode === 'demo') {
      setContradictions(
        statusFilter === 'ALL'
          ? activeCase.contradictions
          : activeCase.contradictions.filter((c) => c.status === statusFilter)
      );
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    setScanError(null);

    backendApi
      .listContradictions(activeCase.id, {
        page: 1,
        page_size: 50,
        status: statusFilter === 'ALL' ? undefined : statusFilter,
      })
      .then(async (res) => {
        if (cancelled) return;
        const mapped = res.items.map(mapBackendContradiction);
        setContradictions(mapped);

        const detailEntries = await Promise.all(
          res.items.map(async (ct) => {
            try {
              const det = await backendApi.getContradictionDetails(activeCase.id, ct.id);
              return [ct.id, det] as const;
            } catch {
              return null;
            }
          })
        );
        if (!cancelled) {
          const nextMap: Record<string, BackendContradictionDetail> = {};
          detailEntries.forEach((entry) => {
            if (entry) nextMap[entry[0]] = entry[1];
          });
          setDetailsMap(nextMap);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setScanError(err instanceof Error ? err.message : 'Unable to load contradictions.');
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeCase.id, activeCase.contradictions, dataMode, statusFilter]);

  const handleStatusChange = async (
    ct: ContradictionItem,
    nextStatus: ContradictionItem['status']
  ) => {
    if (dataMode === 'demo') {
      onUpdateContradiction(ct.id, { status: nextStatus });
      return;
    }

    setSavingId(ct.id);
    try {
      const updated = await backendApi.updateContradictionVerification(activeCase.id, ct.id, {
        status: nextStatus,
        mark_human_verified: nextStatus === 'Confirmed',
      });
      const mapped = mapBackendContradiction(updated);
      setContradictions((prev) => prev.map((item) => (item.id === ct.id ? mapped : item)));
      onUpdateContradiction(ct.id, { status: mapped.status });
      await onRefreshCase?.(activeCase.id);
      onNotify?.({
        tone: 'success',
        title: 'Verification Updated',
        message: `${ct.id} marked as ${nextStatus}.`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to update verification status.';
      setScanError(msg);
      onNotify?.({ tone: 'error', title: 'Update Failed', message: msg });
    } finally {
      setSavingId(null);
    }
  };

  const handleRunDetectionScan = async () => {
    if (dataMode === 'demo') {
      setScanSummary('Demo mode displays sample contradictions. Sign in to run live detection.');
      return;
    }
    setIsScanning(true);
    setScanError(null);
    setScanSummary(null);
    try {
      const res = await backendApi.detectContradictions(activeCase.id);
      const mapped = res.contradictions.map(mapBackendContradiction);
      setContradictions(mapped);
      setScanSummary(res.message);

      const detailEntries = await Promise.all(
        res.contradictions.map(async (ct) => {
          try {
            const det = await backendApi.getContradictionDetails(activeCase.id, ct.id);
            return [ct.id, det] as const;
          } catch {
            return null;
          }
        })
      );
      const nextMap: Record<string, BackendContradictionDetail> = {};
      detailEntries.forEach((entry) => {
        if (entry) nextMap[entry[0]] = entry[1];
      });
      setDetailsMap(nextMap);
      await onRefreshCase?.(activeCase.id);
      onNotify?.({
        tone: res.newly_flagged > 0 ? 'warning' : 'success',
        title: 'Contradiction Scan Complete',
        message: res.message,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to run contradiction detection.';
      setScanError(msg);
      onNotify?.({ tone: 'error', title: 'Scan Failed', message: msg });
    } finally {
      setIsScanning(false);
    }
  };

  const handleAddNote = async (ctId: string) => {
    const noteText = (noteInputs[ctId] || '').trim();
    if (!noteText) {
      setScanError('Investigator note cannot be empty.');
      return;
    }
    if (dataMode === 'demo') {
      onUpdateContradiction(ctId, { note: noteText });
      setNoteInputs((prev) => ({ ...prev, [ctId]: '' }));
      return;
    }

    setSavingId(ctId);
    setScanError(null);
    try {
      const updated = await backendApi.addContradictionNote(activeCase.id, ctId, {
        note: noteText,
        append: true,
      });
      const mapped = mapBackendContradiction(updated);
      setContradictions((prev) => prev.map((item) => (item.id === ctId ? mapped : item)));
      setNoteInputs((prev) => ({ ...prev, [ctId]: '' }));
      onNotify?.({
        tone: 'success',
        title: 'Note Added',
        message: `Saved investigator note on ${ctId}.`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to save note.';
      setScanError(msg);
      onNotify?.({ tone: 'error', title: 'Save Note Failed', message: msg });
    } finally {
      setSavingId(null);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-gutter-sm">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            Discrepancy Matrix · {activeCase.id}
          </span>
          <h1 className="font-headline text-headline-lg">Contradiction Center</h1>
        </div>
        <div className="flex items-center gap-gutter-sm flex-wrap">
          <select
            aria-label="Filter contradictions by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
          >
            <option value="ALL">All Classifications</option>
            <option value="Confirmed">Confirmed</option>
            <option value="Potential">Potential</option>
            <option value="Unresolved">Unresolved</option>
            <option value="Explained">Explained</option>
            <option value="Possible">Possible (Legacy)</option>
            <option value="Resolved">Resolved</option>
          </select>
          {dataMode === 'live' ? (
            <button
              type="button"
              disabled={isScanning}
              onClick={() => void handleRunDetectionScan()}
              className="px-3 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-sm disabled:opacity-60"
            >
              {isScanning ? 'Scanning Claims...' : 'Run Discrepancy Scan'}
            </button>
          ) : (
            <PendingAnalysisBadge label="Demo Sandbox Mode" />
          )}
        </div>
      </div>

      {scanSummary && (
        <div className="p-3 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-cyan-accent/40 font-body text-body-sm">
          {scanSummary}
        </div>
      )}

      {scanError && <ErrorBanner message={scanError} onDismiss={() => setScanError(null)} />}

      {isLoading ? (
        <LoadingPanel label="Loading contradictions..." />
      ) : contradictions.length === 0 ? (
        <EmptyStatePanel
          icon="compare_arrows"
          title="No Contradictions Flagged"
          description="No cross-claim discrepancies match the current filter, or AI discrepancy scanning is pending engine execution."
        />
      ) : (
        contradictions.map((ct) => {
          const detail = detailsMap[ct.id];
          const claimAText = detail?.primary_claim?.claim_text || ct.claimA;
          const claimASourceDoc = detail?.primary_claim?.evidence_document_id || ct.sourceA;
          const claimALoc = detail?.primary_claim?.source_location_label || '';
          const claimBText = detail?.conflicting_claim?.claim_text || ct.claimB;
          const claimBSourceDoc = detail?.conflicting_claim?.evidence_document_id || ct.sourceB;
          const claimBLoc = detail?.conflicting_claim?.source_location_label || '';

          return (
            <article
              key={ct.id}
              className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md"
            >
              <header className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-gutter-sm">
                  <span className="font-mono text-mono-md text-light-primary dark:text-dark-primary">
                    {ct.id}
                  </span>
                  <span className="font-title text-title-md">{ct.suspect}</span>
                  {ct.category && (
                    <span className="px-2 py-0.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm">
                      {ct.category}
                    </span>
                  )}
                  {ct.hearsayInvolved && (
                    <span className="px-2 py-0.5 rounded-sm bg-warning/15 text-warning font-mono text-mono-sm">
                      Hearsay Involved
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <select
                    aria-label={`Status for ${ct.id}`}
                    disabled={savingId === ct.id}
                    value={ct.status}
                    onChange={(e) =>
                      void handleStatusChange(ct, e.target.value as ContradictionItem['status'])
                    }
                    className={`px-2 py-0.5 rounded-sm font-label text-label-sm border-0 cursor-pointer ${
                      ct.status === 'Confirmed'
                        ? 'bg-contradiction-container text-on-contradiction-container'
                        : ct.status === 'Potential' || ct.status === 'Possible' || ct.status === 'Unresolved'
                        ? 'bg-warning-container text-on-warning-container'
                        : 'bg-verified-container text-on-verified-container'
                    }`}
                  >
                    <option value="Confirmed">Confirmed</option>
                    <option value="Potential">Potential</option>
                    <option value="Unresolved">Unresolved</option>
                    <option value="Explained">Explained</option>
                    <option value="Possible">Possible</option>
                    <option value="Resolved">Resolved</option>
                  </select>
                </div>
              </header>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
                <div className="p-3.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
                  <div className="flex justify-between font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1">
                    <span>Claim A {claimALoc ? `(${claimALoc})` : ''}</span>
                    <button
                      type="button"
                      onClick={() => onNavigate('evidence-explorer', { evidenceId: claimASourceDoc })}
                      className="text-light-primary dark:text-dark-primary hover:underline"
                    >
                      {claimASourceDoc}
                    </button>
                  </div>
                  <p className="font-body text-body-sm">{claimAText}</p>
                </div>

                <div className="p-3.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
                  <div className="flex justify-between font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1">
                    <span>Claim B {claimBLoc ? `(${claimBLoc})` : ''}</span>
                    <button
                      type="button"
                      onClick={() => onNavigate('evidence-explorer', { evidenceId: claimBSourceDoc })}
                      className="text-light-primary dark:text-dark-primary hover:underline"
                    >
                      {claimBSourceDoc}
                    </button>
                  </div>
                  <p className="font-body text-body-sm">{claimBText}</p>
                </div>
              </div>

              <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                <strong>Conflict Explanation:</strong> {ct.explanation}
              </p>
              {ct.safeguardNote && (
                <p className="font-body text-body-sm text-warning">
                  <strong>Forensic Safeguard:</strong> {ct.safeguardNote}
                </p>
              )}

              <footer className="pt-3 border-t border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-2 font-mono text-mono-sm">
                <div className="flex flex-wrap justify-between gap-2">
                  <span>
                    Related:{' '}
                    <button
                      type="button"
                      onClick={() => onNavigate('evidence-explorer', { evidenceId: claimASourceDoc })}
                      className="text-light-primary dark:text-dark-primary hover:underline"
                    >
                      {claimASourceDoc}
                    </button>
                    ,{' '}
                    <button
                      type="button"
                      onClick={() => onNavigate('evidence-explorer', { evidenceId: claimBSourceDoc })}
                      className="text-light-primary dark:text-dark-primary hover:underline"
                    >
                      {claimBSourceDoc}
                    </button>
                  </span>
                  <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant whitespace-pre-wrap">
                    Note: {ct.note}
                  </span>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <input
                    type="text"
                    value={noteInputs[ct.id] || ''}
                    onChange={(e) =>
                      setNoteInputs((prev) => ({ ...prev, [ct.id]: e.target.value }))
                    }
                    placeholder="Add investigator note..."
                    aria-label={`Investigator note for ${ct.id}`}
                    className="flex-1 px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-body text-body-sm"
                  />
                  <button
                    type="button"
                    disabled={savingId === ct.id}
                    onClick={() => void handleAddNote(ct.id)}
                    className="px-3 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-sm disabled:opacity-60"
                  >
                    Save Note
                  </button>
                </div>
              </footer>
            </article>
          );
        })
      )}
    </main>
  );
};
