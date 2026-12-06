import React from 'react';
import { useNavigate } from 'react-router-dom';
import { DashboardView } from '../components/DashboardView';
import { useAuth } from '../hooks/useAuth';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const {
    cases,
    auditStream,
    navigateToScreen,
    isLoadingCases,
    casesError,
    refreshCases,
    dataMode,
    enterDemoMode,
    openCreateModal,
  } = useInvestigationWorkspace();

  return (
    <DashboardView
      cases={cases}
      auditStream={auditStream}
      onNavigate={navigateToScreen}
      isLoading={isLoadingCases}
      error={casesError}
      onRetry={() => void refreshCases()}
      isAuthenticated={isAuthenticated}
      dataMode={dataMode}
      onOpenAuth={() => navigate('/login')}
      onOpenCreateCase={() => {
        navigate('/cases');
        openCreateModal(null);
      }}
      onEnterDemoMode={enterDemoMode}
    />
  );
};
