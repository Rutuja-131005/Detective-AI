import React, { useState } from 'react';
import { investigationApi } from '../services/investigationApi';
import type { ContradictionItem, InvestigationCase, ScreenId } from '../types/investigation';

interface ContradictionCenterViewProps {
  activeCase: InvestigationCase;
  onUpdateContradiction: (id: string, patch: Partial<ContradictionItem>) => void;
  onAddContradictions: (items: ContradictionItem[]) => void;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

export const ContradictionCenterView: React.FC<ContradictionCenterViewProps> = ({
  activeCase,
  onUpdateContradiction,
  onAddContradictions,
  onNavigate,
}) => {
  const [isScanning, setIsScanning] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);

  const handleAiScan = async () => {
    setIsScanning(true);
    setScanError(null);
    try {
      const data = await investigationApi.scanContradictions(activeCase);
      if (Array.isArray(data) && data.length > 0) {
        const mapped: ContradictionItem[] = data.slice(0, 2).map((item, idx) => ({
          id: `CTR-${String(activeCase.contradictions.length + idx + 15).padStart(3, '0')}`,
          suspect: item.suspect || 'Unidentified',
          status: item.status === 'Confirmed' ? 'Confirmed' : 'Possible',
          claimA: item.claimA,
          sourceA: item.sourceA,
          claimB: item.claimB,
          sourceB: item.sourceB,
          explanation: item.explanation,
          note: item.note || 'Flagged via cross-document scan',
        }));
        onAddContradictions(mapped);
      }
    } catch (err) {
      setScanError(err instanceof Error ? err.message : 'Unable to scan contradictions.');
    } finally {
      setIsScanning(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-gutter-sm">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            Discrepancy Matrix
          </span>
          <h1 className="font-headline text-headline-lg">Contradiction Center</h1>
        </div>
        <button
          type="button"
          disabled={isScanning}
          onClick={handleAiScan}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md hover:border-cyan-accent disabled:opacity-60 whitespace-nowrap"
        >
          {isScanning ? 'Scanning Claims...' : 'Run Claim Cross-Check'}
        </button>
      </div>

      {scanError && (
        <div className="p-3 rounded-sm bg-contradiction-container/40 border border-contradiction text-on-contradiction-container font-body text-body-sm">
          {scanError}
        </div>
      )}

      {activeCase.contradictions.map((ct) => (
        <article
          key={ct.id}
          className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md"
        >
          <header className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-gutter-sm">
              <span className="font-mono text-mono-md text-light-primary dark:text-dark-primary">
                {ct.id}
              </span>
              <span className="font-title text-title-md">{ct.suspect}</span>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label={`Status for ${ct.id}`}
                value={ct.status}
                onChange={(e) =>
                  onUpdateContradiction(ct.id, {
                    status: e.target.value as ContradictionItem['status'],
                  })
                }
                className={`px-2 py-0.5 rounded-sm font-label text-label-sm border-0 cursor-pointer ${
                  ct.status === 'Confirmed'
                    ? 'bg-contradiction-container text-on-contradiction-container'
                    : ct.status === 'Possible'
                    ? 'bg-warning-container text-on-warning-container'
                    : 'bg-verified-container text-on-verified-container'
                }`}
              >
                <option value="Confirmed">Confirmed</option>
                <option value="Possible">Possible</option>
                <option value="Resolved">Resolved</option>
              </select>
            </div>
          </header>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
            <div className="p-3.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
              <div className="flex justify-between font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1">
                <span>Claim A</span>
                <button
                  type="button"
                  onClick={() => onNavigate('evidence-explorer', { evidenceId: ct.sourceA })}
                  className="text-light-primary dark:text-dark-primary hover:underline"
                >
                  {ct.sourceA}
                </button>
              </div>
              <p className="font-body text-body-sm">{ct.claimA}</p>
            </div>

            <div className="p-3.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
              <div className="flex justify-between font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1">
                <span>Claim B</span>
                <button
                  type="button"
                  onClick={() => onNavigate('evidence-explorer', { evidenceId: ct.sourceB })}
                  className="text-light-primary dark:text-dark-primary hover:underline"
                >
                  {ct.sourceB}
                </button>
              </div>
              <p className="font-body text-body-sm">{ct.claimB}</p>
            </div>
          </div>

          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            <strong>Conflict Explanation:</strong> {ct.explanation}
          </p>

          <footer className="pt-2 border-t border-light-outline-variant dark:border-dark-outline-variant flex flex-wrap justify-between gap-2 font-mono text-mono-sm">
            <span>
              Related:{' '}
              <button
                type="button"
                onClick={() => onNavigate('evidence-explorer', { evidenceId: ct.sourceA })}
                className="text-light-primary dark:text-dark-primary hover:underline"
              >
                {ct.sourceA}
              </button>
              ,{' '}
              <button
                type="button"
                onClick={() => onNavigate('evidence-explorer', { evidenceId: ct.sourceB })}
                className="text-light-primary dark:text-dark-primary hover:underline"
              >
                {ct.sourceB}
              </button>
            </span>
            <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Note: {ct.note}
            </span>
          </footer>
        </article>
      ))}
    </main>
  );
};
