import React from 'react';
import { ContradictionCenterView } from '../components/ContradictionCenterView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ContradictionsPage: React.FC = () => {
  const { activeCase, updateContradiction, addContradictions, navigateToScreen } =
    useInvestigationWorkspace();

  return (
    <ContradictionCenterView
      activeCase={activeCase}
      onUpdateContradiction={updateContradiction}
      onAddContradictions={addContradictions}
      onNavigate={navigateToScreen}
    />
  );
};
