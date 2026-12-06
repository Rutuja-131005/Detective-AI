import React from 'react';
import { EvidenceConnectionsView } from '../components/EvidenceConnectionsView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const ConnectionsPage: React.FC = () => {
  const { activeCase, navigateToScreen } = useInvestigationWorkspace();
  return (
    <WorkspaceGuard pageTitle="Evidence Connections" pageSubtitle="Entity Graph">
      {activeCase && (
        <EvidenceConnectionsView activeCase={activeCase} onNavigate={navigateToScreen} />
      )}
    </WorkspaceGuard>
  );
};
