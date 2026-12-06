import React from 'react';
import { InvestigationChatView } from '../components/InvestigationChatView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const InvestigationChatPage: React.FC = () => {
  const { activeCase, dataMode, addChatTurns, notify, navigateToScreen } =
    useInvestigationWorkspace();
  return (
    <WorkspaceGuard pageTitle="Investigation Chat" pageSubtitle="Evidence-Grounded Inquiry">
      {activeCase && (
        <InvestigationChatView
          activeCase={activeCase}
          dataMode={dataMode}
          onAddChatTurns={addChatTurns}
          onNotify={notify}
          onNavigate={navigateToScreen}
        />
      )}
    </WorkspaceGuard>
  );
};
