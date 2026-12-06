import React, { useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import type { AuthUser } from '../types/api';
import type { AuditEntry, InvestigationCase, ScreenId } from '../types/investigation';

interface AppHeaderProps {
  activeScreen: ScreenId;
  onNavigate: (screen: ScreenId, options?: { caseId?: string; evidenceId?: string }) => void;
  cases: InvestigationCase[];
  activeCase: InvestigationCase | null;
  onSelectCase: (caseId: string) => void;
  totalContradictions: number;
  globalSearch: string;
  onGlobalSearchChange: (q: string) => void;
  auditStream: AuditEntry[];
  onOpenNewCase: () => void;
  evidenceViewMode: 'cards' | 'table';
  onSetEvidenceViewMode: (mode: 'cards' | 'table') => void;
  showComparisonMatrix: boolean;
  onToggleComparisonMatrix: () => void;
  onExportReportPdf: () => void;
  onPrintReport: () => void;
  isDark: boolean;
  onToggleTheme: () => void;
  user: AuthUser | null;
  dataMode: WorkspaceDataMode;
  onOpenAuth: () => void;
  onLogout: () => void;
  onExitDemoMode: () => void;
}

const NAV_ITEMS: Array<{ id: ScreenId; label: string }> = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'cases', label: 'Cases' },
  { id: 'evidence-explorer', label: 'Evidence Explorer' },
  { id: 'timeline', label: 'Timeline' },
  { id: 'contradictions', label: 'Contradictions' },
  { id: 'suspects', label: 'Suspects' },
  { id: 'connections', label: 'Connections' },
  { id: 'chat', label: 'Investigation Chat' },
  { id: 'reports', label: 'Reports' },
  { id: 'reinvestigation', label: 'Reinvestigation' },
];

