import React, { useEffect, useState } from 'react';
import type { SaveSuspectPayload, WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import type {
  BackendAlibiStatus,
  BackendSuspectAssessment,
  BackendSuspectRisk,
  ToastNotice,
} from '../types/api';
import type { InvestigationCase } from '../types/investigation';
import { EmptyStatePanel, ErrorBanner } from './StatusFeedback';

interface SuspectProfilesViewProps {
  activeCase: InvestigationCase;
  showComparisonMatrix: boolean;
  dataMode?: WorkspaceDataMode;
  onSaveSuspect?: (caseId: string, payload: SaveSuspectPayload) => Promise<boolean>;
  onDeleteSuspect?: (caseId: string, suspectId: string) => Promise<void>;
  onRefreshCase?: (caseId: string) => Promise<void>;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
}

export const SuspectProfilesView: React.FC<SuspectProfilesViewProps> = ({
  activeCase,
  showComparisonMatrix,
  dataMode = 'live',
  onSaveSuspect,
  onDeleteSuspect,
  onRefreshCase,
  onNotify,
}) => {
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | undefined>(undefined);
  const [name, setName] = useState('');
  const [role, setRole] = useState('');
  const [relationship, setRelationship] = useState('');
  const [alibiStatus, setAlibiStatus] = useState<BackendAlibiStatus>('Unverified');
  const [riskLabel, setRiskLabel] = useState<BackendSuspectRisk>('Unresolved');
  const [alibiSummary, setAlibiSummary] = useState('');
  const [supportingAlibi, setSupportingAlibi] = useState('');
  const [opposingEvidence, setOpposingEvidence] = useState('');
  const [confidenceAssessment, setConfidenceAssessment] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [search, setSearch] = useState('');
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [evalMessage, setEvalMessage] = useState<string | null>(null);
  const [assessmentsMap, setAssessmentsMap] = useState<Record<string, BackendSuspectAssessment>>({});

  useEffect(() => {
    if (dataMode === 'demo' || activeCase.suspects.length === 0) {
      setAssessmentsMap({});
      return;
    }
    let cancelled = false;
    Promise.all(
      activeCase.suspects.map(async (s) => {
        try {
          const list = await backendApi.listSuspectAssessments(activeCase.id, s.id);
          return list[0] ? ([s.id, list[0]] as const) : null;
        } catch {
          return null;
        }
      })
    ).then((entries) => {
      if (cancelled) return;
      const next: Record<string, BackendSuspectAssessment> = {};
      entries.forEach((entry) => {
        if (entry) next[entry[0]] = entry[1];
      });
      setAssessmentsMap(next);
    });
    return () => {
      cancelled = true;
    };
  }, [activeCase.id, activeCase.suspects.length, dataMode]);

  const handleEvaluateSuspects = async () => {
    if (dataMode === 'demo') {
      setEvalMessage('Demo mode displays seed suspect profiles. Sign in to run live evaluation.');
      return;
    }
    setIsEvaluating(true);
    setEvalMessage(null);
    try {
      const res = await backendApi.evaluateSuspects(activeCase.id, {});
      const next: Record<string, BackendSuspectAssessment> = {};
      res.assessments.forEach((asm) => {
        next[asm.suspect_id] = asm;
      });
      setAssessmentsMap(next);
      setEvalMessage(res.message);
      await onRefreshCase?.(activeCase.id);
      onNotify?.({
        tone: 'success',
        title: 'Suspect Evaluation Complete',
        message: res.message,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to evaluate suspects.';
      setEvalMessage(msg);
      onNotify?.({ tone: 'error', title: 'Evaluation Failed', message: msg });
    } finally {
      setIsEvaluating(false);
    }
  };

  const openAddModal = () => {
    setEditingId(undefined);
    setName('');
    setRole('');
    setRelationship('');
    setAlibiStatus('Unverified');
    setRiskLabel('Unresolved');
    setAlibiSummary('');
    setSupportingAlibi('');
    setOpposingEvidence('');
    setConfidenceAssessment('');
    setFormError(null);
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!onSaveSuspect) return;
    if (name.trim().length < 1) {
      setFormError('Suspect name is required.');
      return;
    }
    if (role.trim().length < 1) {
      setFormError('Suspect role is required.');
      return;
    }
    setFormError(null);
    setIsSubmitting(true);
    try {
      await onSaveSuspect(activeCase.id, {
        editingId,
        name: name.trim(),
        role: role.trim(),
        relationship_to_case: relationship.trim(),
        risk_label: riskLabel,
        alibi_status: alibiStatus,
        alibi_summary: alibiSummary.trim(),
        supporting_alibi: supportingAlibi.trim(),
        opposing_evidence: opposingEvidence.trim(),
        confidence_assessment: confidenceAssessment.trim(),
      });
      setModalOpen(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save suspect.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const filteredSuspects = activeCase.suspects.filter((s) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      s.name.toLowerCase().includes(q) ||
      s.role.toLowerCase().includes(q) ||
      s.alibiSummary.toLowerCase().includes(q)
    );
  });

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-gutter-sm">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            {activeCase.id} · Persons of Interest
          </span>
          <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface">
            Suspect Profiles
          </h1>
        </div>
        <div className="flex items-center gap-gutter-sm flex-wrap">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter suspects..."
            aria-label="Filter suspects"
            className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
          />
          {dataMode === 'live' && activeCase.suspects.length > 0 && (
            <button
              type="button"
              disabled={isEvaluating}
              onClick={() => void handleEvaluateSuspects()}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md hover:border-cyan-accent disabled:opacity-60"
            >
              <span>{isEvaluating ? 'Evaluating...' : 'Evaluate Suspects'}</span>
            </button>
          )}
          {onSaveSuspect && (
            <button
              type="button"
              onClick={openAddModal}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                person_add
              </span>
              <span>Add Suspect</span>
            </button>
          )}
        </div>
      </div>

      {evalMessage && (
        <div className="p-3 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-cyan-accent/40 font-body text-body-sm">
          {evalMessage}
        </div>
      )}

      {filteredSuspects.length === 0 ? (
        <EmptyStatePanel
          icon="person_search"
          title={activeCase.suspects.length === 0 ? 'No Suspects Recorded' : 'No Matching Suspects'}
          description="Add a suspect profile to track roles, alibi verification, and evidentiary conflicts."
          actionLabel={onSaveSuspect ? 'Add Suspect' : undefined}
          onAction={onSaveSuspect ? openAddModal : undefined}
        />
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-md">
            {filteredSuspects.map((s) => (
              <article
                key={s.id}
                className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-sm"
              >
                <header className="flex items-start justify-between pb-3 border-b border-light-outline-variant dark:border-dark-outline-variant">
                  <div>
                    <h2 className="font-headline text-headline-md">{s.name}</h2>
                    <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      {s.role} · {s.relationship}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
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
                    {onDeleteSuspect && (
                      <button
                        type="button"
                        onClick={() => void onDeleteSuspect(activeCase.id, s.id)}
                        aria-label={`Delete ${s.name}`}
                        className="p-1 rounded-sm text-contradiction hover:bg-contradiction-container/40"
                      >
                        <span className="material-symbols-outlined text-[16px]">delete</span>
                      </button>
                    )}
                  </div>
                </header>
                <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {s.bio ? `${s.bio} ` : ''}Motive: {s.motive} Opportunity: {s.opportunity} Alibi: {s.alibiSummary}.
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
                {assessmentsMap[s.id] && (
                  <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-1">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-mono-sm">
                      <span className="text-cyan-accent">
                        Confidence: {assessmentsMap[s.id].confidence_tier} (Score{' '}
                        {assessmentsMap[s.id].rubric_score.toFixed(2)}) ·{' '}
                        {assessmentsMap[s.id].investigation_version_label}
                      </span>
                      <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        {assessmentsMap[s.id].independent_source_count} indep. source(s)
                        {assessmentsMap[s.id].duplicate_sources_collapsed > 0
                          ? ` (${assessmentsMap[s.id].duplicate_sources_collapsed} dup. collapsed)`
                          : ''}
                      </span>
                    </div>
                    <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      {assessmentsMap[s.id].explanation}
                    </p>
                  </div>
                )}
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
                  {filteredSuspects.map((s) => (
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
        </>
      )}

      {/* Add Suspect Modal */}
      {modalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="add-suspect-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-light-surface-dim/80 dark:bg-dark-surface-container-lowest/80"
        >
          <div className="w-full max-w-lg rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 id="add-suspect-title" className="font-headline text-headline-md">
                Add Suspect to {activeCase.id}
              </h2>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                aria-label="Close suspect modal"
                className="p-1"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
            {formError && <ErrorBanner message={formError} />}
            <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-gutter-sm">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Suspect Name *"
                  aria-label="Suspect Name"
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md"
                />
                <input
                  type="text"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  placeholder="Role (e.g. Archivist) *"
                  aria-label="Suspect Role"
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
                <input
                  type="text"
                  value={relationship}
                  onChange={(e) => setRelationship(e.target.value)}
                  placeholder="Relationship"
                  aria-label="Relationship"
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
                />
                <select
                  aria-label="Alibi Status"
                  value={alibiStatus}
                  onChange={(e) => setAlibiStatus(e.target.value as BackendAlibiStatus)}
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
                >
                  <option value="Unverified">Unverified</option>
                  <option value="Disputed">Disputed</option>
                  <option value="Verified">Verified</option>
                </select>
                <select
                  aria-label="Risk Level"
                  value={riskLabel}
                  onChange={(e) => setRiskLabel(e.target.value as BackendSuspectRisk)}
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
                >
                  <option value="Unresolved">Unresolved</option>
                  <option value="Low">Low</option>
                  <option value="Low-Moderate">Low-Moderate</option>
                  <option value="Elevated">Elevated</option>
                  <option value="High">High</option>
                </select>
              </div>
              <textarea
                rows={2}
                value={alibiSummary}
                onChange={(e) => setAlibiSummary(e.target.value)}
                placeholder="Alibi summary..."
                aria-label="Alibi summary"
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
              />
              <textarea
                rows={2}
                value={confidenceAssessment}
                onChange={(e) => setConfidenceAssessment(e.target.value)}
                placeholder="Confidence assessment..."
                aria-label="Confidence assessment"
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-sm"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-1.5 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="px-4 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60"
                >
                  {isSubmitting ? 'Adding...' : 'Save Suspect'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
};
