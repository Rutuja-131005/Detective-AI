import React from 'react';
import { TimelineView } from '../components/TimelineView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const TimelinePage: React.FC = () => {
  const { activeCase, navigateToScreen } = useInvestigationWorkspace();
  return <TimelineView activeCase={activeCase} onNavigate={navigateToScreen} />;
};
