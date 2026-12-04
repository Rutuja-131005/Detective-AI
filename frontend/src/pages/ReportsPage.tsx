import React from 'react';
import { FinalReportView } from '../components/FinalReportView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ReportsPage: React.FC = () => {
  const { activeCase, updateReport, navigateToScreen } = useInvestigationWorkspace();
  return (
    <FinalReportView
      activeCase={activeCase}
      onUpdateReport={updateReport}
      onNavigate={navigateToScreen}
    />
  );
};
