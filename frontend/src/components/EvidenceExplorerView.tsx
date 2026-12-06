import React, { useEffect, useMemo, useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import type { BackendEvidenceContent, ToastNotice } from '../types/api';
import type { InvestigationCase, ScreenId } from '../types/investigation';
import {
  EmptyStatePanel,
  ErrorBanner,
  LoadingPanel,
  PendingAnalysisBadge,
} from './StatusFeedback';

interface EvidenceExplorerViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  viewMode: 'cards' | 'table';
  selectedEvidenceId: string | null;
  onSelectEvidence: (id: string) => void;
  onRefreshCase?: (caseId: string) => Promise<void>;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
  onNavigate?: (screen: ScreenId) => void;
  initialSearch?: string;
}

export const EvidenceExplorerView: React.FC<EvidenceExplorerViewProps> = ({
  activeCase,
  dataMode = 'live',
  viewMode,
  selectedEvidenceId,
  onSelectEvidence,
  onRefreshCase,
  onNotify,
  onNavigate,
  initialSearch = '',
}) => {
  const [keyword, setKeyword] = useState(initialSearch);
  const [sourceType, setSourceType] = useState('All Source Types');
  const [suspect, setSuspect] = useState('All Suspects');
  const [location, setLocation] = useState('All Locations');
  const [dateFilter, setDateFilter] = useState('');
  const [contentDetail, setContentDetail] = useState<BackendEvidenceContent | null>(null);
  const [loadingContent, setLoadingContent] = useState(false);
  const [contentError, setContentError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    if (initialSearch) setKeyword(initialSearch);
  }, [initialSearch]);

  const sourceOptions = useMemo(
    () => ['All Source Types', ...Array.from(new Set(activeCase.evidence.map((e) => e.sourceCategory)))],
    [activeCase.evidence]
  );
  const suspectOptions = useMemo(
    () => ['All Suspects', ...Array.from(new Set(activeCase.evidence.map((e) => e.suspect)))],
    [activeCase.evidence]
  );
  const locationOptions = useMemo(
    () => ['All Locations', ...Array.from(new Set(activeCase.evidence.map((e) => e.location)))],
    [activeCase.evidence]
  );

  const filtered = useMemo(() => {
    const q = keyword.trim().toLowerCase();
    return activeCase.evidence.filter((ev) => {
      if (sourceType !== 'All Source Types' && ev.sourceCategory !== sourceType) return false;
      if (suspect !== 'All Suspects' && ev.suspect !== suspect) return false;
      if (location !== 'All Locations' && ev.location !== location) return false;
      if (dateFilter && ev.date !== dateFilter) return false;
      if (
        q &&
        !ev.id.toLowerCase().includes(q) &&
        !ev.fileName.toLowerCase().includes(q) &&
        !ev.summary.toLowerCase().includes(q) &&
        !ev.extractedClaims.some((c) => c.text.toLowerCase().includes(q))
      ) {
        return false;
      }
      return true;
    });
  }, [activeCase.evidence, keyword, sourceType, suspect, location, dateFilter]);

  const currentDoc =
    filtered.find((e) => e.id === selectedEvidenceId) ||
    activeCase.evidence.find((e) => e.id === selectedEvidenceId) ||
    filtered[0] ||
    activeCase.evidence[0];

  useEffect(() => {
    if (!currentDoc || dataMode === 'demo') {
      setContentDetail(null);
      setContentError(null);
      return;
    }

    let cancelled = false;
    setLoadingContent(true);
    setContentError(null);

    backendApi
      .getEvidenceContent(activeCase.id, currentDoc.id)
      .then((res) => {
        if (!cancelled) setContentDetail(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setContentError(err instanceof Error ? err.message : 'Unable to load evidence content.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingContent(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeCase.id, currentDoc?.id, dataMode]);

  const handleDownload = async () => {
    if (!currentDoc || dataMode === 'demo') return;
    try {
      const blob = await backendApi.downloadEvidenceBlob(activeCase.id, currentDoc.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = currentDoc.fileName;
      a.click();
      URL.revokeObjectURL(url);
      onNotify?.({
        tone: 'success',
        title: 'Download Started',
        message: `Downloading original file ${currentDoc.fileName}.`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to download file.';
      onNotify?.({ tone: 'error', title: 'Download Failed', message: msg });
    }
  };

  const handleDelete = async () => {
    if (!currentDoc || dataMode === 'demo') return;
    setIsDeleting(true);
    try {
      await backendApi.deleteEvidence(activeCase.id, currentDoc.id);
      await onRefreshCase?.(activeCase.id);
      onNotify?.({
        tone: 'success',
        title: 'Evidence Deleted',
        message: `Soft-deleted ${currentDoc.id} (${currentDoc.fileName}).`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to delete evidence.';
      onNotify?.({ tone: 'error', title: 'Delete Failed', message: msg });
    } finally {
      setIsDeleting(false);
    }
  };

  const previewLines = contentDetail?.raw_lines?.length
    ? contentDetail.raw_lines
    : contentDetail?.raw_content
    ? contentDetail.raw_content.split('\n')
    : currentDoc?.rawLines || [];

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
      <section
        aria-label="Evidence filters"
        className="p-3 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-gutter-sm"
      >
        <input
          type="search"
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
          placeholder="Search keyword or EV-ID..."
          aria-label="Search evidence"
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
        />
        <select
          aria-label="Source type"
          value={sourceType}
          onChange={(e) => setSourceType(e.target.value)}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        >
          {sourceOptions.map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by suspect"
          value={suspect}
          onChange={(e) => setSuspect(e.target.value)}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        >
          {suspectOptions.map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by location"
          value={location}
          onChange={(e) => setLocation(e.target.value)}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        >
          {locationOptions.map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
        </select>
        <input
          type="date"
          aria-label="Filter by date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value)}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        />
      </section>

      {activeCase.evidence.length === 0 ? (
        <EmptyStatePanel
          icon="description"
          title="No Evidence Documents Indexed"
          description={`Upload logs, transcripts, or documents into ${activeCase.id} to inspect original sources and claims.`}
          actionLabel={onNavigate ? 'Upload Evidence' : undefined}
          onAction={onNavigate ? () => onNavigate('evidence-upload') : undefined}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
          <div className="lg:col-span-7 flex flex-col gap-gutter-sm">
            {filtered.length === 0 ? (
              <div className="p-8 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low text-center">
                <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  No evidence documents match the active filters.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setKeyword('');
                    setSourceType('All Source Types');
                    setSuspect('All Suspects');
                    setLocation('All Locations');
                    setDateFilter('');
                  }}
                  className="mt-3 px-3 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm"
                >
                  Clear Filters
                </button>
              </div>
            ) : viewMode === 'cards' ? (
              <div className="rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                {filtered.map((ev) => {
                  const isSelected = currentDoc?.id === ev.id;
                  return (
                    <button
                      key={ev.id}
                      type="button"
                      onClick={() => onSelectEvidence(ev.id)}
                      className={`w-full text-left p-4 hover:bg-light-surface-container dark:hover:bg-dark-surface-container border-l-2 flex flex-col gap-1 transition-colors ${
                        isSelected
                          ? 'border-cyan-accent bg-light-surface-container/60 dark:bg-dark-surface-container/60'
                          : 'border-transparent'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                          {ev.id} · {ev.fileType}
                        </span>
                        <span
                          className={`font-mono text-mono-sm ${
                            ev.status === 'Verified'
                              ? 'text-verified'
                              : ev.status === 'Witness Claim'
                              ? 'text-warning'
                              : 'text-cyan-accent'
                          }`}
                        >
                          {ev.status}
                        </span>
                      </div>
                      <span className="font-title text-title-md">{ev.fileName}</span>
                      <span className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        {ev.summary}
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="w-full overflow-x-auto rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low">
                <table className="w-full text-left border-collapse">
                  <thead className="bg-light-surface-container dark:bg-dark-surface-container border-b border-light-outline-variant dark:border-dark-outline-variant">
                    <tr>
                      <th className="px-4 py-2.5 font-label text-label-sm">ID</th>
                      <th className="px-4 py-2.5 font-label text-label-sm">Document</th>
                      <th className="px-4 py-2.5 font-label text-label-sm">Suspect</th>
                      <th className="px-4 py-2.5 font-label text-label-sm">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                    {filtered.map((ev) => (
                      <tr
                        key={ev.id}
                        onClick={() => onSelectEvidence(ev.id)}
                        className={`cursor-pointer hover:bg-light-surface-container dark:hover:bg-dark-surface-container ${
                          currentDoc?.id === ev.id
                            ? 'bg-light-surface-container dark:bg-dark-surface-container'
                            : ''
                        }`}
                      >
                        <td className="px-4 py-3 font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                          {ev.id}
                        </td>
                        <td className="px-4 py-3 font-body text-body-sm">{ev.fileName}</td>
                        <td className="px-4 py-3 font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          {ev.suspect}
                        </td>
                        <td
                          className={`px-4 py-3 font-mono text-mono-sm ${
                            ev.status === 'Verified' ? 'text-verified' : 'text-warning'
                          }`}
                        >
                          {ev.status}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {currentDoc && (
            <aside
              aria-label="Evidence preview"
              className="lg:col-span-5 p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md sticky top-24"
            >
              <div className="flex items-start justify-between gap-2 pb-3 border-b border-light-outline-variant dark:border-dark-outline-variant">
                <div className="min-w-0">
                  <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                    {currentDoc.id}
                  </span>
                  <h2 className="font-title text-title-md truncate">{currentDoc.fileName}</h2>
                </div>
                <span className="font-mono text-mono-sm text-verified shrink-0">Original Source</span>
              </div>

              {dataMode === 'live' && (
                <div className="flex items-center gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => void handleDownload()}
                    className="px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent"
                  >
                    Download Original
                  </button>
                  <button
                    type="button"
                    disabled={isDeleting}
                    onClick={() => void handleDelete()}
                    className="px-2.5 py-1 rounded-sm border border-contradiction/50 text-contradiction font-label text-label-sm hover:bg-contradiction-container/40 disabled:opacity-60"
                  >
                    {isDeleting ? 'Deleting...' : 'Delete'}
                  </button>
                  {contentDetail?.ai_extraction_status === 'PENDING_AI_ENGINE' && (
                    <PendingAnalysisBadge label="PENDING_AI_ENGINE" />
                  )}
                </div>
              )}

              {loadingContent ? (
                <LoadingPanel label="Loading original source content..." />
              ) : contentError ? (
                <ErrorBanner message={contentError} />
              ) : (
                <div className="p-3 rounded-sm bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest border border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant overflow-x-auto space-y-1 max-h-64 overflow-y-auto">
                  {previewLines.length === 0 ? (
                    <p className="italic">No previewable text lines stored for this file format.</p>
                  ) : (
                    previewLines.map((line, i) => (
                      <p key={i} className="whitespace-pre-wrap break-all">
                        {line}
                      </p>
                    ))
                  )}
                </div>
              )}

              <div>
                <h3 className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase mb-2">
                  Extracted Claims
                </h3>
                {(contentDetail?.claims || []).length === 0 && currentDoc.extractedClaims.length === 0 ? (
                  <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    No claims extracted yet (AI extraction status:{' '}
                    {contentDetail?.ai_extraction_status || 'PENDING_AI_ENGINE'}).
                  </p>
                ) : (
                  <ul className="flex flex-col gap-2 font-body text-body-sm">
                    {(contentDetail?.claims && contentDetail.claims.length > 0
                      ? contentDetail.claims.map((c) => ({
                          text: c.claim_text,
                          citation: c.source_location_label,
                        }))
                      : currentDoc.extractedClaims
                    ).map((claim, idx) => (
                      <li
                        key={idx}
                        className="p-2.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                      >
                        {claim.text}{' '}
                        <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                          ({claim.citation})
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </aside>
          )}
        </div>
      )}
    </main>
  );
};
