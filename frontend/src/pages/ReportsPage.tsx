import React from 'react';
import { FinalReportView } from '../components/FinalReportView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ReportsPage: React.FC = () => {
  const {
    activeCase,
    dataMode,
    updateReport,
    refreshActiveCaseDetails,
    notify,
    navigateToScreen,
  } = useInvestigationWorkspace();
  return (
    <WorkspaceGuard pageTitle="Investigation Reports" pageSubtitle="Versioned Forensic Synthesis">
      {activeCase && (
        <FinalReportView
          activeCase={activeCase}
          dataMode={dataMode}
          onUpdateReport={updateReport}
          onRefreshCase={refreshActiveCaseDetails}
          onNotify={notify}
          onNavigate={navigateToScreen}
        />
      )}
    </WorkspaceGuard>
  );
};
