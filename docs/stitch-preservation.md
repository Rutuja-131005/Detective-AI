# Stitch UI Preservation Notes

All 12 Google Stitch screens from `/design/*.html` are preserved intact under `frontend/src/components/` and routed via React Router in `frontend/src/pages/`:

1. **Dashboard** (`/`) — `DashboardView`
2. **Case Management** (`/cases`) — `CaseManagementView`
3. **Case Details** (`/cases/:caseId`) — `CaseDetailsView`
4. **Evidence Upload** (`/evidence/upload`) — `EvidenceUploadView`
5. **Evidence Explorer** (`/evidence`) — `EvidenceExplorerView`
6. **Timeline** (`/timeline`) — `TimelineView`
7. **Contradiction Center** (`/contradictions`) — `ContradictionCenterView`
8. **Suspect Profiles** (`/suspects`) — `SuspectProfilesView`
9. **Evidence Connections** (`/connections`) — `EvidenceConnectionsView`
10. **Investigation Chat** (`/chat`) — `InvestigationChatView`
11. **Final Investigation Report** (`/reports`) — `FinalReportView`
12. **Reinvestigation** (`/reinvestigation`) — `ReinvestigationView`

All Stitch color tokens (`cyan-accent`, `verified`, `warning`, `contradiction`, light/dark Material surface tiers), typography (`Wix Madefor Display`, `Radio Canada Big`, `Spline Sans Mono`, `Material Symbols Outlined`), and spacing tokens remain untouched in `frontend/src/styles/index.css`.
