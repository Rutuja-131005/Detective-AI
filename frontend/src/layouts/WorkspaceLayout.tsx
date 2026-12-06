import React from 'react';
import { Outlet, useNavigate } from 'react-router-dom';
import { AppErrorBoundary } from '../components/AppErrorBoundary';
import { AppHeader } from '../components/AppHeader';
import { ToastStack } from '../components/StatusFeedback';
import { useAuth } from '../hooks/useAuth';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const WorkspaceLayout: React.FC = () => {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const {
    activeScreen,
    navigateToScreen,
    cases,
    activeCase,
    setActiveCaseId,
    setSelectedEvidenceId,
    totalContradictions,
    globalSearch,
    setGlobalSearch,
    auditStream,
    openCreateModal,
    evidenceViewMode,
    setEvidenceViewMode,
    showComparisonMatrix,
    toggleComparisonMatrix,
    exportReportMarkdown,
    isDark,
    toggleTheme,
    dataMode,
    exitDemoMode,
    toasts,
    dismissToast,
  } = useInvestigationWorkspace();

  return (
    <AppErrorBoundary>
      <div className="min-h-screen flex flex-col bg-light-surface dark:bg-dark-surface text-light-on-surface dark:text-dark-on-surface font-body">
        <AppHeader
          activeScreen={activeScreen}
          onNavigate={navigateToScreen}
          cases={cases}
          activeCase={activeCase}
          onSelectCase={(id) => {
            setActiveCaseId(id);
            setSelectedEvidenceId(null);
          }}
          totalContradictions={totalContradictions}
          globalSearch={globalSearch}
          onGlobalSearchChange={setGlobalSearch}
          auditStream={auditStream}
          onOpenNewCase={() => openCreateModal(null)}
          evidenceViewMode={evidenceViewMode}
          onSetEvidenceViewMode={setEvidenceViewMode}
          showComparisonMatrix={showComparisonMatrix}
          onToggleComparisonMatrix={toggleComparisonMatrix}
          onExportReportPdf={exportReportMarkdown}
          onPrintReport={() => window.print()}
          isDark={isDark}
          onToggleTheme={toggleTheme}
          user={user}
          dataMode={dataMode}
          onOpenAuth={() => navigate('/login')}
          onLogout={() => {
            void logout();
            navigate('/login');
          }}
          onExitDemoMode={exitDemoMode}
        />
        <Outlet />
        <ToastStack toasts={toasts} onDismiss={dismissToast} />
      </div>
    </AppErrorBoundary>
  );
};
