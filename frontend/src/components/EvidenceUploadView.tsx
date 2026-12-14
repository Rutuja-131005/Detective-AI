import React, { useRef, useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import type { BackendAgentRunResponse, ToastNotice } from '../types/api';
import type {
  EvidenceDoc,
  InvestigationCase,
  ScreenId,
  TimelineEvent,
  UploadQueueItem,
} from '../types/investigation';
import { EmptyStatePanel, ErrorBanner, PendingAnalysisBadge } from './StatusFeedback';

const ALLOWED_EXTENSIONS = new Set(['.pdf', '.docx', '.txt', '.csv', '.json', '.eml', '.md', '.log']);
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

interface EvidenceUploadViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  onAddQueueItem: (item: UploadQueueItem) => void;
  onUpdateQueueItem: (id: string, patch: Partial<UploadQueueItem>) => void;
  onCommitExtractedEvidence: (doc: EvidenceDoc, events: TimelineEvent[]) => void;
  onRefreshCase?: (caseId: string) => Promise<void>;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

export const EvidenceUploadView: React.FC<EvidenceUploadViewProps> = ({
  activeCase,
  dataMode = 'live',
  onAddQueueItem,
  onUpdateQueueItem,
  onRefreshCase,
  onNotify,
  onNavigate,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const pendingFilesRef = useRef<Map<string, File>>(new Map());
  const [isDragging, setIsDragging] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadPercent, setUploadPercent] = useState<number>(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [showTextModal, setShowTextModal] = useState(false);
  const [pasteFileName, setPasteFileName] = useState('CoatCheck_Lanyard_Receipt.txt');
  const [pasteContent, setPasteContent] = useState('');
  const [sourceCategory, setSourceCategory] = useState('Document');
  const [suspectName, setSuspectName] = useState('Unidentified');
  const [locationName, setLocationName] = useState('Unspecified');
  const [analysisQuestion, setAnalysisQuestion] = useState('');
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisOutput, setAnalysisOutput] = useState<BackendAgentRunResponse | null>(null);
  const [compiledReportId, setCompiledReportId] = useState<string | null>(null);
  const [pipelineMetrics, setPipelineMetrics] = useState<{
    timelineEvents: number;
    contradictionsFound: number;
    reportVersion?: string | null;
  } | null>(null);

  const validateFile = (file: File): string | null => {
    const idx = file.name.lastIndexOf('.');
    const ext = idx >= 0 ? file.name.slice(idx).toLowerCase() : '';
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      return `Unsupported file type '${ext || 'none'}' for ${file.name}. Allowed: .pdf, .docx, .txt, .csv, .json, .eml, .md, .log.`;
    }
    if (file.size === 0) {
      return `File '${file.name}' is empty (0 bytes).`;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      return `File '${file.name}' exceeds the 10 MB upload limit.`;
    }
    return null;
  };

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setErrorMsg(null);
    const errors: string[] = [];
    let queued = 0;

    for (const file of Array.from(files)) {
      const validationErr = validateFile(file);
      if (validationErr) {
        errors.push(validationErr);
        continue;
      }

      const ext = file.name.split('.').pop()?.toUpperCase() || 'TXT';
      const itemId = `UQ-${Date.now()}-${Math.floor(Math.random() * 10000)}`;
      pendingFilesRef.current.set(itemId, file);

      onAddQueueItem({
        id: itemId,
        fileName: file.name,
        fileType: ext,
        progress: 0,
        status: 'Extracting',
        uploadDate: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
        extractionSummary: 'Validated · Ready to upload',
      });
      queued += 1;
    }

    if (errors.length > 0) {
      setErrorMsg(errors.join(' '));
    }
    if (queued > 0) {
      setStatusNote(`Queued ${queued} file(s). Click "Process Evidence" to upload to ${activeCase.id}.`);
    }
  };

  const handlePasteSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = pasteFileName.trim();
    const cleanContent = pasteContent.trim();
    if (!cleanName || !cleanContent) {
      setErrorMsg('Document filename and text content are required.');
      return;
    }

    const file = new File([cleanContent], cleanName, { type: 'text/plain' });
    const validationErr = validateFile(file);
    if (validationErr) {
      setErrorMsg(validationErr);
      return;
    }

    const ext = cleanName.split('.').pop()?.toUpperCase() || 'TXT';
    const itemId = `UQ-${Date.now()}`;
    pendingFilesRef.current.set(itemId, file);

    onAddQueueItem({
      id: itemId,
      fileName: cleanName,
      fileType: ext,
      progress: 0,
      status: 'Extracting',
      uploadDate: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
      extractionSummary: 'Validated · Ready to upload',
      rawContent: cleanContent,
    });
    setShowTextModal(false);
    setErrorMsg(null);
    setStatusNote(`Queued ${cleanName}. Click "Process Evidence" to upload.`);
  };

  const processQueue = async () => {
    const pendingItems = activeCase.uploadQueue.filter(
      (q) => q.status === 'Extracting' && pendingFilesRef.current.has(q.id)
    );
    if (pendingItems.length === 0) {
      setStatusNote('Select or paste files first to upload them to the backend.');
      return;
    }

    if (dataMode === 'demo') {
      setErrorMsg('File upload persistence requires live FastAPI mode. Exit Demo Mode to upload evidence.');
      return;
    }

    setIsProcessing(true);
    setUploadPercent(0);
    setErrorMsg(null);
    setStatusNote(null);

    const filesToUpload = pendingItems
      .map((item) => pendingFilesRef.current.get(item.id))
      .filter((f): f is File => Boolean(f));

    for (const item of pendingItems) {
      onUpdateQueueItem(item.id, { progress: 15, extractionSummary: 'Uploading to FastAPI...' });
    }

    try {
      const result = await backendApi.uploadEvidenceFiles(activeCase.id, filesToUpload, {
        source_category: sourceCategory,
        suspect: suspectName,
        location: locationName,
        onProgress: (pct) => {
          setUploadPercent(pct);
          for (const item of pendingItems) {
            onUpdateQueueItem(item.id, { progress: pct });
          }
        },
      });

      result.uploaded.forEach((doc, idx) => {
        const queueItem = pendingItems[idx];
        if (queueItem) {
          pendingFilesRef.current.delete(queueItem.id);
          onUpdateQueueItem(queueItem.id, {
            status: 'Completed',
            progress: 100,
            linkedEvId: doc.id,
            extractionSummary: `${doc.id} stored (${doc.byte_size} bytes) · ${result.ai_extraction_status}`,
          });
        }
      });

      await onRefreshCase?.(activeCase.id);
      setStatusNote(result.message);
      onNotify?.({
        tone: 'success',
        title: 'Evidence Uploaded',
        message: `${result.uploaded.length} file(s) persisted to ${activeCase.id}.`,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to upload evidence.';
      for (const item of pendingItems) {
        onUpdateQueueItem(item.id, {
          status: 'Error',
          progress: 100,
          extractionSummary: message,
        });
      }
      setErrorMsg(message);
      onNotify?.({ tone: 'error', title: 'Upload Failed', message });
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-md">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            Ingestion Pipeline · {activeCase.id}
          </span>
          <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface">
            Evidence Upload &amp; Extraction
          </h1>
        </div>
        <div className="flex items-center gap-gutter-sm flex-wrap">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.txt,.csv,.json,.eml,.md,.log"
            onChange={(e) => void handleFilesSelected(e.target.files)}
            className="hidden"
          />
          <button
            type="button"
            onClick={() => setShowTextModal(true)}
            className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md hover:border-cyan-accent"
          >
            Paste Document Text
          </button>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="px-3 py-1.5 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md hover:border-cyan-accent"
          >
            Upload Files
          </button>
          <button
            type="button"
            disabled={isProcessing}
            onClick={() => void processQueue()}
            className="px-3 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60"
          >
            {isProcessing ? `Uploading (${uploadPercent}%)...` : 'Process Evidence'}
          </button>
        </div>
      </div>

      {/* Upload Metadata Bar */}
      <section
        aria-label="Upload metadata"
        className="p-3 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm"
      >
        <input
          type="text"
          value={sourceCategory}
          onChange={(e) => setSourceCategory(e.target.value)}
          placeholder="Source Category (e.g. Access Log)"
          aria-label="Source Category"
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        />
        <input
          type="text"
          value={suspectName}
          onChange={(e) => setSuspectName(e.target.value)}
          placeholder="Associated Suspect"
          aria-label="Associated Suspect"
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        />
        <input
          type="text"
          value={locationName}
          onChange={(e) => setLocationName(e.target.value)}
          placeholder="Location"
          aria-label="Evidence Location"
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        />
      </section>

      <section
        aria-label="Investigation execution and output"
        className="p-4 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col sm:flex-row items-stretch sm:items-center gap-3"
      >
        <input
          type="text"
          value={analysisQuestion}
          onChange={(e) => setAnalysisQuestion(e.target.value)}
          placeholder="Optional focus question (e.g., Who entered after 16:00 and what contradicts their alibi?)"
          aria-label="Investigation Focus Question"
          className="flex-1 px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
        />
        <button
          type="button"
          disabled={isProcessing || isAnalyzing}
          onClick={() => {
            void (async () => {
              setErrorMsg(null);
              if (pendingFilesRef.current.size > 0) {
                await processQueue();
              }
              if (dataMode === 'demo') {
                onNavigate('reports');
                return;
              }
              setIsAnalyzing(true);
              try {
                let repId: string | null = null;
                let repVer: string | null = null;
                let tlCount = activeCase.timelineCount;
                let ctrCount = activeCase.conflictsCount;

                if (typeof backendApi.runFullInvestigation === 'function') {
                  const fullRes = await backendApi.runFullInvestigation(activeCase.id, {
                    title: `${activeCase.title} — AI Investigation`,
                    report_title: `${activeCase.title} — Final Report`,
                    use_semantic_contradictions: true,
                    generate_report: true,
                  });
                  repId = fullRes.report_id || null;
                  repVer = fullRes.investigation_version_label || null;
                  tlCount = fullRes.timeline_events_count;
                  ctrCount = fullRes.contradictions_flagged;
                }

                const agentRes = await backendApi.runAgentInvestigation(activeCase.id, {
                  question: analysisQuestion.trim() || undefined,
                  max_iterations: 2,
                  include_timeline: true,
                  include_contradictions: true,
                  include_connections: true,
                  include_suspects: true,
                });
                setAnalysisOutput(agentRes);
                setCompiledReportId(repId);
                setPipelineMetrics({
                  timelineEvents: tlCount,
                  contradictionsFound: ctrCount,
                  reportVersion: repVer,
                });
                setStatusNote(
                  `Investigation complete (${agentRes.status}). Candidate: ${agentRes.most_likely_suspect || 'Inconclusive'} (${agentRes.confidence_label}).`
                );
                await onRefreshCase?.(activeCase.id);
                onNotify?.({
                  tone: 'success',
                  title: 'Investigation Output Ready',
                  message: `Analyzed documents with ${agentRes.citations.length} verified citation(s).`,
                });
              } catch (err) {
                const msg = err instanceof Error ? err.message : 'Unable to complete AI investigation.';
                setErrorMsg(msg);
                onNotify?.({ tone: 'error', title: 'Investigation Failed', message: msg });
              } finally {
                setIsAnalyzing(false);
              }
            })();
          }}
          className="px-4 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md hover:opacity-90 disabled:opacity-60 whitespace-nowrap"
        >
          {isAnalyzing ? 'Analyzing Evidence...' : 'Run AI Investigation & Get Output'}
        </button>
      </section>

      {errorMsg && <ErrorBanner message={errorMsg} onDismiss={() => setErrorMsg(null)} />}
      {statusNote && (
        <div className="p-3 rounded-sm bg-verified-container/40 border border-verified text-on-verified-container font-body text-body-sm flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span>{statusNote}</span>
            {statusNote.includes('PENDING_AI_ENGINE') ? (
              <PendingAnalysisBadge label="AI Extraction: PENDING_AI_ENGINE" />
            ) : (
              <span className="font-mono text-mono-sm text-verified">Evidence Indexed</span>
            )}
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => onNavigate('evidence-explorer')}
              className="font-label text-label-sm underline whitespace-nowrap"
            >
              View in Explorer
            </button>
            <button
              type="button"
              onClick={() => onNavigate('reports')}
              className="font-label text-label-sm underline whitespace-nowrap"
            >
              Open Final Report
            </button>
          </div>
        </div>
      )}

      {isProcessing && (
        <div className="w-full h-2 rounded-full bg-light-surface-container-highest dark:bg-dark-surface-container-highest overflow-hidden">
          <div
            className="h-full bg-cyan-accent transition-all duration-150"
            style={{ width: `${uploadPercent}%` }}
          />
        </div>
      )}

      <section
        aria-label="File upload dropzone"
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          void handleFilesSelected(e.dataTransfer.files);
        }}
        onClick={() => fileInputRef.current?.click()}
        className={`p-6 rounded-sm border border-dashed cursor-pointer transition-colors flex flex-col items-center justify-center text-center gap-2 ${
          isDragging
            ? 'border-cyan-accent bg-light-surface-container dark:bg-dark-surface-container'
            : 'border-light-outline dark:border-dark-outline bg-light-surface-container-low dark:bg-dark-surface-container-low hover:border-cyan-accent'
        }`}
      >
        <span className="material-symbols-outlined text-[24px] text-cyan-accent" aria-hidden="true">
          cloud_upload
        </span>
        <h2 className="font-title text-title-md">Drop evidence documents to assign immutable EV-IDs</h2>
        <p className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
          Supported: PDF · TXT · CSV · JSON · MD · LOG (Max 10 MB per file)
        </p>
      </section>

      {activeCase.uploadQueue.length === 0 ? (
        <EmptyStatePanel
          icon="queue"
          title="Upload Queue Empty"
          description="Select one or more evidence files above or paste raw text to begin ingestion."
        />
      ) : (
        <section
          aria-label="Evidence ingestion queue"
          className="w-full overflow-x-auto rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low"
        >
          <table className="w-full text-left border-collapse">
            <thead className="bg-light-surface-container dark:bg-dark-surface-container border-b border-light-outline-variant dark:border-dark-outline-variant">
              <tr>
                <th className="px-4 py-2.5 font-label text-label-sm">File Name</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Type</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Progress</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Status</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Upload Date</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Extraction / Engine State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
              {activeCase.uploadQueue.map((item) => (
                <tr key={item.id} className="hover:bg-light-surface-container dark:hover:bg-dark-surface-container">
                  <td className="px-4 py-3 font-body text-body-md">
                    {item.linkedEvId ? (
                      <button
                        type="button"
                        onClick={() => onNavigate('evidence-explorer', { evidenceId: item.linkedEvId })}
                        className="text-light-primary dark:text-dark-primary hover:underline text-left"
                      >
                        {item.fileName}
                      </button>
                    ) : (
                      item.fileName
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-mono-sm">{item.fileType}</td>
                  <td className="px-4 py-3 font-mono text-mono-sm tabular-nums">{item.progress}%</td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-sm font-label text-label-sm ${
                        item.status === 'Completed'
                          ? 'bg-verified-container text-on-verified-container'
                          : item.status === 'Extracting'
                          ? 'bg-warning-container text-on-warning-container'
                          : 'bg-contradiction-container text-on-contradiction-container'
                      }`}
                    >
                      {item.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-mono-sm tabular-nums">{item.uploadDate}</td>
                  <td
                    className={`px-4 py-3 font-body text-body-sm ${
                      item.status === 'Completed'
                        ? 'text-verified'
                        : item.status === 'Extracting'
                        ? 'text-warning'
                        : 'text-contradiction'
                    }`}
                  >
                    {item.extractionSummary}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {analysisOutput && (
        <section
          aria-label="Investigation output summary"
          className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-verified flex flex-col gap-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="font-mono text-mono-sm text-verified block">
                INVESTIGATION OUTPUT · {analysisOutput.session_id} · {analysisOutput.status}
              </span>
              <h2 className="font-headline text-headline-md mt-0.5">
                Primary Finding: {analysisOutput.most_likely_suspect || 'Inconclusive'} ({analysisOutput.confidence_label})
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {compiledReportId && (
                <>
                  <button
                    type="button"
                    onClick={() => {
                      void backendApi.exportReportPdf(activeCase.id, compiledReportId).then((blob) => {
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement('a');
                        a.href = url;
                        a.download = `${compiledReportId}_${pipelineMetrics?.reportVersion || 'v1.0'}.pdf`;
                        a.click();
                        URL.revokeObjectURL(url);
                      });
                    }}
                    className="px-3 py-1 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-sm"
                  >
                    Download Output (PDF)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      void backendApi.exportReportMarkdown(activeCase.id, compiledReportId).then((blob) => {
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement('a');
                        a.href = url;
                        a.download = `${compiledReportId}_${pipelineMetrics?.reportVersion || 'v1.0'}.md`;
                        a.click();
                        URL.revokeObjectURL(url);
                      });
                    }}
                    className="px-3 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent"
                  >
                    Download Output (Markdown)
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => onNavigate('reports')}
                className="px-3 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm hover:border-cyan-accent"
              >
                View Full Report
              </button>
            </div>
          </div>

          <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
            {analysisOutput.epistemic_summary}
          </p>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
            <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-verified">
              <span className="font-label text-label-sm text-verified block mb-1">
                Verified Observations ({analysisOutput.verified_facts.length})
              </span>
              <ul className="font-body text-body-sm flex flex-col gap-1">
                {(analysisOutput.verified_facts.length > 0
                  ? analysisOutput.verified_facts.slice(0, 4)
                  : ['No verified observations extracted yet.']
                ).map((item, idx) => (
                  <li key={idx}>• {item}</li>
                ))}
              </ul>
            </div>

            <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-cyan-accent">
              <span className="font-label text-label-sm block mb-1">
                Hypotheses &amp; Conflicts ({analysisOutput.hypotheses.length})
              </span>
              <ul className="font-body text-body-sm flex flex-col gap-1">
                {(analysisOutput.hypotheses.length > 0
                  ? analysisOutput.hypotheses.slice(0, 4)
                  : ['No active hypotheses generated.']
                ).map((item, idx) => (
                  <li key={idx}>• {item}</li>
                ))}
              </ul>
            </div>

            <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-warning">
              <span className="font-label text-label-sm text-warning block mb-1">
                Uncertainties &amp; Critic Guard ({analysisOutput.uncertainties.length})
              </span>
              <ul className="font-body text-body-sm flex flex-col gap-1">
                {analysisOutput.uncertainties.slice(0, 3).map((item, idx) => (
                  <li key={idx}>• {item}</li>
                ))}
                <li>
                  • Critic Verifier: {analysisOutput.critic_result.passed ? 'Passed' : 'Flagged'} · Prompt Injections Blocked:{' '}
                  {analysisOutput.prompt_injection_blocked ? 'Yes' : 'None Detected'}
                </li>
                {pipelineMetrics && (
                  <li>
                    • Timeline: {pipelineMetrics.timelineEvents} events · Contradictions: {pipelineMetrics.contradictionsFound}
                  </li>
                )}
              </ul>
            </div>
          </div>

          {analysisOutput.citations.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Verified Citations:
              </span>
              {analysisOutput.citations.slice(0, 8).map((cite, idx) => (
                <button
                  key={`${cite.evidence_id}-${idx}`}
                  type="button"
                  onClick={() => onNavigate('evidence-explorer', { evidenceId: cite.evidence_id })}
                  className="px-2 py-0.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm text-light-primary dark:text-dark-primary hover:border-cyan-accent"
                >
                  [{cite.evidence_id}] {cite.file_name}
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {showTextModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="paste-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-light-surface-dim/80 dark:bg-dark-surface-container-lowest/80"
        >
          <div className="w-full max-w-lg rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 id="paste-modal-title" className="font-headline text-headline-md">
                Ingest Raw Evidence Document
              </h2>
              <button type="button" onClick={() => setShowTextModal(false)} aria-label="Close modal">
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
            <form onSubmit={handlePasteSubmit} className="flex flex-col gap-gutter-sm">
              <input
                type="text"
                value={pasteFileName}
                onChange={(e) => setPasteFileName(e.target.value)}
                placeholder="Document filename (e.g. Transcript.txt)"
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md"
              />
              <textarea
                rows={6}
                value={pasteContent}
                onChange={(e) => setPasteContent(e.target.value)}
                placeholder="Paste log lines, email headers, or witness statement..."
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowTextModal(false)}
                  className="px-4 py-1.5 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
                >
                  Queue Document
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
};
