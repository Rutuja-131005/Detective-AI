import React, { useRef, useState } from 'react';
import { investigationApi } from '../services/investigationApi';
import type {
  EvidenceDoc,
  InvestigationCase,
  ScreenId,
  TimelineEvent,
  UploadQueueItem,
  VerificationStatus,
} from '../types/investigation';

interface EvidenceUploadViewProps {
  activeCase: InvestigationCase;
  onAddQueueItem: (item: UploadQueueItem) => void;
  onUpdateQueueItem: (id: string, patch: Partial<UploadQueueItem>) => void;
  onCommitExtractedEvidence: (doc: EvidenceDoc, events: TimelineEvent[]) => void;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

export const EvidenceUploadView: React.FC<EvidenceUploadViewProps> = ({
  activeCase,
  onAddQueueItem,
  onUpdateQueueItem,
  onCommitExtractedEvidence,
  onNavigate,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [showTextModal, setShowTextModal] = useState(false);
  const [pasteFileName, setPasteFileName] = useState('CoatCheck_Lanyard_Receipt.pdf');
  const [pasteContent, setPasteContent] = useState(
    'COAT CHECK RECEIPT #088 — BLACKWOOD ESTATE GALA\n2026-11-28T20:52:10Z | LANYARD_BADGE_409 | CHECKED_IN | JULIAN MERCER\n2026-11-28T21:22:04Z | LANYARD_BADGE_409 | RETRIEVED | UNVERIFIED_GUEST'
  );

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setErrorMsg(null);
    for (const file of Array.from(files)) {
      const ext = file.name.split('.').pop()?.toUpperCase() || 'TXT';
      let rawText = '';
      try {
        rawText = await file.text();
      } catch {
        rawText = `Binary or structured document ${file.name} (${file.size} bytes)`;
      }
      const newItem: UploadQueueItem = {
        id: `UQ-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
        fileName: file.name,
        fileType: ext,
        progress: 25,
        status: 'Extracting',
        uploadDate: 'Dec 03, 2026',
        extractionSummary: 'Queued for extraction...',
        rawContent: rawText.slice(0, 12000),
      };
      onAddQueueItem(newItem);
    }
    setStatusNote(`Queued ${files.length} file(s). Click "Process Evidence" to run extraction.`);
  };

  const handlePasteSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!pasteFileName.trim() || !pasteContent.trim()) return;
    const ext = pasteFileName.split('.').pop()?.toUpperCase() || 'TXT';
    onAddQueueItem({
      id: `UQ-${Date.now()}`,
      fileName: pasteFileName.trim(),
      fileType: ext,
      progress: 35,
      status: 'Extracting',
      uploadDate: 'Dec 03, 2026',
      extractionSummary: 'Queued for extraction...',
      rawContent: pasteContent.trim(),
    });
    setShowTextModal(false);
    setStatusNote(`Added ${pasteFileName.trim()} to queue. Click "Process Evidence" to extract claims.`);
  };

  const processQueue = async () => {
    const pending = activeCase.uploadQueue.filter(
      (q) => q.status === 'Extracting' && q.rawContent
    );
    if (pending.length === 0) {
      setStatusNote('All queued documents with readable content are already processed.');
      return;
    }

    setIsProcessing(true);
    setErrorMsg(null);
    setStatusNote(null);

    try {
      let processedCount = 0;
      for (let i = 0; i < pending.length; i++) {
        const item = pending[i];
        onUpdateQueueItem(item.id, { progress: 65, extractionSummary: 'Running AI claim extraction...' });

        let data;
        try {
          data = await investigationApi.extractEvidence({
            caseTitle: `${activeCase.id}: ${activeCase.title}`,
            fileName: item.fileName,
            fileType: item.fileType,
            rawContent: item.rawContent || '',
          });
        } catch (err) {
          const message = err instanceof Error ? err.message : 'Extraction failed';
          onUpdateQueueItem(item.id, {
            status: 'Error',
            progress: 100,
            extractionSummary: message,
          });
          throw err;
        }

        const nextNum = activeCase.evidence.length + processedCount + 36;
        const newEvId = `EV-${String(nextNum).padStart(3, '0')}`;

        const validVerifications: VerificationStatus[] = [
          'verified',
          'witness',
          'conflicting',
          'approximate',
          'unknown',
        ];

        const newDoc: EvidenceDoc = {
          id: newEvId,
          fileName: item.fileName,
          fileType: item.fileType,
          sourceCategory:
            item.fileType === 'CSV'
              ? 'CSV Access Log'
              : item.fileType === 'EML'
              ? 'Email'
              : item.fileType === 'JSON'
              ? 'JSON Telemetry'
              : 'PDF Interview',
          status:
            data.sourceStatus === 'Witness Claim'
              ? 'Witness Claim'
              : data.sourceStatus === 'Forensic Assay'
              ? 'Forensic Assay'
              : 'Verified',
          summary: data.summary || `${item.fileName} · ${(data.extractedClaims || []).length} claims`,
          suspect: data.suspect || 'Unidentified',
          location: data.location || 'Estate Grounds',
          date: '2026-11-28',
          rawLines: (item.rawContent || '').split('\n').slice(0, 10),
          extractedClaims: data.extractedClaims || [],
        };

        const newEvents: TimelineEvent[] = (data.timelineEvents || []).map(
          (ev: { time: string; title: string; actor: string; location: string; verification: string }, idx: number) => ({
            id: `TL-${Date.now()}-${idx}`,
            dateLabel: 'Nov 28',
            timeLabel: ev.time || 'Unknown',
            title: ev.title,
            actor: ev.actor || newDoc.suspect,
            location: ev.location || newDoc.location,
            verification: validVerifications.includes(ev.verification as VerificationStatus)
              ? (ev.verification as VerificationStatus)
              : 'verified',
            evidenceId: newEvId,
          })
        );

        onCommitExtractedEvidence(newDoc, newEvents);
        onUpdateQueueItem(item.id, {
          status: 'Completed',
          progress: 100,
          linkedEvId: newEvId,
          extractionSummary: `${newDoc.extractedClaims.length} claims, ${newEvents.length} events (${newEvId})`,
        });
        processedCount += 1;
      }

      setStatusNote(`Processed ${processedCount} document(s) and indexed immutable EV-IDs.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to process evidence.');
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-md">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            Ingestion Pipeline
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
            accept=".pdf,.docx,.txt,.csv,.json,.eml"
            onChange={(e) => handleFilesSelected(e.target.files)}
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
            onClick={processQueue}
            className="px-3 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60"
          >
            {isProcessing ? 'Processing...' : 'Process Evidence'}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-sm bg-contradiction-container/40 border border-contradiction text-on-contradiction-container font-body text-body-sm">
          {errorMsg}
        </div>
      )}
      {statusNote && (
        <div className="p-3 rounded-sm bg-verified-container/40 border border-verified text-on-verified-container font-body text-body-sm flex items-center justify-between gap-2">
          <span>{statusNote}</span>
          <button
            type="button"
            onClick={() => onNavigate('evidence-explorer')}
            className="font-label text-label-sm underline whitespace-nowrap"
          >
            View in Explorer
          </button>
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
          Supported: PDF · DOCX · TXT · CSV · JSON · EML (Email text)
        </p>
      </section>

      <section
        aria-label="Evidence ingestion queue"
        className="w-full overflow-x-auto rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low"
      >
        <table className="w-full text-left border-collapse">
          <thead className="bg-light-surface-container dark:bg-dark-surface-container border-b border-light-outline-variant dark:border-dark-outline-variant">
            <tr>
              <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                File Name
              </th>
              <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Type
              </th>
              <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Progress
              </th>
              <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Status
              </th>
              <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Upload Date
              </th>
              <th className="px-4 py-2.5 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Extraction
              </th>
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
                placeholder="Document filename (e.g. Receipt.pdf)"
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
