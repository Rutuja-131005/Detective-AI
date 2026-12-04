import React from 'react';
import { EvidenceConnectionsView } from '../components/EvidenceConnectionsView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ConnectionsPage: React.FC = () => {
  const { activeCase, navigateToScreen } = useInvestigationWorkspace();
  return <EvidenceConnectionsView activeCase={activeCase} onNavigate={navigateToScreen} />;
};
