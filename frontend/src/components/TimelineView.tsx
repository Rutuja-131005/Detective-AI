import React, { useEffect, useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import { mapBackendTimelineEvent } from '../services/mappers';
import type { BackendEventSourceEvidence, BackendTimelineUnorderablePair } from '../types/api';
import type {
  InvestigationCase,
  ScreenId,
  TimelineEvent,
  VerificationStatus,
} from '../types/investigation';
import { EmptyStatePanel, ErrorBanner, LoadingPanel } from './StatusFeedback';

interface TimelineViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

const LEGEND_META: Array<{
  key: VerificationStatus;
  label: string;
  colorClass: string;
}> = [
  { key: 'verified', label: 'Verified', colorClass: 'text-verified' },
  {
    key: 'witness',
    label: 'Witness-Reported',
    colorClass: 'text-light-primary dark:text-dark-primary',
  },
  { key: 'conflicting', label: 'Conflicting', colorClass: 'text-contradiction' },
  { key: 'approximate', label: 'Approximate Timestamp', colorClass: 'text-warning' },
  {
    key: 'unknown',
    label: 'Unknown Timestamp',
    colorClass: 'text-light-on-surface-variant dark:text-dark-on-surface-variant',
  },
];

interface TimelineDisplayGroup {
  dateKey: string;
  dateLabel: string;
  isUndated: boolean;
  hasConflicts: boolean;
  hasUncertainty: boolean;
  events: TimelineEvent[];
  unorderablePairs: BackendTimelineUnorderablePair[];
}

function groupDemoTimelineEvents(list: TimelineEvent[]): TimelineDisplayGroup[] {
  const map = new Map<string, TimelineEvent[]>();
  for (const ev of list) {
    const key = ev.dateLabel || 'Date Unknown';
    const existing = map.get(key) || [];
    existing.push(ev);
    map.set(key, existing);
  }
  return Array.from(map.entries()).map(([label, items]) => ({
    dateKey: label,
    dateLabel: label,
    isUndated: label.toLowerCase().includes('unknown'),
    hasConflicts: items.some((i) => i.verification === 'conflicting'),
    hasUncertainty: items.some(
      (i) => i.orderingUncertain || i.verification === 'approximate' || i.verification === 'unknown'
    ),
    events: items,
    unorderablePairs: [],
  }));
}

export const TimelineView: React.FC<TimelineViewProps> = ({
  activeCase,
  dataMode = 'live',
  onNavigate,
}) => {
  const [filterStatus, setFilterStatus] = useState<VerificationStatus | 'all'>('all');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [events, setEvents] = useState<TimelineEvent[]>(activeCase.timeline);
  const [groups, setGroups] = useState<TimelineDisplayGroup[]>(() =>
    groupDemoTimelineEvents(activeCase.timeline)
  );
  const [isLoading, setIsLoading] = useState(false);
  const [isRebuilding, setIsRebuilding] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [selectedEventId, setSelectedEventId] = useState<string>(
    activeCase.timeline.find((t) => t.verification === 'conflicting')?.id ||
      activeCase.timeline[0]?.id ||
      ''
  );
  const [sourceEvidence, setSourceEvidence] = useState<BackendEventSourceEvidence | null>(null);
  const [loadingSource, setLoadingSource] = useState(false);

  const applyGroupedResponse = (resGroups: Array<{
    date_key: string;
    date_label: string;
    is_undated: boolean;
    has_conflicts: boolean;
    has_uncertainty: boolean;
    events: Parameters<typeof mapBackendTimelineEvent>[0][];
    unorderable_pairs: BackendTimelineUnorderablePair[];
  }>) => {
    const mappedGroups: TimelineDisplayGroup[] = resGroups.map((g) => ({
      dateKey: g.date_key,
      dateLabel: g.date_label,
      isUndated: g.is_undated,
      hasConflicts: g.has_conflicts,
      hasUncertainty: g.has_uncertainty,
      events: g.events.map(mapBackendTimelineEvent),
      unorderablePairs: g.unorderable_pairs || [],
    }));
    const flat = mappedGroups.flatMap((g) => g.events);
    setGroups(mappedGroups);
    setEvents(flat);
    if (flat.length > 0 && !flat.some((e) => e.id === selectedEventId)) {
      setSelectedEventId(flat[0].id);
    }
  };

  useEffect(() => {
    if (dataMode === 'demo') {
      const filtered =
        filterStatus === 'all'
          ? activeCase.timeline
          : activeCase.timeline.filter((ev) => ev.verification === filterStatus);
      setEvents(filtered);
      setGroups(groupDemoTimelineEvents(filtered));
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    setErrorMsg(null);

    backendApi
      .getGroupedTimeline(activeCase.id, {
        verification_status: filterStatus === 'all' ? undefined : filterStatus,
        start_date: startDate ? new Date(`${startDate}T00:00:00Z`).toISOString() : undefined,
        end_date: endDate ? new Date(`${endDate}T23:59:59Z`).toISOString() : undefined,
      })
      .then((res) => {
        if (cancelled) return;
        applyGroupedResponse(res.groups);
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : 'Unable to fetch timeline events.');
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeCase.id, activeCase.timeline, dataMode, filterStatus, startDate, endDate]);

  const handleRebuildTimeline = async () => {
    if (dataMode === 'demo') return;
    setIsRebuilding(true);
    setErrorMsg(null);
    try {
      const rebuilt = await backendApi.rebuildTimeline(activeCase.id);
      applyGroupedResponse(rebuilt.groups);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to rebuild case timeline.');
    } finally {
      setIsRebuilding(false);
    }
  };

  const selectedEvent =
    events.find((ev) => ev.id === selectedEventId) || events[0] || null;

  useEffect(() => {
    if (!selectedEvent || dataMode === 'demo') {
      setSourceEvidence(null);
      return;
    }
    let cancelled = false;
    setLoadingSource(true);
    backendApi
      .getEventSourceEvidence(activeCase.id, selectedEvent.id)
      .then((res) => {
        if (!cancelled) setSourceEvidence(res);
      })
      .catch(() => {
        if (!cancelled) setSourceEvidence(null);
      })
      .finally(() => {
        if (!cancelled) setLoadingSource(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeCase.id, selectedEvent?.id, dataMode]);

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
        className="p-3 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-wrap items-center justify-between gap-gutter-md font-label text-label-sm"
      >
        <div className="flex flex-wrap items-center gap-gutter-sm">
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
            All ({events.length})
          </button>
          {LEGEND_META.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setFilterStatus(filterStatus === item.key ? 'all' : item.key)}
              className={`${item.colorClass} px-1.5 py-0.5 rounded-sm transition-colors ${
                filterStatus === item.key
                  ? 'bg-light-surface-container-high dark:bg-dark-surface-container-high underline'
                  : ''
              }`}
            >
              ● {item.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <input
            type="date"
            aria-label="Filter start date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="px-2 py-1 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
          />
          <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant">to</span>
          <input
            type="date"
            aria-label="Filter end date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="px-2 py-1 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
          />
          {dataMode === 'live' && (
            <button
              type="button"
              disabled={isRebuilding}
              onClick={() => void handleRebuildTimeline()}
              className="px-3 py-1 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent disabled:opacity-50"
            >
              {isRebuilding ? 'Rebuilding...' : 'Rebuild Timeline'}
            </button>
          )}
        </div>
      </section>

      {errorMsg && <ErrorBanner message={errorMsg} />}

      {isLoading ? (
        <LoadingPanel label="Loading timeline events..." />
      ) : events.length === 0 ? (
        <EmptyStatePanel
          icon="schedule"
          title="No Timeline Events Found"
          description="No chronological events match your current filters or none have been extracted yet."
          actionLabel={startDate || endDate || filterStatus !== 'all' ? 'Reset Filters' : undefined}
          onAction={
            startDate || endDate || filterStatus !== 'all'
              ? () => {
                  setStartDate('');
                  setEndDate('');
                  setFilterStatus('all');
                }
              : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
          <section
            aria-label="Chronological events"
            className="lg:col-span-8 flex flex-col gap-gutter-md"
          >
            {groups.map((grp) => (
              <div
                key={grp.dateKey}
                className="rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low overflow-hidden"
              >
                <div className="px-4 py-2.5 bg-light-surface-container dark:bg-dark-surface-container border-b border-light-outline-variant dark:border-dark-outline-variant flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-mono-sm font-semibold text-light-primary dark:text-dark-primary">
                    {grp.dateLabel}
                  </span>
                  <div className="flex items-center gap-2 font-mono text-mono-sm">
                    {grp.hasConflicts && (
                      <span className="text-contradiction">● Timestamp Conflict</span>
                    )}
                    {grp.hasUncertainty && (
                      <span className="text-warning">● Ordering / Time Uncertainty</span>
                    )}
                    <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      {grp.events.length} event{grp.events.length === 1 ? '' : 's'}
                    </span>
                  </div>
                </div>

                {grp.unorderablePairs.length > 0 && (
                  <div className="px-4 py-2 bg-warning/10 border-b border-warning/30 font-body text-body-sm text-warning">
                    <strong>Unresolved Sequence:</strong>{' '}
                    {grp.unorderablePairs[0].reason}
                  </div>
                )}

                <div className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                  {grp.events.map((ev) => {
                    const isSelected = selectedEvent?.id === ev.id;
                    const displayEvidenceIds =
                      ev.evidenceIds && ev.evidenceIds.length > 0
                        ? ev.evidenceIds.join(', ')
                        : ev.evidenceId;
                    const displayPeople =
                      ev.peopleInvolved && ev.peopleInvolved.length > 0
                        ? ev.peopleInvolved.join(', ')
                        : ev.actor;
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
                            {ev.orderingUncertain ? ' · Sequence Uncertain' : ''}
                          </span>
                          <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary shrink-0">
                            {displayEvidenceIds}
                            {ev.contradictionId ? ` · ${ev.contradictionId}` : ''}
                          </span>
                        </div>
                        <span className="font-title text-title-md">{ev.title}</span>
                        <span className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          {displayPeople} · {ev.location}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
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
                  {selectedEvent.timezoneName ? ` (${selectedEvent.timezoneName})` : ''}
                </span>
                <h2 className="font-title text-title-md mt-1">{selectedEvent.title}</h2>
                {selectedEvent.description && (
                  <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
                    {selectedEvent.description}
                  </p>
                )}
                <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  <span>Certainty: {selectedEvent.timestampCertainty || 'exact'}</span>
                  {selectedEvent.originalTimestamp && (
                    <span>Raw TS: &quot;{selectedEvent.originalTimestamp}&quot;</span>
                  )}
                </div>
                {selectedEvent.orderingNote && (
                  <p className="mt-1.5 font-body text-body-sm text-warning">
                    {selectedEvent.orderingNote}
                  </p>
                )}
              </div>

              {loadingSource ? (
                <LoadingPanel label="Fetching source evidence..." />
              ) : (
                <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-1.5">
                  <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant block">
                    Source Document
                  </span>
                  <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                    {sourceEvidence?.primary_evidence?.id || selectedEvent.evidenceId || 'None linked'}
                    {sourceEvidence?.primary_evidence?.file_name
                      ? ` — ${sourceEvidence.primary_evidence.file_name}`
                      : linkedDoc
                      ? ` — ${linkedDoc.fileName}`
                      : ''}
                  </span>
                  {sourceEvidence && sourceEvidence.supporting_evidence.length > 0 && (
                    <div className="pt-2 mt-1 border-t border-light-outline-variant dark:border-dark-outline-variant space-y-1">
                      {sourceEvidence.supporting_evidence.map((item, idx) => (
                        <p key={idx} className="font-body text-body-sm">
                          <span className="font-mono text-mono-sm text-cyan-accent">
                            [{item.support_role}]
                          </span>{' '}
                          {item.claim.claim_text} ({item.claim.source_location_label})
                        </p>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {(sourceEvidence?.primary_evidence?.id || selectedEvent.evidenceId) && (
                <button
                  type="button"
                  onClick={() =>
                    onNavigate('evidence-explorer', {
                      evidenceId: sourceEvidence?.primary_evidence?.id || selectedEvent.evidenceId,
                    })
                  }
                  className="inline-flex items-center justify-center px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
                >
                  Open Source in Explorer
                </button>
              )}
            </aside>
          )}
        </div>
      )}
    </main>
  );
};
