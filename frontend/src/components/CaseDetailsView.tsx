import React, { useState } from 'react';
import type { InvestigationCase, ScreenId } from '../types/investigation';
import { EmptyStatePanel, PendingAnalysisBadge } from './StatusFeedback';

interface CaseDetailsViewProps {
  activeCase: InvestigationCase;
  onNavigate: (screen: ScreenId, options?: { caseId?: string; evidenceId?: string }) => void;
}

type CaseTabKey =
  | 'overview'
  | 'evidence'
  | 'timeline'
  | 'suspects'
  | 'contradictions'
  | 'investigation'
  | 'reports';

export const CaseDetailsView: React.FC<CaseDetailsViewProps> = ({ activeCase, onNavigate }) => {
  const [activeTab, setActiveTab] = useState<CaseTabKey>('overview');

  const tabs: Array<{ key: CaseTabKey; label: string }> = [
    { key: 'overview', label: 'Overview' },
    { key: 'evidence', label: `Evidence (${activeCase.docsCount})` },
    { key: 'timeline', label: `Timeline (${activeCase.timelineCount})` },
    { key: 'suspects', label: `Suspects (${activeCase.suspectsCount})` },
    { key: 'contradictions', label: `Contradictions (${activeCase.conflictsCount})` },
    { key: 'investigation', label: 'Investigation' },
    { key: 'reports', label: 'Reports' },
  ];

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      {/* Case Header Summary */}
      <section className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-gutter-md">
          <div>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <span className="font-mono text-mono-md text-light-primary dark:text-dark-primary">
                {activeCase.id}
              </span>
              <span
                className={`px-2 py-0.5 rounded-sm font-label text-label-sm ${
                  activeCase.status === 'Active'
                    ? 'bg-verified-container text-on-verified-container'
                    : activeCase.status === 'In Review'
                    ? 'bg-warning-container text-on-warning-container'
                    : 'bg-light-surface-container-high dark:bg-dark-surface-container-high text-light-on-surface-variant dark:text-dark-on-surface-variant'
                }`}
              >
                {activeCase.status}
              </span>
              <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                {activeCase.difficulty} Difficulty
              </span>
            </div>
            <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface mt-1">
              {activeCase.title} — {activeCase.subtitle}
            </h1>
            <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1 max-w-prose">
              {activeCase.description}
            </p>
          </div>
          <div className="flex flex-col items-start md:items-end gap-1 shrink-0">
            <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Extraction Progress
            </span>
            <span className="font-mono text-mono-md text-cyan-accent tabular-nums">
              {activeCase.extractionProgress}% Complete
            </span>
            <div className="w-44 h-1.5 rounded-full bg-light-surface-container-highest dark:bg-dark-surface-container-highest overflow-hidden">
              <div
                className="h-full bg-cyan-accent rounded-full transition-all duration-200"
                style={{ width: `${activeCase.extractionProgress}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* 7-Tab Case Workspace */}
      <div>
        <div
          role="tablist"
          aria-label="Case workspace sections"
          className="flex items-center gap-gutter-sm border-b border-light-outline-variant dark:border-dark-outline-variant overflow-x-auto"
        >
          {tabs.map((tab) => {
            const selected = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.key)}
                className={`px-3 py-2 border-b-2 whitespace-nowrap font-label text-label-md transition-colors ${
                  selected
                    ? 'border-cyan-accent text-light-primary dark:text-dark-primary'
                    : 'border-transparent text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {activeTab === 'overview' && (
          <div role="tabpanel" className="pt-5 grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg">
            <div className="lg:col-span-7 flex flex-col gap-gutter-sm">
              <h2 className="font-headline text-headline-md">Important Findings</h2>
              {activeCase.findings.length === 0 ? (
                <div className="p-6 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low flex flex-col gap-2">
                  <PendingAnalysisBadge label="Findings Pending AI Extraction" />
                  <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Upload evidence files or start an investigation session to index verified findings and conflicts.
                  </p>
                </div>
              ) : (
                <div className="rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                  {activeCase.findings.map((f, idx) => (
                    <div key={idx} className="p-4 flex flex-col gap-1">
                      <div className="flex items-center justify-between">
                        <span
                          className={`font-label text-label-sm ${
                            f.type === 'Verified Fact'
                              ? 'text-verified'
                              : f.type === 'Conflict Detected'
                              ? 'text-contradiction'
                              : 'text-warning'
                          }`}
                        >
                          {f.type}
                        </span>
                        <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                          {f.refs}
                        </span>
                      </div>
                      <p className="font-body text-body-md">{f.description}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="lg:col-span-5 flex flex-col gap-gutter-sm">
              <h2 className="font-headline text-headline-md">Suspects Snapshot</h2>
              {activeCase.suspects.length === 0 ? (
                <EmptyStatePanel
                  icon="person_search"
                  title="No Suspects Added"
                  description="Add persons of interest to track roles, alibis, and contradictions."
                  actionLabel="Manage Suspects"
                  onAction={() => onNavigate('suspects')}
                />
              ) : (
                <div className="rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                  {activeCase.suspects.map((s) => (
                    <div key={s.id} className="p-4 flex items-center justify-between">
                      <div>
                        <p className="font-title text-title-md">{s.name}</p>
                        <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          {s.role} ·{' '}
                          {s.conflictsCount > 0
                            ? `${s.conflictsCount} Conflict${s.conflictsCount > 1 ? 's' : ''}`
                            : `Alibi ${s.alibiStatus}`}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => onNavigate('suspects')}
                        className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
                      >
                        Inspect
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === 'evidence' && (
          <div role="tabpanel" className="pt-5 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md">Indexed Evidence Documents</h2>
              <button
                type="button"
                onClick={() => onNavigate('evidence-explorer')}
                className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
              >
                Open Evidence Explorer ({activeCase.docsCount} documents)
              </button>
            </div>
            {activeCase.evidence.length === 0 ? (
              <EmptyStatePanel
                icon="upload_file"
                title="No Evidence Documents Indexed"
                description="Upload source logs, transcripts, or reports to begin forensic analysis."
                actionLabel="Upload Evidence"
                onAction={() => onNavigate('evidence-upload')}
              />
            ) : (
              <div className="rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                {activeCase.evidence.map((ev) => (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => onNavigate('evidence-explorer', { evidenceId: ev.id })}
                    className="w-full text-left p-4 hover:bg-light-surface-container dark:hover:bg-dark-surface-container flex items-center justify-between gap-4"
                  >
                    <div>
                      <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                        {ev.id} · {ev.fileType}
                      </span>
                      <p className="font-title text-title-md">{ev.fileName}</p>
                      <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        {ev.summary}
                      </p>
                    </div>
                    <span className="font-mono text-mono-sm text-verified shrink-0">{ev.status}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'timeline' && (
          <div role="tabpanel" className="pt-5 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md">Chronological Highlights</h2>
              <button
                type="button"
                onClick={() => onNavigate('timeline')}
                className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
              >
                Open Full Timeline ({activeCase.timelineCount} events)
              </button>
            </div>
            <div className="rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
              {activeCase.timeline.map((ev) => (
                <div key={ev.id} className="p-4 flex items-center justify-between gap-4">
                  <div>
                    <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">
                      {ev.dateLabel} · {ev.timeLabel}
                    </span>
                    <p className="font-title text-title-md">{ev.title}</p>
                    <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      {ev.actor} · {ev.location}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onNavigate('evidence-explorer', { evidenceId: ev.evidenceId })}
                    className="font-mono text-mono-sm text-light-primary dark:text-dark-primary hover:underline shrink-0"
                  >
                    {ev.evidenceId}
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'suspects' && (
          <div role="tabpanel" className="pt-5 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md">Persons of Interest</h2>
              <button
                type="button"
                onClick={() => onNavigate('suspects')}
                className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
              >
                Open Suspect Profiles ({activeCase.suspectsCount} suspects)
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
              {activeCase.suspects.map((s) => (
                <div
                  key={s.id}
                  className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant"
                >
                  <div className="flex items-center justify-between">
                    <p className="font-title text-title-md">{s.name}</p>
                    <span className="font-mono text-mono-sm text-warning">{s.riskLabel}</span>
                  </div>
                  <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
                    {s.role} · {s.alibiSummary}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'contradictions' && (
          <div role="tabpanel" className="pt-5 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md">Flagged Conflicts</h2>
              <button
                type="button"
                onClick={() => onNavigate('contradictions')}
                className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
              >
                Open Contradiction Center ({activeCase.conflictsCount} conflicts)
              </button>
            </div>
            <div className="rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
              {activeCase.contradictions.map((ct) => (
                <div key={ct.id} className="p-4 flex flex-col gap-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                      {ct.id} · {ct.suspect}
                    </span>
                    <span className="font-label text-label-sm text-contradiction">{ct.status}</span>
                  </div>
                  <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    {ct.explanation}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'investigation' && (
          <div role="tabpanel" className="pt-5 flex flex-col gap-gutter-sm">
            <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Query indexed documents, inspect entity networks, or ingest new forensic files for {activeCase.id}.
            </p>
            <div className="flex flex-wrap gap-gutter-sm">
              <button
                type="button"
                onClick={() => onNavigate('chat')}
                className="px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
              >
                Open Investigation Chat
              </button>
              <button
                type="button"
                onClick={() => onNavigate('connections')}
                className="px-4 py-2 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md hover:border-cyan-accent"
              >
                Open Entity Network
              </button>
            </div>
          </div>
        )}

        {activeTab === 'reports' && (
          <div role="tabpanel" className="pt-5 flex flex-col gap-gutter-sm">
            <div className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
              <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                {activeCase.id} · REPORT {activeCase.report.version}
              </span>
              <h3 className="font-title text-title-md mt-1">{activeCase.report.headline}</h3>
              <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
                {activeCase.report.hypothesis}
              </p>
            </div>
            <div>
              <button
                type="button"
                onClick={() => onNavigate('reports')}
                className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
              >
                Open Final Investigation Report
              </button>
            </div>
          </div>
        )}
      </div>
    </main>
  );
};
