import React, { useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { CaseDetailsView } from '../components/CaseDetailsView';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const CaseDetailsPage: React.FC = () => {
  const { caseId } = useParams<{ caseId: string }>();
  const { cases, activeCase, setActiveCaseId, navigateToScreen } = useInvestigationWorkspace();

  useEffect(() => {
    if (caseId && cases.some((c) => c.id === caseId)) {
      setActiveCaseId(caseId);
    }
  }, [caseId, cases, setActiveCaseId]);

  const resolvedCase = (caseId && cases.find((c) => c.id === caseId)) || activeCase;

  return <CaseDetailsView activeCase={resolvedCase} onNavigate={navigateToScreen} />;
};
