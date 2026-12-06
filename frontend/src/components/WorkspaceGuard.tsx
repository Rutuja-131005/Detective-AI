import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';
import { EmptyStatePanel, ErrorBanner, LoadingPanel } from './StatusFeedback';

interface WorkspaceGuardProps {
  pageTitle?: string;
  pageSubtitle?: string;
  requireActiveCase?: boolean;
  children: React.ReactNode;
}

export const WorkspaceGuard: React.FC<WorkspaceGuardProps> = ({
  pageTitle,
  pageSubtitle,
  requireActiveCase = true,
  children,
}) => {
  const navigate = useNavigate();
  const { isLoadingAuth } = useAuth();
  const {
    isLoadingCases,
    casesError,
    refreshCases,
    activeCase,
    openCreateModal,
  } = useInvestigationWorkspace();

  const renderHeader = () =>
    pageTitle ? (
      <div className="mb-2">
        {pageSubtitle && (
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant uppercase">
            {pageSubtitle}
          </span>
        )}
        <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface">
          {pageTitle}
        </h1>
      </div>
    ) : null;

  if (isLoadingAuth || isLoadingCases) {
    return (
      <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
        {renderHeader()}
        <LoadingPanel label="Synchronizing investigation workspace..." />
      </main>
    );
  }

  if (casesError) {
    return (
      <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
        {renderHeader()}
        <ErrorBanner message={casesError} onRetry={() => void refreshCases()} />
      </main>
    );
  }

  if (requireActiveCase && !activeCase) {
    return (
      <main className="flex-1 p-4 lg:p-6 flex flex-col gap-gutter-md max-w-7xl w-full mx-auto">
        {renderHeader()}
        <EmptyStatePanel
          icon="work"
          title="No Investigation Cases Yet"
          description="Create your first case dossier to manage suspects, upload evidence files, and track timeline events."
          actionLabel="Create First Case"
          onAction={() => {
            navigate('/cases');
            openCreateModal(null);
          }}
        />
      </main>
    );
  }

  return <>{children}</>;
};
