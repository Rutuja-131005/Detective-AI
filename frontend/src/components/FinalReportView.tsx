import React, { useState } from 'react';
import { investigationApi } from '../services/investigationApi';
import type { InvestigationCase, ReportData, ScreenId } from '../types/investigation';

interface FinalReportViewProps {
  activeCase: InvestigationCase;
  onUpdateReport: (patch: Partial<ReportData>) => void;
  onNavigate: (screen: ScreenId) => void;
}

export const FinalReportView: React.FC<FinalReportViewProps> = ({
  activeCase,
  onUpdateReport,
  onNavigate,
}) => {
  const [isCompiling, setIsCompiling] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const { report } = activeCase;

  const handleRecompile = async () => {
    setIsCompiling(true);
    setErrorMsg(null);
    try {
      const data = await investigationApi.synthesizeReport(activeCase, report.version);
      onUpdateReport({
        confidence: data.confidence || report.confidence,
        summary: data.summary || report.summary,
        evidenceWindowSummary: data.evidenceWindowSummary || report.evidenceWindowSummary,
        hypothesis: data.hypothesis || report.hypothesis,
        supportingEvidence: data.supportingEvidence || report.supportingEvidence,
        counterEvidence: data.counterEvidence || report.counterEvidence,
        unresolvedQuestions: data.unresolvedQuestions || report.unresolvedQuestions,
        updatedAt: 'Dec 03, 2026',
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to re-synthesize report.');
    } finally {
      setIsCompiling(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-5xl w-full mx-auto">
      {errorMsg && (
        <div className="p-3 rounded-sm bg-contradiction-container/40 border border-contradiction text-on-contradiction-container font-body text-body-sm">
          {errorMsg}
        </div>
      )}

      <section className="p-6 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
            {activeCase.id} · REPORT {report.version}
          </span>
          <div className="flex items-center gap-3">
            <span className="font-mono text-mono-sm text-warning">
              Confidence: {report.confidence}
            </span>
            <button
              type="button"
              disabled={isCompiling}
              onClick={handleRecompile}
              className="no-print px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent disabled:opacity-60"
            >
              {isCompiling ? 'Synthesizing...' : 'Re-Synthesize'}
            </button>
          </div>
        </div>
        <h1 className="font-headline text-headline-lg">{report.headline}</h1>
        <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
          {report.summary}
        </p>
      </section>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
        <section className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
          <h2 className="font-headline text-headline-md mb-2">Important Entities</h2>
          <ul className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant flex flex-col gap-1">
            {report.entities.map((ent, idx) => (
              <li key={idx}>• {ent}</li>
            ))}
          </ul>
        </section>

        <section className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col justify-between gap-2">
          <div>
            <h2 className="font-headline text-headline-md mb-1">Evidence &amp; Timeline Summary</h2>
            <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
              {report.evidenceWindowSummary}
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('evidence-explorer')}
            className="no-print self-start font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
          >
            View Source Evidence
          </button>
        </section>
      </div>

      <section className="p-6 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md">
        <h2 className="font-headline text-headline-md">Working Hypothesis &amp; Counter-Evidence</h2>
        <p className="font-body text-body-md">{report.hypothesis}</p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
          <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-verified">
            <span className="font-label text-label-sm text-verified block mb-1">
              Supporting Evidence
            </span>
            <p className="font-body text-body-sm">{report.supportingEvidence}</p>
          </div>
          <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-contradiction">
            <span className="font-label text-label-sm text-contradiction block mb-1">
              Counter-Evidence
            </span>
            <p className="font-body text-body-sm">{report.counterEvidence}</p>
          </div>
        </div>

        <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-warning">
          <span className="font-label text-label-sm text-warning block mb-1">
            Unresolved Questions
          </span>
          <p className="font-body text-body-sm">{report.unresolvedQuestions}</p>
        </div>
      </section>
    </main>
  );
};
