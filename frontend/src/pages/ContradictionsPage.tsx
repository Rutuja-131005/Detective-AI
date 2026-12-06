import React from 'react';
import { ContradictionCenterView } from '../components/ContradictionCenterView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ContradictionsPage: React.FC = () => {
  const {
    activeCase,
    dataMode,
    updateContradiction,
    addContradictions,
    refreshActiveCaseDetails,
    notify,
    navigateToScreen,
  } = useInvestigationWorkspace();

  return (
    <WorkspaceGuard pageTitle="Contradiction Center" pageSubtitle="Discrepancy Matrix">
      {activeCase && (
        <ContradictionCenterView
          activeCase={activeCase}
          dataMode={dataMode}
          onUpdateContradiction={updateContradiction}
          onAddContradictions={addContradictions}
          onRefreshCase={refreshActiveCaseDetails}
          onNotify={notify}
          onNavigate={navigateToScreen}
        />
      )}
    </WorkspaceGuard>
  );
};
