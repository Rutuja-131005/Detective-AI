import React, { useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import { investigationApi } from '../services/investigationApi';
import type { BackendReinvestigationResponse, ToastNotice } from '../types/api';
import type { InvestigationCase, ReinvestigationDelta, ScreenId } from '../types/investigation';

interface ReinvestigationViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  onUpdateDelta: (patch: Partial<ReinvestigationDelta>) => void;
  onCommitReinvestigation: () => void;
  onRefreshCase?: (caseId: string) => Promise<void>;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
  onNavigate: (screen: ScreenId) => void;
}

export const ReinvestigationView: React.FC<ReinvestigationViewProps> = ({
  activeCase,
  dataMode = 'live',
  onUpdateDelta,
  onCommitReinvestigation,
  onRefreshCase,
  onNotify,
  onNavigate,
}) => {
  const [isRecomputing, setIsRecomputing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [liveDelta, setLiveDelta] = useState<BackendReinvestigationResponse | null>(null);
  const { reinvestigation } = activeCase;

  const handleRecompute = async () => {
    setIsRecomputing(true);
    setErrorMsg(null);
    try {
      if (dataMode === 'live') {
        const res = await backendApi.runReinvestigation(activeCase.id);
        setLiveDelta(res);
        await onRefreshCase?.(activeCase.id);
        onNotify?.({
          tone: 'success',
          title: `Report ${res.new_version_label} Generated`,
          message: res.delta_summary,
        });
        return;
      }

      const data = await investigationApi.recomputeReinvestigation(activeCase);
      onUpdateDelta({
        newRelationships: data.newRelationships || reinvestigation.newRelationships,
        updatedContradictions: data.updatedContradictions || reinvestigation.updatedContradictions,
        changedAssessments: data.changedAssessments || reinvestigation.changedAssessments,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to recompute delta.';
      setErrorMsg(msg);
      onNotify?.({ tone: 'error', title: 'Reinvestigation Failed', message: msg });
    } finally {
      setIsRecomputing(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      <section className="p-5 rounded-sm border border-dashed border-cyan-accent/60 bg-light-surface-container-low dark:bg-dark-surface-container-low flex flex-col sm:flex-row items-center justify-between gap-gutter-md">
        <div>
          <h1 className="font-headline text-headline-md">Ingest Post-Report Evidence</h1>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
            Recompute relationships, contradictions, and suspect assessments against Report{' '}
            {reinvestigation.previousVersion}.
          </p>
        </div>
        <div className="flex items-center gap-gutter-sm shrink-0 flex-wrap">
          <button
            type="button"
            onClick={() => onNavigate('evidence-upload')}
            className="px-4 py-2 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md hover:border-cyan-accent"
          >
            Add New Evidence
          </button>
          <button
            type="button"
            disabled={isRecomputing}
            onClick={handleRecompute}
            className="px-4 py-2 rounded-sm border border-cyan-accent/60 text-cyan-accent font-label text-label-md hover:bg-cyan-accent/10 disabled:opacity-60"
          >
            {isRecomputing ? 'Recomputing...' : 'Recompute Delta'}
          </button>
          <button
            type="button"
            disabled={reinvestigation.committed}
            onClick={onCommitReinvestigation}
            className="px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60"
          >
            {reinvestigation.committed ? 'Committed (v1.3)' : 'Commit Report v1.3'}
          </button>
        </div>
      </section>

      {errorMsg && (
        <div className="p-3 rounded-sm bg-contradiction-container/40 border border-contradiction text-on-contradiction-container font-body text-body-sm">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
        <section className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant block mb-1">
            Previous Report Version (Preserved)
          </span>
          <h2 className="font-title text-title-md">
            Report {liveDelta?.previous_version_label || reinvestigation.previousVersion} (
            {liveDelta ? 'Immutable Baseline' : reinvestigation.previousDate})
          </h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
            {liveDelta ? `New version generated: ${liveDelta.new_version_label}` : reinvestigation.previousSummary}
          </p>
        </section>

        <section className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-cyan-accent/50">
          <span className="font-mono text-mono-sm text-cyan-accent block mb-1">
            New Evidence Trigger
          </span>
          <h2 className="font-title text-title-md">
            {liveDelta
              ? liveDelta.new_evidence_ids.join(', ')
              : `${reinvestigation.newEvidenceId} · ${reinvestigation.newEvidenceFile}`}
          </h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
            {liveDelta ? liveDelta.delta_summary : reinvestigation.newEvidenceSummary}
          </p>
        </section>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-gutter-md">
        <article className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-title text-title-md mb-1">Related Existing Evidence</h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            {liveDelta
              ? liveDelta.related_existing_evidence_ids.join(', ') || 'None matched'
              : reinvestigation.newRelationships}
          </p>
        </article>
        <article className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-title text-title-md mb-1">Updated Contradictions</h2>
          <p className="font-body text-body-sm text-contradiction">
            {liveDelta
              ? `${((liveDelta.diff_details.new_contradictions as Array<unknown>) || []).length} new conflict(s) detected`
              : reinvestigation.updatedContradictions}
          </p>
        </article>
        <article className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-title text-title-md mb-1">Changed Assessments</h2>
          <p className="font-body text-body-sm text-verified">
            {liveDelta
              ? `${((liveDelta.diff_details.changed_suspect_assessments as Array<unknown>) || []).length} suspect assessment shift(s)`
              : reinvestigation.changedAssessments}
          </p>
        </article>
      </div>
    </main>
  );
};
