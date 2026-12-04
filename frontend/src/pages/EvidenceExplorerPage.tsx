import React, { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { EvidenceExplorerView } from '../components/EvidenceExplorerView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const EvidenceExplorerPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const queryEvidenceId = searchParams.get('id');
  const {
    activeCase,
    evidenceViewMode,
    selectedEvidenceId,
    setSelectedEvidenceId,
    globalSearch,
  } = useInvestigationWorkspace();

  useEffect(() => {
    if (queryEvidenceId) {
      setSelectedEvidenceId(queryEvidenceId);
    }
  }, [queryEvidenceId, setSelectedEvidenceId]);

  return (
    <EvidenceExplorerView
      activeCase={activeCase}
      viewMode={evidenceViewMode}
      selectedEvidenceId={queryEvidenceId || selectedEvidenceId}
      onSelectEvidence={setSelectedEvidenceId}
      initialSearch={globalSearch}
    />
  );
};
