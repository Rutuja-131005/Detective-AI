import React from 'react';
import { CaseManagementView } from '../components/CaseManagementView';
import { WorkspaceGuard } from '../components/WorkspaceGuard';
import { useInvestigationWorkspace } from '../hooks/useInvestigationWorkspace';

export const CasesPage: React.FC = () => {
  const {
    cases,
    navigateToScreen,
    saveCase,
    deleteCase,
    createModalOpen,
    openCreateModal,
    closeCreateModal,
    editingCase,
  } = useInvestigationWorkspace();

  return (
    <WorkspaceGuard pageTitle="Case Management" pageSubtitle="Dossier Registry" requireActiveCase={false}>
      <CaseManagementView
        cases={cases}
        onNavigate={navigateToScreen}
        onSaveCase={saveCase}
        onDeleteCase={deleteCase}
        isCreateModalOpen={createModalOpen}
        onOpenCreateModal={(c) => openCreateModal(c || null)}
        onCloseCreateModal={closeCreateModal}
        editingCase={editingCase}
      />
    </WorkspaceGuard>
  );
};
