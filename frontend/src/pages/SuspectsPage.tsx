import React from 'react';
import { SuspectProfilesView } from '../components/SuspectProfilesView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const SuspectsPage: React.FC = () => {
  const { activeCase, showComparisonMatrix } = useInvestigationWorkspace();
  return (
    <SuspectProfilesView
      activeCase={activeCase}
      showComparisonMatrix={showComparisonMatrix}
    />
  );
};
