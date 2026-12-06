import React, { useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { CaseDetailsView } from '../components/CaseDetailsView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const CaseDetailsPage: React.FC = () => {
  const { caseId } = useParams<{ caseId: string }>();
  const {
    cases,
    activeCase,
    setActiveCaseId,
    navigateToScreen,
    refreshActiveCaseDetails,
  } = useInvestigationWorkspace();

  useEffect(() => {
    if (caseId && cases.some((c) => c.id === caseId)) {
      setActiveCaseId(caseId);
      void refreshActiveCaseDetails(caseId);
    }
  }, [caseId, cases.length, setActiveCaseId, refreshActiveCaseDetails]);

  const resolvedCase = (caseId && cases.find((c) => c.id === caseId)) || activeCase;

  return (
    <WorkspaceGuard pageTitle="Case Workspace" pageSubtitle="Dossier Details">
      {resolvedCase && (
        <CaseDetailsView activeCase={resolvedCase} onNavigate={navigateToScreen} />
      )}
    </WorkspaceGuard>
  );
};
