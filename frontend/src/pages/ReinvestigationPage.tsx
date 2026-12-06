import React from 'react';
import { ReinvestigationView } from '../components/ReinvestigationView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ReinvestigationPage: React.FC = () => {
  const {
    activeCase,
    dataMode,
    updateDelta,
    commitReinvestigation,
    refreshActiveCaseDetails,
    notify,
    navigateToScreen,
  } = useInvestigationWorkspace();

  return (
    <WorkspaceGuard pageTitle="Reinvestigation" pageSubtitle="Post-Report Delta">
      {activeCase && (
        <ReinvestigationView
          activeCase={activeCase}
          dataMode={dataMode}
          onUpdateDelta={updateDelta}
          onCommitReinvestigation={commitReinvestigation}
          onRefreshCase={refreshActiveCaseDetails}
          onNotify={notify}
          onNavigate={navigateToScreen}
        />
      )}
    </WorkspaceGuard>
  );
};
