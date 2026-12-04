import React from 'react';
import { CaseManagementView } from '../components/CaseManagementView';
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
  );
};