export const AppHeader: React.FC<AppHeaderProps> = ({
  activeScreen,
  onNavigate,
  cases,
  activeCase,
  onSelectCase,
  totalContradictions,
  globalSearch,
  onGlobalSearchChange,
  auditStream,
  onOpenNewCase,
  evidenceViewMode,
  onSetEvidenceViewMode,
  showComparisonMatrix,
  onToggleComparisonMatrix,
  onExportReportPdf,
  onPrintReport,
  isDark,
  onToggleTheme,
  user,
  dataMode,
  onOpenAuth,
  onLogout,
  onExitDemoMode,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const isNavActive = (itemId: ScreenId): boolean => {
    if (itemId === 'cases' && activeScreen === 'case-details') return true;
    if (itemId === 'evidence-explorer' && activeScreen === 'evidence-upload') return true;
    return activeScreen === itemId;
  };

  const initials = user
    ? user.full_name
        .split(' ')
        .map((n) => n[0])
        .join('')
        .slice(0, 2)
        .toUpperCase()
    : 'AI';

  return (
    <>
      <header className="sticky top-0 z-30 bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest border-b border-light-outline-variant dark:border-dark-outline-variant">
        {/* Row 1: Utility & Context Bar */}
        <div className="h-12 px-4 lg:px-6 flex items-center justify-between gap-gutter-md border-b border-light-outline-variant dark:border-dark-outline-variant">
          <div className="flex items-center gap-gutter-sm min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="lg:hidden inline-flex items-center justify-center w-8 h-8 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface shrink-0"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                menu
              </span>
            </button>

            <button
              type="button"
              onClick={() => onNavigate('dashboard')}
              className="flex items-center gap-gutter-sm shrink-0 text-left"
            >
              <span className="material-symbols-outlined text-[18px] text-cyan-accent" aria-hidden="true">
                policy
              </span>
              <span className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface tracking-tight whitespace-nowrap">
                AI Detective
              </span>
            </button>

            {dataMode === 'demo' && (
              <button
                type="button"
                onClick={onExitDemoMode}
                title="Click to return to live FastAPI backend mode"
                className="hidden sm:inline-flex items-center gap-1.5 px-2 py-0.5 rounded-sm bg-warning-container border border-warning/40 text-on-warning-container font-mono text-mono-sm whitespace-nowrap shrink-0"
              >
                <span>OFFLINE DEMO</span>
                <span className="underline">Exit</span>
              </button>
            )}

            {activeScreen === 'dashboard' && activeCase && (
              <>
                <span className="hidden sm:inline-block text-light-outline-variant dark:text-dark-outline-variant">
                  /
                </span>
                <button
                  type="button"
                  onClick={() => onNavigate('case-details', { caseId: activeCase.id })}
                  className="hidden sm:inline-flex items-center gap-1.5 px-2 py-0.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant hover:border-cyan-accent whitespace-nowrap shrink-0"
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-verified" />
                  <span>{activeCase.id} Active</span>
                </button>
              </>
            )}

            {activeScreen === 'case-details' && activeCase && (
              <>
                <span className="text-light-outline-variant dark:text-dark-outline-variant">/</span>
                <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary whitespace-nowrap">
                  {activeCase.id}
                </span>
              </>
            )}
          </div>

          {/* Right Utility Controls tailored to active screen */}
          <div className="flex items-center gap-gutter-sm shrink-0">
            {activeScreen === 'dashboard' && (
              <>
                <div className="hidden md:block relative w-64">
                  <span
                    className="material-symbols-outlined text-[16px] text-light-on-surface-variant dark:text-dark-on-surface-variant absolute left-2.5 top-1/2 -translate-y-1/2"
                    aria-hidden="true"
                  >
                    search
                  </span>
                  <input
                    type="search"
                    value={globalSearch}
                    onChange={(e) => onGlobalSearchChange(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && globalSearch.trim()) {
                        onNavigate('evidence-explorer');
                      }
                    }}
                    placeholder="Search IDs, claims, entities..."
                    aria-label="Global search"
                    className="w-full pl-8 pr-3 py-1 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm text-light-on-surface dark:text-dark-on-surface placeholder:text-light-outline dark:placeholder:text-dark-outline focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                  />
                </div>

                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setNotifOpen((v) => !v)}
                    aria-label={`Notifications (${auditStream.length} items)`}
                    className="relative inline-flex items-center justify-center w-8 h-8 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  >
                    <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                      notifications
                    </span>
                    <span className="absolute -top-1 -right-1 w-3.5 h-3.5 rounded-full bg-contradiction text-on-contradiction font-mono text-mono-sm flex items-center justify-center tabular-nums">
                      {Math.min(auditStream.length, 9)}
                    </span>
                  </button>

                  {notifOpen && (
                    <div className="absolute right-0 mt-2 w-80 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant shadow-lg z-50">
                      <div className="px-3 py-2 border-b border-light-outline-variant dark:border-dark-outline-variant flex items-center justify-between">
                        <span className="font-label text-label-sm">Recent Audit Alerts</span>
                        <button
                          type="button"
                          onClick={() => setNotifOpen(false)}
                          className="font-mono text-mono-sm text-light-primary dark:text-dark-primary"
                        >
                          Close
                        </button>
                      </div>
                      <div className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant max-h-64 overflow-y-auto">
                        {auditStream.length === 0 ? (
                          <p className="p-3 font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                            No recent audit notifications.
                          </p>
                        ) : (
                          auditStream.slice(0, 5).map((item) => (
                            <button
                              key={item.id}
                              type="button"
                              onClick={() => {
                                setNotifOpen(false);
                                onSelectCase(item.caseId);
                                onNavigate('case-details', { caseId: item.caseId });
                              }}
                              className="w-full text-left p-3 hover:bg-light-surface-container-high dark:hover:bg-dark-surface-container-high"
                            >
                              <p className="font-body text-body-sm">{item.message}</p>
                              <p className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-0.5">
                                {item.meta}
                              </p>
                            </button>
                          ))
                        )}
                      </div>
                    </div>
                  )}
                </div>

                {(user || dataMode === 'demo') && (
                  <button
                    type="button"
                    onClick={() => {
                      onNavigate('cases');
                      onOpenNewCase();
                    }}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md whitespace-nowrap shrink-0"
                  >
                    <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                      add
                    </span>
                    <span className="hidden sm:inline">New Case</span>
                  </button>
                )}
              </>
            )}

            {activeScreen === 'cases' && (user || dataMode === 'demo') && (
              <button
                type="button"
                onClick={onOpenNewCase}
                className="inline-flex items-center gap-1 px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md whitespace-nowrap shrink-0"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  add
                </span>
                <span>Create New Case</span>
              </button>
            )}

            {activeScreen === 'case-details' && activeCase && (
              <>
                <button
                  type="button"
                  onClick={() => onNavigate('evidence-upload')}
                  className="hidden sm:inline-flex items-center gap-1 px-3 py-1 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md whitespace-nowrap shrink-0"
                >
                  Add Evidence
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('reports')}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md whitespace-nowrap shrink-0"
                >
                  Generate Report
                </button>
              </>
            )}

            {(activeScreen === 'evidence-upload' || activeScreen === 'timeline') &&
              cases.length > 0 &&
              activeCase && (
                <select
                  aria-label="Active case"
                  value={activeCase.id}
                  onChange={(e) => onSelectCase(e.target.value)}
                  className="px-2.5 py-1 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm text-light-on-surface dark:text-dark-on-surface"
                >
                  {cases.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.id}: {c.title}
                    </option>
                  ))}
                </select>
              )}

            {activeScreen === 'evidence-explorer' && (
              <>
                <div className="inline-flex rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-0.5">
                  <button
                    type="button"
                    onClick={() => onSetEvidenceViewMode('cards')}
                    className={`px-2.5 py-0.5 rounded-sm font-label text-label-sm whitespace-nowrap ${
                      evidenceViewMode === 'cards'
                        ? 'bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container'
                        : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
                    }`}
                  >
                    Cards
                  </button>
                  <button
                    type="button"
                    onClick={() => onSetEvidenceViewMode('table')}
                    className={`px-2.5 py-0.5 rounded-sm font-label text-label-sm whitespace-nowrap ${
                      evidenceViewMode === 'table'
                        ? 'bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container'
                        : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
                    }`}
                  >
                    Table
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate('evidence-upload')}
                  className="px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md whitespace-nowrap"
                >
                  Upload
                </button>
              </>
            )}

            {activeScreen === 'contradictions' && (
              <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant hidden sm:inline whitespace-nowrap">
                Objective claim comparison · Contradictions do not imply guilt
              </span>
            )}

            {activeScreen === 'suspects' && (
              <button
                type="button"
                onClick={onToggleComparisonMatrix}
                className="px-3 py-1 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md whitespace-nowrap"
              >
                {showComparisonMatrix ? 'Hide Comparison Matrix' : 'Toggle Comparison Matrix'}
              </button>
            )}

            {activeScreen === 'connections' && (
              <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant hidden sm:inline whitespace-nowrap">
                Suspects · Locations · Events · Documents
              </span>
            )}

            {activeScreen === 'chat' && activeCase && (
              <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary whitespace-nowrap">
                {activeCase.id} · {activeCase.docsCount} Docs Indexed
              </span>
            )}

            {activeScreen === 'reports' && (
              <div className="flex items-center gap-gutter-xs">
                <button
                  type="button"
                  onClick={onExportReportPdf}
                  className="hidden sm:inline-flex px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent whitespace-nowrap"
                >
                  Export Dossier
                </button>
                <button
                  type="button"
                  onClick={onPrintReport}
                  className="hidden sm:inline-flex px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent whitespace-nowrap"
                >
                  Print
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('reinvestigation')}
                  className="px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md whitespace-nowrap"
                >
                  Generate Updated Report
                </button>
              </div>
            )}

            {activeScreen === 'reinvestigation' && activeCase && (
              <button
                type="button"
                onClick={() => onNavigate('reports')}
                className="px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md whitespace-nowrap"
              >
                View Report {activeCase.report.version}
              </button>
            )}

            {/* Active Investigator Badge (Auth disabled for direct workspace access) */}
            {user && (
              <div className="hidden sm:flex items-center gap-2 pl-2 border-l border-light-outline-variant dark:border-dark-outline-variant">
                <div className="w-6 h-6 rounded-full bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container flex items-center justify-center font-label text-label-sm">
                  {initials}
                </div>
                <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant whitespace-nowrap">
                  {user.full_name}
                </span>
              </div>
            )}

            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
              title={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
              className="inline-flex items-center justify-center w-8 h-8 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface shrink-0"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                {isDark ? 'light_mode' : 'dark_mode'}
              </span>
            </button>
          </div>
        </div>

        {/* Row 2: Horizontal Navigation Strip */}
        <nav
          aria-label="Primary navigation"
          className="hidden lg:flex h-10 px-6 bg-light-surface-container-low dark:bg-dark-surface-container-low items-center gap-1 overflow-x-auto"
        >
          {NAV_ITEMS.map((item) => {
            const active = isNavActive(item.id);
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                aria-current={active ? 'page' : undefined}
                className={`px-3 h-full inline-flex items-center gap-1.5 border-b-2 font-label text-label-md whitespace-nowrap shrink-0 transition-colors ${
                  active
                    ? 'border-cyan-accent text-light-on-surface dark:text-dark-on-surface'
                    : 'border-transparent text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface'
                }`}
              >
                <span>{item.label}</span>
                {item.id === 'contradictions' && (
                  <span className="px-1.5 py-0.5 rounded-sm bg-contradiction-container text-on-contradiction-container font-mono text-mono-sm tabular-nums">
                    {totalContradictions}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </header>

      {/* Mobile Navigation Drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden bg-light-surface-dim/80 dark:bg-dark-surface-container-lowest/80"
          onClick={() => setMobileOpen(false)}
        >
          <nav
            aria-label="Mobile navigation"
            className="w-72 min-h-screen bg-light-surface-container-low dark:bg-dark-surface-container-low border-r border-light-outline-variant dark:border-dark-outline-variant p-4 flex flex-col gap-1"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between pb-3 mb-2 border-b border-light-outline-variant dark:border-dark-outline-variant">
              <span className="font-title text-title-md">Navigation</span>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation"
                className="p-1"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
            {NAV_ITEMS.map((item) => {
              const active = isNavActive(item.id);
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    onNavigate(item.id);
                    setMobileOpen(false);
                  }}
                  className={`px-3 py-2 rounded-sm text-left font-label text-label-md flex items-center justify-between ${
                    active
                      ? 'bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container'
                      : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
                  }`}
                >
                  <span>{item.label}</span>
                  {item.id === 'contradictions' && (
                    <span className="font-mono text-mono-sm tabular-nums">({totalContradictions})</span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      )}
    </>
  );
};
