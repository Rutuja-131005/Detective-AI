import React, { useState } from 'react';
import { investigationApi } from '../services/investigationApi';
import type { InvestigationCase, ReinvestigationDelta, ScreenId } from '../types/investigation';

interface ReinvestigationViewProps {
  activeCase: InvestigationCase;
  onUpdateDelta: (patch: Partial<ReinvestigationDelta>) => void;
  onCommitReinvestigation: () => void;
  onNavigate: (screen: ScreenId) => void;
}

export const ReinvestigationView: React.FC<ReinvestigationViewProps> = ({
  activeCase,
  onUpdateDelta,
  onCommitReinvestigation,
  onNavigate,
}) => {
  const [isRecomputing, setIsRecomputing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const { reinvestigation } = activeCase;

  const handleRecompute = async () => {
    setIsRecomputing(true);
    setErrorMsg(null);
    try {
      const data = await investigationApi.recomputeReinvestigation(activeCase);
      onUpdateDelta({
        newRelationships: data.newRelationships || reinvestigation.newRelationships,
        updatedContradictions: data.updatedContradictions || reinvestigation.updatedContradictions,
        changedAssessments: data.changedAssessments || reinvestigation.changedAssessments,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to recompute delta.');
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
            Previous Report Version
          </span>
          <h2 className="font-title text-title-md">
            Report {reinvestigation.previousVersion} ({reinvestigation.previousDate})
          </h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
            {reinvestigation.previousSummary}
          </p>
        </section>

        <section className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-cyan-accent/50">
          <span className="font-mono text-mono-sm text-cyan-accent block mb-1">
            New Evidence Added
          </span>
          <h2 className="font-title text-title-md">
            {reinvestigation.newEvidenceId} · {reinvestigation.newEvidenceFile}
          </h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
            {reinvestigation.newEvidenceSummary}
          </p>
        </section>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-gutter-md">
        <article className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-title text-title-md mb-1">New Relationships</h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            {reinvestigation.newRelationships}
          </p>
        </article>
        <article className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-title text-title-md mb-1">Updated Contradictions</h2>
          <p className="font-body text-body-sm text-contradiction">
            {reinvestigation.updatedContradictions}
          </p>
        </article>
        <article className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-title text-title-md mb-1">Changed Assessments</h2>
          <p className="font-body text-body-sm text-verified">
            {reinvestigation.changedAssessments}
          </p>
        </article>
      </div>
    </main>
  );
};
