import React from 'react';
import { DashboardView } from '../components/DashboardView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const DashboardPage: React.FC = () => {
  const { cases, auditStream, navigateToScreen } = useInvestigationWorkspace();
  return <DashboardView cases={cases} auditStream={auditStream} onNavigate={navigateToScreen} />;
};
