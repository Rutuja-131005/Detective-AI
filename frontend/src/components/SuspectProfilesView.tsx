import React from 'react';
import type { InvestigationCase } from '../types/investigation';

interface SuspectProfilesViewProps {
  activeCase: InvestigationCase;
  showComparisonMatrix: boolean;
}

export const SuspectProfilesView: React.FC<SuspectProfilesViewProps> = ({
  activeCase,
  showComparisonMatrix,
}) => {
  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-md">
        {activeCase.suspects.slice(0, 2).map((s, idx) => (
          <article
            key={s.id}
            className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-sm"
          >
            <header className="flex items-start justify-between pb-3 border-b border-light-outline-variant dark:border-dark-outline-variant">
              <div>
                {idx === 0 ? (
                  <h1 className="font-headline text-headline-md">{s.name}</h1>
                ) : (
                  <h2 className="font-headline text-headline-md">{s.name}</h2>
                )}
                <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {s.role} · {s.relationship}
                </p>
              </div>
              <span
                className={`font-mono text-mono-sm ${
                  s.riskLabel === 'Unresolved'
                    ? 'text-warning'
                    : s.riskLabel === 'Low'
                    ? 'text-verified'
                    : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
                }`}
              >
                {s.riskLabel}
              </span>
            </header>
            <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
              {s.bio} Motive: {s.motive} Opportunity: {s.opportunity} Alibi: {s.alibiSummary}.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm pt-2">
              <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-verified/30">
                <span className="font-label text-label-sm text-verified block">Supporting Alibi</span>
                <span className="font-body text-body-sm">{s.supportingAlibi}</span>
              </div>
              <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-contradiction/30">
                <span className="font-label text-label-sm text-contradiction block">Opposing Evidence</span>
                <span className="font-body text-body-sm">{s.opposingEvidence}</span>
              </div>
            </div>
          </article>
        ))}
      </div>

      {showComparisonMatrix && (
        <section
          aria-label="Suspect comparison matrix"
          className="w-full overflow-x-auto rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low"
        >
          <div className="px-4 py-2.5 border-b border-light-outline-variant dark:border-dark-outline-variant">
            <h2 className="font-headline text-headline-md">Multi-Suspect Comparison Matrix</h2>
          </div>
          <table className="w-full text-left border-collapse">
            <thead className="bg-light-surface-container dark:bg-dark-surface-container border-b border-light-outline-variant dark:border-dark-outline-variant">
              <tr>
                <th className="px-4 py-2.5 font-label text-label-sm">Suspect</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Role</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Alibi</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Conflicts</th>
                <th className="px-4 py-2.5 font-label text-label-sm">Confidence Assessment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
              {activeCase.suspects.map((s) => (
                <tr key={s.id} className="hover:bg-light-surface-container dark:hover:bg-dark-surface-container">
                  <td className="px-4 py-3 font-title text-title-md">{s.name}</td>
                  <td className="px-4 py-3 font-body text-body-sm">{s.role}</td>
                  <td
                    className={`px-4 py-3 font-body text-body-sm ${
                      s.alibiStatus === 'Verified' ? 'text-verified' : 'text-contradiction'
                    }`}
                  >
                    {s.alibiStatus}
                  </td>
                  <td className="px-4 py-3 font-mono text-mono-sm tabular-nums">{s.conflictsCount}</td>
                  <td
                    className={`px-4 py-3 font-body text-body-sm ${
                      s.alibiStatus === 'Disputed'
                        ? 'text-warning'
                        : s.conflictsCount === 0
                        ? 'text-verified'
                        : ''
                    }`}
                  >
                    {s.confidenceAssessment}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  );
};
