import React, { useEffect, useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import { investigationApi } from '../services/investigationApi';
import type { BackendReportVersion, ToastNotice } from '../types/api';
import type { InvestigationCase, ReportData, ScreenId } from '../types/investigation';
import { ErrorBanner, PendingAnalysisBadge } from './StatusFeedback';

interface FinalReportViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  onUpdateReport: (patch: Partial<ReportData>) => void;
  onRefreshCase?: (caseId: string) => Promise<void>;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
  onNavigate: (screen: ScreenId) => void;
}

export const FinalReportView: React.FC<FinalReportViewProps> = ({
  activeCase,
  dataMode = 'live',
  onUpdateReport,
  onRefreshCase,
  onNotify,
  onNavigate,
}) => {
  const [isCompiling, setIsCompiling] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [reportId, setReportId] = useState<string | null>(null);
  const [versions, setVersions] = useState<BackendReportVersion[]>([]);
  const [selectedVerNum, setSelectedVerNum] = useState<number | undefined>(undefined);
  const { report } = activeCase;

  useEffect(() => {
    if (dataMode === 'demo') return;
    let cancelled = false;
    backendApi
      .listReports(activeCase.id, { page: 1, page_size: 5 })
      .then(async (res) => {
        if (cancelled || res.items.length === 0) return;
        const rpt = res.items[0];
        setReportId(rpt.id);
        const vers = await backendApi.listReportVersions(activeCase.id, rpt.id, {
          page: 1,
          page_size: 20,
        });
        if (!cancelled) {
          setVersions(vers.items);
          setSelectedVerNum(vers.items[0]?.version_number);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [activeCase.id, dataMode, report.version]);

  const activeLiveVersion =
    versions.find((v) => v.version_number === selectedVerNum) || versions[0] || null;
  const displayVersionLabel = activeLiveVersion?.version_label || report.version;
  const displayUpdatedAt = activeLiveVersion?.created_at
    ? new Date(activeLiveVersion.created_at).toLocaleString()
    : report.updatedAt;
  const displayHeadline = activeLiveVersion?.headline || report.headline;
  const displaySummary = activeLiveVersion?.executive_summary || report.summary;
  const displayConfidence = activeLiveVersion?.confidence_assessment || report.confidence;
  const displayHypothesis = activeLiveVersion?.hypotheses || report.hypothesis;
  const displaySupporting =
    activeLiveVersion?.verified_observations || report.supportingEvidence;
  const displayCounter = activeLiveVersion?.counter_evidence || report.counterEvidence;
  const displayUnresolved =
    activeLiveVersion?.unresolved_questions || report.unresolvedQuestions;

  const handleRecompile = async () => {
    setIsCompiling(true);
    setErrorMsg(null);
    try {
      if (dataMode === 'live') {
        const res = await backendApi.synthesizeReport(activeCase.id, {
          report_id: reportId || undefined,
          title: `${activeCase.title} — Investigation Report`,
        });
        setReportId(res.report.id);
        setVersions((prev) => [res.version, ...prev.filter((v) => v.id !== res.version.id)]);
        setSelectedVerNum(res.version.version_number);
        await onRefreshCase?.(activeCase.id);
        onNotify?.({
          tone: 'success',
          title: 'Report Version Compiled',
          message: `Synthesized structured report ${res.version.version_label}.`,
        });
        return;
      }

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
      const msg = err instanceof Error ? err.message : 'Unable to generate report.';
      setErrorMsg(msg);
      onNotify?.({ tone: 'error', title: 'Report Generation Failed', message: msg });
    } finally {
      setIsCompiling(false);
    }
  };

  const handleExport = async (format: 'pdf' | 'markdown') => {
    if (dataMode !== 'live' || !reportId) return;
    try {
      const blob =
        format === 'pdf'
          ? await backendApi.exportReportPdf(activeCase.id, reportId, selectedVerNum)
          : await backendApi.exportReportMarkdown(activeCase.id, reportId, selectedVerNum);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${reportId}_${displayVersionLabel}.${format === 'pdf' ? 'pdf' : 'md'}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : `Unable to export ${format.toUpperCase()}.`);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-5xl w-full mx-auto">
      {errorMsg && <ErrorBanner message={errorMsg} onDismiss={() => setErrorMsg(null)} />}

      <section className="p-6 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
            {activeCase.id} · REPORT {displayVersionLabel} · {displayUpdatedAt}
          </span>
          <div className="flex items-center gap-3 flex-wrap">
            {versions.length > 0 && (
              <select
                aria-label="Report version selector"
                value={selectedVerNum ?? versions[0].version_number}
                onChange={(e) => setSelectedVerNum(Number(e.target.value))}
                className="px-2 py-1 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm"
              >
                {versions.map((v) => (
                  <option key={v.id} value={v.version_number}>
                    {v.version_label}
                  </option>
                ))}
              </select>
            )}
            {displayConfidence === 'PENDING_AI_ENGINE' ? (
              <PendingAnalysisBadge label="PENDING_AI_ENGINE" />
            ) : (
              <span className="font-mono text-mono-sm text-warning">
                Confidence: {displayConfidence}
              </span>
            )}
            <button
              type="button"
              disabled={isCompiling}
              onClick={() => void handleRecompile()}
              className="no-print px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent disabled:opacity-60"
            >
              {isCompiling ? 'Compiling...' : dataMode === 'live' ? 'Compile Structured Report' : 'Re-Synthesize'}
            </button>
            {dataMode === 'live' && reportId && (
              <>
                <button
                  type="button"
                  onClick={() => void handleExport('markdown')}
                  className="no-print px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent"
                >
                  Export Markdown
                </button>
                <button
                  type="button"
                  onClick={() => void handleExport('pdf')}
                  className="no-print px-2.5 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-sm"
                >
                  Export PDF
                </button>
              </>
            )}
          </div>
        </div>
        <h1 className="font-headline text-headline-lg">{displayHeadline}</h1>
        <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
          {displaySummary}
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
        <p className="font-body text-body-md">{displayHypothesis}</p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
          <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-verified">
            <span className="font-label text-label-sm text-verified block mb-1">
              Supporting / Direct Observations
            </span>
            <p className="font-body text-body-sm whitespace-pre-wrap">{displaySupporting}</p>
          </div>
          <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-contradiction">
            <span className="font-label text-label-sm text-contradiction block mb-1">
              Opposing &amp; Counter-Evidence
            </span>
            <p className="font-body text-body-sm whitespace-pre-wrap">{displayCounter}</p>
          </div>
        </div>

        {(activeLiveVersion?.assumptions || activeLiveVersion?.speculation) && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
            <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-warning">
              <span className="font-label text-label-sm text-warning block mb-1">
                Assumptions &amp; Evidentiary Gaps
              </span>
              <p className="font-body text-body-sm whitespace-pre-wrap">{activeLiveVersion.assumptions}</p>
            </div>
            <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-light-outline dark:border-dark-outline">
              <span className="font-label text-label-sm block mb-1">Speculation</span>
              <p className="font-body text-body-sm whitespace-pre-wrap">{activeLiveVersion.speculation}</p>
            </div>
          </div>
        )}

        <div className="p-4 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-warning">
          <span className="font-label text-label-sm text-warning block mb-1">
            Unresolved Questions
          </span>
          <p className="font-body text-body-sm whitespace-pre-wrap">{displayUnresolved}</p>
        </div>
      </section>
    </main>
  );
};
