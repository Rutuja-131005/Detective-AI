import React, { useState } from 'react';
import type { InvestigationCase, ScreenId, VerificationStatus } from '../types/investigation';

interface TimelineViewProps {
  activeCase: InvestigationCase;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

const LEGEND_META: Array<{
  key: VerificationStatus;
  label: string;
  colorClass: string;
}> = [
  { key: 'verified', label: 'Verified', colorClass: 'text-verified' },
  { key: 'witness', label: 'Witness-Reported', colorClass: 'text-light-primary dark:text-dark-primary' },
  { key: 'conflicting', label: 'Conflicting', colorClass: 'text-contradiction' },
  { key: 'approximate', label: 'Approximate Timestamp', colorClass: 'text-warning' },
  { key: 'unknown', label: 'Unknown Timestamp', colorClass: 'text-light-on-surface-variant dark:text-dark-on-surface-variant' },
];

export const TimelineView: React.FC<TimelineViewProps> = ({ activeCase, onNavigate }) => {
  const [filterStatus, setFilterStatus] = useState<VerificationStatus | 'all'>('all');
  const [selectedEventId, setSelectedEventId] = useState<string>(
    activeCase.timeline.find((t) => t.verification === 'conflicting')?.id ||
      activeCase.timeline[0]?.id ||
      ''
  );

  const visibleEvents =
    filterStatus === 'all'
      ? activeCase.timeline
      : activeCase.timeline.filter((ev) => ev.verification === filterStatus);

  const selectedEvent =
    visibleEvents.find((ev) => ev.id === selectedEventId) ||
    activeCase.timeline.find((ev) => ev.id === selectedEventId) ||
    visibleEvents[0] ||
    activeCase.timeline[0];

  const linkedDoc = activeCase.evidence.find((d) => d.id === selectedEvent?.evidenceId);

  const statusLabel = (v: VerificationStatus): string => {
    switch (v) {
      case 'verified':
        return 'Verified';
      case 'witness':
        return 'Witness-Reported';
      case 'conflicting':
        return 'Conflicting';
      case 'approximate':
        return 'Witness-Reported (Approx)';
      case 'unknown':
        return 'Unknown Timestamp';
    }
  };

  const statusColor = (v: VerificationStatus): string => {
    switch (v) {
      case 'verified':
        return 'text-verified';
      case 'witness':
        return 'text-light-primary dark:text-dark-primary';
      case 'conflicting':
        return 'text-contradiction';
      case 'approximate':
        return 'text-warning';
      case 'unknown':
        return 'text-light-on-surface-variant dark:text-dark-on-surface-variant';
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
      <section
        aria-label="Timeline verification legend"
        className="p-3 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-wrap items-center gap-gutter-md font-label text-label-sm"
      >
        <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
          Verification Legend:
        </span>
        <button
          type="button"
          onClick={() => setFilterStatus('all')}
          className={`px-2 py-0.5 rounded-sm ${
            filterStatus === 'all'
              ? 'bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container'
              : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
          }`}
        >
          All ({activeCase.timeline.length})
        </button>
        {LEGEND_META.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setFilterStatus(filterStatus === item.key ? 'all' : item.key)}
            className={`${item.colorClass} px-1.5 py-0.5 rounded-sm transition-colors ${
              filterStatus === item.key ? 'bg-light-surface-container-high dark:bg-dark-surface-container-high underline' : ''
            }`}
          >
            ● {item.label}
          </button>
        ))}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
        <section
          aria-label="Chronological events"
          className="lg:col-span-8 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low divide-y divide-light-outline-variant dark:divide-dark-outline-variant"
        >
          {visibleEvents.map((ev) => {
            const isSelected = selectedEvent?.id === ev.id;
            return (
              <button
                key={ev.id}
                type="button"
                onClick={() => setSelectedEventId(ev.id)}
                className={`w-full text-left p-4 hover:bg-light-surface-container dark:hover:bg-dark-surface-container flex flex-col gap-1 transition-colors ${
                  ev.verification === 'conflicting'
                    ? 'border-l-2 border-contradiction'
                    : isSelected
                    ? 'border-l-2 border-cyan-accent'
                    : 'border-l-2 border-transparent'
                } ${isSelected ? 'bg-light-surface-container/60 dark:bg-dark-surface-container/60' : ''}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className={`font-mono text-mono-sm tabular-nums ${statusColor(ev.verification)}`}>
                    {ev.dateLabel} · {ev.timeLabel} · {statusLabel(ev.verification)}
                  </span>
                  <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary shrink-0">
                    {ev.evidenceId}
                    {ev.contradictionId ? ` · ${ev.contradictionId}` : ''}
                  </span>
                </div>
                <span className="font-title text-title-md">{ev.title}</span>
                <span className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {ev.actor} · {ev.location}
                </span>
              </button>
            );
          })}
        </section>

        {selectedEvent && (
          <aside
            aria-label="Supporting evidence"
            className="lg:col-span-4 p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md sticky top-24"
          >
            <span className="font-mono text-mono-sm text-cyan-accent uppercase">Supporting Evidence</span>
            <div>
              <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary tabular-nums">
                {selectedEvent.dateLabel} · {selectedEvent.timeLabel}
              </span>
              <h2 className="font-title text-title-md mt-1">{selectedEvent.title}</h2>
            </div>
            <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
              <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant block">
                Source Document
              </span>
              <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                {selectedEvent.evidenceId}
                {linkedDoc ? ` — ${linkedDoc.fileName}` : ''}
              </span>
            </div>
            <button
              type="button"
              onClick={() =>
                onNavigate('evidence-explorer', { evidenceId: selectedEvent.evidenceId })
              }
              className="inline-flex items-center justify-center px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
            >
              Open Source in Explorer
            </button>
          </aside>
        )}
      </div>
    </main>
  );
};
