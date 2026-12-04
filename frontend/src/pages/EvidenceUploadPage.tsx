import React from 'react';
import { EvidenceUploadView } from '../components/EvidenceUploadView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const EvidenceUploadPage: React.FC = () => {
  const {
    activeCase,
    addQueueItem,
    updateQueueItem,
    commitExtractedEvidence,
    navigateToScreen,
  } = useInvestigationWorkspace();

  return (
    <EvidenceUploadView
      activeCase={activeCase}
      onAddQueueItem={addQueueItem}
      onUpdateQueueItem={updateQueueItem}
      onCommitExtractedEvidence={commitExtractedEvidence}
      onNavigate={navigateToScreen}
    />
  );
};
