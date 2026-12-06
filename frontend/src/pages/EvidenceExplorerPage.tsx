import React, { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { EvidenceExplorerView } from '../components/EvidenceExplorerView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const EvidenceExplorerPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const queryEvidenceId = searchParams.get('id');
  const {
    activeCase,
    dataMode,
    evidenceViewMode,
    selectedEvidenceId,
    setSelectedEvidenceId,
    refreshActiveCaseDetails,
    notify,
    navigateToScreen,
    globalSearch,
  } = useInvestigationWorkspace();

  useEffect(() => {
    if (queryEvidenceId) {
      setSelectedEvidenceId(queryEvidenceId);
    }
  }, [queryEvidenceId, setSelectedEvidenceId]);

  return (
    <WorkspaceGuard pageTitle="Evidence Explorer" pageSubtitle="Indexed Source Artifacts">
      {activeCase && (
        <EvidenceExplorerView
          activeCase={activeCase}
          dataMode={dataMode}
          viewMode={evidenceViewMode}
          selectedEvidenceId={queryEvidenceId || selectedEvidenceId}
          onSelectEvidence={setSelectedEvidenceId}
          onRefreshCase={refreshActiveCaseDetails}
          onNotify={notify}
          onNavigate={navigateToScreen}
          initialSearch={globalSearch}
        />
      )}
    </WorkspaceGuard>
  );
};
