import React from 'react';
import { SuspectProfilesView } from '../components/SuspectProfilesView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const SuspectsPage: React.FC = () => {
  const {
    activeCase,
    dataMode,
    showComparisonMatrix,
    saveSuspect,
    deleteSuspect,
    refreshActiveCaseDetails,
    notify,
  } = useInvestigationWorkspace();
  return (
    <WorkspaceGuard pageTitle="Suspect Profiles" pageSubtitle="Persons of Interest">
      {activeCase && (
        <SuspectProfilesView
          activeCase={activeCase}
          dataMode={dataMode}
          showComparisonMatrix={showComparisonMatrix}
          onSaveSuspect={saveSuspect}
          onDeleteSuspect={deleteSuspect}
          onRefreshCase={refreshActiveCaseDetails}
          onNotify={notify}
        />
      )}
    </WorkspaceGuard>
  );
};
