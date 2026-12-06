import React, { useMemo, useState } from 'react';
import type { CaseDifficulty, CaseStatus, InvestigationCase, ScreenId } from '../types/investigation';
import { EmptyStatePanel, ErrorBanner } from './StatusFeedback';

interface CaseManagementViewProps {
  cases: InvestigationCase[];
  onNavigate: (screen: ScreenId, options?: { caseId?: string }) => void;
  onSaveCase: (payload: {
    editingId?: string;
    title: string;
    difficulty: CaseDifficulty;
    description: string;
    status: CaseStatus;
  }) => Promise<unknown> | void;
  onDeleteCase: (caseId: string) => Promise<void> | void;
  isCreateModalOpen: boolean;
  onOpenCreateModal: (editingCase?: InvestigationCase) => void;
  onCloseCreateModal: () => void;
  editingCase: InvestigationCase | null;
}

export const CaseManagementView: React.FC<CaseManagementViewProps> = ({
  cases,
  onNavigate,
  onSaveCase,
  onDeleteCase,
  isCreateModalOpen,
  onOpenCreateModal,
  onCloseCreateModal,
  editingCase,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'All Statuses' | CaseStatus>('All Statuses');
  const [sortBy, setSortBy] = useState<'updated' | 'difficulty' | 'evidence'>('updated');
  const [deleteTarget, setDeleteTarget] = useState<InvestigationCase | null>(null);
  const [page, setPage] = useState(1);
  const pageSize = 9;

  const [formTitle, setFormTitle] = useState('');
  const [formDifficulty, setFormDifficulty] = useState<CaseDifficulty>('Medium');
  const [formStatus, setFormStatus] = useState<CaseStatus>('Active');
  const [formDescription, setFormDescription] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  React.useEffect(() => {
    if (isCreateModalOpen) {
      setFormError(null);
      if (editingCase) {
        setFormTitle(editingCase.title);
        setFormDifficulty(editingCase.difficulty);
        setFormStatus(editingCase.status);
        setFormDescription(editingCase.description);
      } else {
        setFormTitle('');
        setFormDifficulty('Medium');
        setFormStatus('Active');
        setFormDescription('');
      }
    }
  }, [isCreateModalOpen, editingCase]);

  const filteredCases = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const diffRank: Record<CaseDifficulty, number> = { Easy: 1, Medium: 2, Hard: 3 };

    return cases
      .filter((c) => {
        if (statusFilter !== 'All Statuses' && c.status !== statusFilter) return false;
        if (
          q &&
          !c.id.toLowerCase().includes(q) &&
          !c.title.toLowerCase().includes(q) &&
          !c.description.toLowerCase().includes(q)
        ) {
          return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'difficulty') return diffRank[b.difficulty] - diffRank[a.difficulty];
        if (sortBy === 'evidence') return b.docsCount - a.docsCount;
        return a.id.localeCompare(b.id);
      });
  }, [cases, searchQuery, statusFilter, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filteredCases.length / pageSize));
  const pagedCases = filteredCases.slice((page - 1) * pageSize, page * pageSize);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedTitle = formTitle.trim();
    if (trimmedTitle.length < 2) {
      setFormError('Case title must be at least 2 characters.');
      return;
    }
    setFormError(null);
    setIsSaving(true);
    try {
      await onSaveCase({
        editingId: editingCase?.id,
        title: trimmedTitle,
        difficulty: formDifficulty,
        status: formStatus,
        description: formDescription.trim() || 'New forensic investigation dossier.',
      });
      onCloseCreateModal();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save case.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-gutter-sm">
        <div>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            Dossier Registry
          </span>
          <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface">
            Case Management
          </h1>
        </div>
      </div>

      {/* Search, Filter, Sort Toolbar */}
      <section
        aria-label="Case filters"
        className="p-3 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant grid grid-cols-1 md:grid-cols-4 gap-gutter-sm"
      >
        <div className="md:col-span-2 relative">
          <span
            className="material-symbols-outlined text-[16px] text-light-on-surface-variant dark:text-dark-on-surface-variant absolute left-3 top-1/2 -translate-y-1/2"
            aria-hidden="true"
          >
            search
          </span>
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter by Case ID or title..."
            aria-label="Filter cases"
            className="w-full pl-9 pr-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md text-light-on-surface dark:text-dark-on-surface placeholder:text-light-outline dark:placeholder:text-dark-outline focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
          />
        </div>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as 'All Statuses' | CaseStatus)}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md text-light-on-surface dark:text-dark-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
        >
          <option value="All Statuses">All Statuses</option>
          <option value="Active">Active</option>
          <option value="In Review">In Review</option>
          <option value="Closed">Closed</option>
        </select>
        <select
          aria-label="Sort cases"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as 'updated' | 'difficulty' | 'evidence')}
          className="px-3 py-1.5 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md text-light-on-surface dark:text-dark-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
        >
          <option value="updated">Sort: Last Updated</option>
          <option value="difficulty">Sort: Difficulty</option>
          <option value="evidence">Sort: Evidence Count</option>
        </select>
      </section>

      {/* Case Dossier Cards */}
      {filteredCases.length === 0 ? (
        <EmptyStatePanel
          icon="folder_open"
          title={cases.length === 0 ? 'No Cases Created Yet' : 'No Matching Case Dossiers'}
          description={
            cases.length === 0
              ? 'Create your first investigation dossier to upload evidence and track suspects.'
              : 'Adjust your search or status filter to locate matching dossiers.'
          }
          actionLabel={cases.length === 0 ? 'Create New Case' : 'Reset Filters'}
          onAction={() => {
            if (cases.length === 0) {
              onOpenCreateModal();
            } else {
              setSearchQuery('');
              setStatusFilter('All Statuses');
            }
          }}
        />
      ) : (
        <>
          <section aria-label="Case list" className="grid grid-cols-1 md:grid-cols-3 gap-gutter-md items-stretch">
            {pagedCases.map((c) => (
            <article
              key={c.id}
              className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col justify-between gap-gutter-md h-full"
            >
              <div className="flex flex-col gap-gutter-sm">
                <header className="flex items-start justify-between gap-gutter-sm">
                  <div>
                    <span className="font-mono text-mono-sm text-light-primary dark:text-dark-primary">
                      {c.id}
                    </span>
                    <h2 className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface mt-0.5">
                      {c.title}
                    </h2>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-sm font-label text-label-sm ${
                      c.difficulty === 'Easy'
                        ? 'bg-verified-container text-on-verified-container'
                        : c.difficulty === 'Medium'
                        ? 'bg-warning-container text-on-warning-container'
                        : 'bg-contradiction-container text-on-contradiction-container'
                    }`}
                  >
                    {c.difficulty}
                  </span>
                </header>
                <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {c.description}
                </p>
                <div className="flex items-center justify-between pt-2 border-t border-light-outline-variant dark:border-dark-outline-variant font-mono text-mono-sm tabular-nums text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  <span>
                    {c.suspectsCount} Suspects · {c.docsCount} Docs
                  </span>
                  <span
                    className={
                      c.status === 'Active'
                        ? 'text-verified'
                        : c.status === 'In Review'
                        ? 'text-warning'
                        : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
                    }
                  >
                    {c.status}
                  </span>
                </div>
                <span className="font-mono text-mono-sm text-light-outline dark:text-dark-outline tabular-nums">
                  Updated {c.updatedAt}
                </span>
              </div>
              <footer className="pt-3 border-t border-light-outline-variant dark:border-dark-outline-variant flex items-center justify-between">
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => onOpenCreateModal(c)}
                    aria-label={`Edit ${c.id}`}
                    className="p-1.5 rounded-sm text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-high dark:hover:bg-dark-surface-container-high"
                  >
                    <span className="material-symbols-outlined text-[16px]">edit</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(c)}
                    aria-label={`Delete ${c.id}`}
                    className="p-1.5 rounded-sm text-contradiction hover:bg-contradiction-container/40"
                  >
                    <span className="material-symbols-outlined text-[16px]">delete</span>
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate('case-details', { caseId: c.id })}
                  className="font-label text-label-md text-light-primary dark:text-dark-primary hover:underline"
                >
                  Open Workspace
                </button>
              </footer>
            </article>
          ))}
        </section>
        {totalPages > 1 && (
          <div className="flex items-center justify-between pt-2 font-mono text-mono-sm">
            <span>
              Page {page} of {totalPages} ({filteredCases.length} cases)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant disabled:opacity-50"
              >
                Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="px-2.5 py-1 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
        </>
      )}

      {/* Create/Edit Modal */}
      {isCreateModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-light-surface-dim/80 dark:bg-dark-surface-container-lowest/80"
        >
          <div className="w-full max-w-lg rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2
                id="create-modal-title"
                className="font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface"
              >
                {editingCase ? `Edit ${editingCase.id}` : 'Create New Case'}
              </h2>
              <button type="button" onClick={onCloseCreateModal} aria-label="Close modal" className="p-1">
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
            {formError && <ErrorBanner message={formError} />}
            <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-gutter-sm">
              <input
                type="text"
                required
                value={formTitle}
                onChange={(e) => setFormTitle(e.target.value)}
                placeholder="Case Title"
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
              />
              <div className="grid grid-cols-2 gap-gutter-sm">
                <select
                  value={formDifficulty}
                  onChange={(e) => setFormDifficulty(e.target.value as CaseDifficulty)}
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                >
                  <option value="Easy">Easy</option>
                  <option value="Medium">Medium</option>
                  <option value="Hard">Hard</option>
                </select>
                <select
                  value={formStatus}
                  onChange={(e) => setFormStatus(e.target.value as CaseStatus)}
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                >
                  <option value="Active">Active</option>
                  <option value="In Review">In Review</option>
                  <option value="Closed">Closed</option>
                </select>
              </div>
              <textarea
                rows={3}
                value={formDescription}
                onChange={(e) => setFormDescription(e.target.value)}
                placeholder="Case Description..."
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={onCloseCreateModal}
                  className="px-4 py-1.5 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSaving}
                  className="px-4 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60"
                >
                  {isSaving ? 'Saving...' : 'Save Case'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-light-surface-dim/80 dark:bg-dark-surface-container-lowest/80"
        >
          <div className="w-full max-w-md rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-contradiction/50 p-6 flex flex-col gap-gutter-md">
            <h2 id="delete-modal-title" className="font-headline text-headline-md text-contradiction">
              Confirm Case Deletion
            </h2>
            <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Archive {deleteTarget.id}: {deleteTarget.title}?
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                disabled={isDeleting}
                onClick={() => setDeleteTarget(null)}
                className="px-4 py-1.5 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isDeleting}
                onClick={async () => {
                  setIsDeleting(true);
                  try {
                    await onDeleteCase(deleteTarget.id);
                    setDeleteTarget(null);
                  } finally {
                    setIsDeleting(false);
                  }
                }}
                className="px-4 py-1.5 rounded-sm bg-contradiction-container border border-contradiction text-on-contradiction-container font-label text-label-md disabled:opacity-60"
              >
                {isDeleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
};
