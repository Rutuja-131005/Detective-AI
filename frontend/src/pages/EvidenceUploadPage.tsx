import React from 'react';
import { EvidenceUploadView } from '../components/EvidenceUploadView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const EvidenceUploadPage: React.FC = () => {
  const {
    activeCase,
    dataMode,
    addQueueItem,
    updateQueueItem,
    commitExtractedEvidence,
    refreshActiveCaseDetails,
    notify,
    navigateToScreen,
  } = useInvestigationWorkspace();

  return (
    <WorkspaceGuard pageTitle="Evidence Upload & Extraction" pageSubtitle="Ingestion Pipeline">
      {activeCase && (
        <EvidenceUploadView
          activeCase={activeCase}
          dataMode={dataMode}
          onAddQueueItem={addQueueItem}
          onUpdateQueueItem={updateQueueItem}
          onCommitExtractedEvidence={commitExtractedEvidence}
          onRefreshCase={refreshActiveCaseDetails}
          onNotify={notify}
          onNavigate={navigateToScreen}
        />
      )}
    </WorkspaceGuard>
  );
};
