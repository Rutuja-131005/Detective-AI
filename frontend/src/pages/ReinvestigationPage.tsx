import React from 'react';
import { ReinvestigationView } from '../components/ReinvestigationView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ReinvestigationPage: React.FC = () => {
  const { activeCase, updateDelta, commitReinvestigation, navigateToScreen } =
    useInvestigationWorkspace();

  return (
    <ReinvestigationView
      activeCase={activeCase}
      onUpdateDelta={updateDelta}
      onCommitReinvestigation={commitReinvestigation}
      onNavigate={navigateToScreen}
    />
  );
};
