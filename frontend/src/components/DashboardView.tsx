import React from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import type { AuditEntry, InvestigationCase, ScreenId } from '../types/investigation';
import { EmptyStatePanel, ErrorBanner, LoadingPanel } from './StatusFeedback';

interface DashboardViewProps {
  cases: InvestigationCase[];
  auditStream: AuditEntry[];
  onNavigate: (screen: ScreenId, options?: { caseId?: string }) => void;
  isLoading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  isAuthenticated?: boolean;
  dataMode?: WorkspaceDataMode;
  onOpenAuth?: () => void;
  onOpenCreateCase?: () => void;
  onEnterDemoMode?: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  cases,
  auditStream,
  onNavigate,
  isLoading = false,
  error = null,
  onRetry,
  isAuthenticated = false,
  dataMode = 'live',
  onOpenAuth,
  onOpenCreateCase,
  onEnterDemoMode,
}) => {
  const totalCases = cases.length;
  const activeCount = cases.filter((c) => c.status !== 'Closed').length;
  const totalSuspects = cases.reduce((acc, c) => acc + c.suspectsCount, 0);
  const totalDocs = cases.reduce((acc, c) => acc + c.docsCount, 0);
  const verifiedDocs = cases.reduce(
    (acc, c) => acc + c.evidence.filter((e) => e.status === 'Verified').length,
    0
  );
  const totalConflicts = cases.reduce((acc, c) => acc + c.conflictsCount, 0);
  const confirmedConflicts = cases.reduce(
    (acc, c) => acc + c.contradictions.filter((ct) => ct.status === 'Confirmed').length,
    0
  );
  const reportsCount = cases.filter(
    (c) => c.report.version && c.report.version !== 'Pending'
  ).length;
  const deltaCount = cases.filter((c) => c.reinvestigation.committed).length;

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-gutter-sm">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            Operations Overview · {dataMode === 'demo' ? 'Offline Demo' : 'Live FastAPI'}
          </span>
          <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface">
            Case Command Ledger
          </h1>
        </div>
        <div className="flex items-center gap-gutter-sm">
          <button
            type="button"
            onClick={() => onNavigate('evidence-upload')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md text-light-on-surface dark:text-dark-on-surface hover:border-cyan-accent"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              upload_file
            </span>
            <span>Ingest Evidence</span>
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={onRetry} />}

      {/* Unified Segmented Telemetry Bar */}
      <section
        aria-label="Platform telemetry"
        className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 divide-y sm:divide-y-0 sm:divide-x divide-light-outline-variant dark:divide-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant rounded-sm"
      >
        <div className="p-4 flex flex-col gap-1">
          <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Total Cases
          </span>
          <div className="flex items-baseline justify-between">
            <span className="font-headline text-headline-lg tabular-nums">{totalCases}</span>
            <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
              {dataMode === 'demo' ? 'sample' : 'persisted'}
            </span>
          </div>
        </div>
        <div className="p-4 flex flex-col gap-1">
          <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Active Investigations
          </span>
          <div className="flex items-baseline justify-between">
            <span className="font-headline text-headline-lg tabular-nums text-cyan-accent">
              {activeCount}
            </span>
            <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
              {totalSuspects} suspects
            </span>
          </div>
        </div>
        <div className="p-4 flex flex-col gap-1">
          <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Evidence Documents
          </span>
          <div className="flex items-baseline justify-between">
            <span className="font-headline text-headline-lg tabular-nums">{totalDocs}</span>
            <span className="font-mono text-mono-sm text-verified">{verifiedDocs} verified</span>
          </div>
        </div>
        <div className="p-4 flex flex-col gap-1">
          <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Contradictions
          </span>
          <div className="flex items-baseline justify-between">
            <span className="font-headline text-headline-lg tabular-nums text-contradiction">
              {totalConflicts}
            </span>
            <span className="font-mono text-mono-sm text-contradiction">
              {confirmedConflicts} confirmed
            </span>
          </div>
        </div>
        <div className="p-4 flex flex-col gap-1 col-span-2 sm:col-span-1">
          <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Generated Reports
          </span>
          <div className="flex items-baseline justify-between">
            <span className="font-headline text-headline-lg tabular-nums">{reportsCount}</span>
            <span className="font-mono text-mono-sm text-warning">{deltaCount} delta</span>
          </div>
        </div>
      </section>

      {isLoading ? (
        <LoadingPanel label="Loading case telemetry from FastAPI..." />
      ) : !isAuthenticated && dataMode === 'live' ? (
        <div className="flex flex-col gap-3">
          <EmptyStatePanel
            icon="lock"
            title="Sign In to Load Live Cases"
            description="Authenticate with your investigator account to query PostgreSQL cases, or enter isolated offline demo mode."
            actionLabel="Sign In / Register"
            onAction={onOpenAuth}
          />
          {onEnterDemoMode && (
            <div className="flex justify-center">
              <button
                type="button"
                onClick={onEnterDemoMode}
                className="font-label text-label-sm text-light-primary dark:text-dark-primary hover:underline"
              >
                Load Isolated Sample Demo Data
              </button>
            </div>
          )}
        </div>
      ) : cases.length === 0 ? (
        <EmptyStatePanel
          icon="folder_open"
          title="No Cases in Your Workspace"
          description="Create a new investigation case to upload evidence files, track suspects, and review contradictions."
          actionLabel="Create First Case"
          onAction={onOpenCreateCase}
        />
      ) : (
        /* Main Split: Active Case Ledger Table (8 cols) + Audit Stream (4 cols) */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
          <section aria-label="Recently accessed cases" className="lg:col-span-8 flex flex-col gap-gutter-sm">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface">
                Recently Accessed Cases
              </h2>
              <button
                type="button"
                onClick={() => onNavigate('cases')}
                className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
              >
                All Cases
              </button>
            </div>

            <div className="w-full overflow-x-auto rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low">
              <table className="w-full text-left border-collapse">
                <thead className="bg-light-surface-container dark:bg-dark-surface-container border-b border-light-outline-variant dark:border-dark-outline-variant">
                  <tr>
                    <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Case ID
                    </th>
                    <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Title &amp; Scope
                    </th>
                    <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Difficulty
                    </th>
                    <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Docs
                    </th>
                    <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Conflicts
                    </th>
                    <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                  {cases.map((c) => (
                    <tr
                      key={c.id}
                      onClick={() => onNavigate('case-details', { caseId: c.id })}
                      className="hover:bg-light-surface-container dark:hover:bg-dark-surface-container cursor-pointer transition-colors"
                    >
                      <td className="px-4 py-3 font-mono text-mono-sm text-light-primary dark:text-dark-primary whitespace-nowrap">
                        <span className="hover:underline">{c.id}</span>
                      </td>
                      <td className="px-4 py-3">
                        <span className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface hover:text-cyan-accent block">
                          {c.title}
                        </span>
                        <span className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          {c.scope || c.description}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`font-mono text-mono-sm ${
                            c.difficulty === 'Easy'
                              ? 'text-verified'
                              : c.difficulty === 'Medium'
                              ? 'text-warning'
                              : 'text-contradiction'
                          }`}
                        >
                          {c.difficulty}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-mono-sm tabular-nums">{c.docsCount}</td>
                      <td className="px-4 py-3 font-mono text-mono-sm tabular-nums text-contradiction">
                        {c.conflictsCount}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`px-2 py-0.5 rounded-sm font-label text-label-sm whitespace-nowrap ${
                            c.status === 'Active'
                              ? 'bg-verified-container text-on-verified-container'
                              : c.status === 'In Review'
                              ? 'bg-warning-container text-on-warning-container'
                              : 'bg-light-surface-container-high dark:bg-dark-surface-container-high text-light-on-surface-variant dark:text-dark-on-surface-variant'
                          }`}
                        >
                          {c.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Audit & Extraction Stream (4 cols) */}
          <section aria-label="Investigation activity" className="lg:col-span-4 flex flex-col gap-gutter-sm">
            <h2 className="font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface">
              Audit Stream
            </h2>
            <div className="rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
              {auditStream.length === 0 ? (
                <p className="p-4 font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Recent case actions and ingestion events will appear here.
                </p>
              ) : (
                auditStream.slice(0, 6).map((entry) => {
                  const dotClass =
                    entry.severity === 'contradiction'
                      ? 'bg-contradiction'
                      : entry.severity === 'verified'
                      ? 'bg-verified'
                      : entry.severity === 'warning'
                      ? 'bg-warning'
                      : 'bg-cyan-accent';

                  return (
                    <button
                      key={entry.id}
                      type="button"
                      onClick={() => onNavigate('case-details', { caseId: entry.caseId })}
                      className="w-full text-left p-3.5 flex items-start gap-2.5 hover:bg-light-surface-container dark:hover:bg-dark-surface-container transition-colors"
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${dotClass} mt-2 shrink-0`} />
                      <div className="min-w-0">
                        <p className="font-body text-body-sm text-light-on-surface dark:text-dark-on-surface">
                          {entry.message}
                        </p>
                        <p className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-0.5 tabular-nums">
                          {entry.meta}
                        </p>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </section>
        </div>
      )}
    </main>
  );
};
