import React from 'react';
import { InvestigationChatView } from '../components/InvestigationChatView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const InvestigationChatPage: React.FC = () => {
  const { activeCase, addChatTurns, navigateToScreen } = useInvestigationWorkspace();
  return (
    <InvestigationChatView
      activeCase={activeCase}
      onAddChatTurns={addChatTurns}
      onNavigate={navigateToScreen}
    />
  );
};
