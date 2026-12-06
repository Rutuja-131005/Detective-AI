import React from 'react';
import { TimelineView } from '../components/TimelineView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const TimelinePage: React.FC = () => {
  const { activeCase, dataMode, navigateToScreen } = useInvestigationWorkspace();
  return (
    <WorkspaceGuard pageTitle="Case Timeline" pageSubtitle="Chronological Reconstruction">
      {activeCase && (
        <TimelineView
          activeCase={activeCase}
          dataMode={dataMode}
          onNavigate={navigateToScreen}
        />
      )}
    </WorkspaceGuard>
  );
};
