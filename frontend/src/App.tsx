import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './hooks/useAuth';
import { InvestigationWorkspaceProvider } from './hooks/useInvestigationWorkspace';
import { WorkspaceLayout } from './layouts/WorkspaceLayout';
import { CaseDetailsPage } from './pages/CaseDetailsPage';
import { CasesPage } from './pages/CasesPage';
import { ConnectionsPage } from './pages/ConnectionsPage';
import { ContradictionsPage } from './pages/ContradictionsPage';
import { DashboardPage } from './pages/DashboardPage';
import { EvidenceExplorerPage } from './pages/EvidenceExplorerPage';
import { EvidenceUploadPage } from './pages/EvidenceUploadPage';
import { InvestigationChatPage } from './pages/InvestigationChatPage';
import { ReinvestigationPage } from './pages/ReinvestigationPage';
import { ReportsPage } from './pages/ReportsPage';
import { SuspectsPage } from './pages/SuspectsPage';
import { TimelinePage } from './pages/TimelinePage';

export const AppRoutes: React.FC = () => (
  <AuthProvider>
    <InvestigationWorkspaceProvider>
      <Routes>
        <Route element={<WorkspaceLayout />}>
          <Route path="/login" element={<Navigate to="/" replace />} />
          <Route path="/register" element={<Navigate to="/" replace />} />
          <Route path="/" element={<DashboardPage />} />
          <Route path="/dashboard" element={<Navigate to="/" replace />} />
          <Route path="/cases" element={<CasesPage />} />
          <Route path="/cases/:caseId" element={<CaseDetailsPage />} />
          <Route path="/evidence" element={<EvidenceExplorerPage />} />
          <Route path="/evidence/upload" element={<EvidenceUploadPage />} />
          <Route path="/timeline" element={<TimelinePage />} />
          <Route path="/contradictions" element={<ContradictionsPage />} />
          <Route path="/suspects" element={<SuspectsPage />} />
          <Route path="/connections" element={<ConnectionsPage />} />
          <Route path="/chat" element={<InvestigationChatPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/reinvestigation" element={<ReinvestigationPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </InvestigationWorkspaceProvider>
  </AuthProvider>
);

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
