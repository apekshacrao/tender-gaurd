<!-- Owner: Shared | Module: Documentation -->
# TenderGuard Frontend Implementation Summary (`CHANGES.md`)

## What Was Built

### 1. Design System & Shared UI (`frontend/src/`)
- **Colour tokens & typography** ([`index.css`](frontend/src/styles/index.css), [`tailwind.config.js`](frontend/tailwind.config.js), [`main.tsx`](frontend/src/app/main.tsx)): Strictly limited to `--paper` (`#DCE3E4`), `--ink` (`#14202B`), `--slate` (`#4A5B68`), `--line` (`#A9B8BE`), `--teal` (`#1F7A7A`), `--alert` (`#D8432F`), `--review` (`#C58B12`), and `--panel` (`#EEF2F2`). Bundled local `@fontsource/spectral` (weight 500 headings) and `@fontsource/atkinson-hyperlegible` (body) with a runtime font-check fallback notice.
- **UI Primitives** (`frontend/src/shared/components/ui/`): Custom Radix-backed `Button` (44px min height, `12px 20px` padding, `whitespace-nowrap`, `180ms` hover, `90ms` press scale, `3px --teal` focus ring, width-preserving loading spinner), `Table` (`2px --ink` headers, `1px --line` rows, `120ms` `--panel` hover), `Tabs`, `Dialog`, `Sheet`, `Tooltip`, `Badge`, and `Skeleton`.
- **Shared Layout & Formatters**: [`DashboardLayout.tsx`](frontend/src/shared/layouts/DashboardLayout.tsx) (`260px` desktop sidebar with `200ms` sliding `2px --ink` active underline; collapses at `820px` and below into a top bar + `Sheet`), [`DataState.tsx`](frontend/src/shared/components/DataState.tsx) (loading skeleton, empty explanation + next action, error + Retry button, success), [`CountUpValue.tsx`](frontend/src/shared/components/CountUpValue.tsx) (`600ms` count-up disabled under `prefers-reduced-motion`), [`ReactBitsMotif.tsx`](frontend/src/shared/components/ReactBitsMotif.tsx), and [`formatters.ts`](frontend/src/shared/utils/formatters.ts) (Indian `₹` lakhs/crores formatting, 1-decimal conditional percentages, `"11 Dec 2026"` dates, `"2 days ago"` relative times).

### 2. Six Pages & Live Endpoint Data
1. **Overview (`/`)** — [`OverviewPage.tsx`](frontend/src/modules/overview/pages/OverviewPage.tsx):
   - Displays three live KPI counts (`Monitored tenders`, `Awaiting review`, `Open cases`), lifecycle stage links, ranked priority findings from `/tenders/`, `/bidders/alerts`, `/investigations/cases`, and `/contracts/`, plus a Recharts bar chart of `entity_resolution_breakdown` from `GET /api/v1/intelligence/overview` (`8,80,829` historical rows).
2. **Tender review (`/tenders`)** — [`TenderListPage.tsx`](frontend/src/modules/tender/pages/TenderListPage.tsx):
   - Lists tenders awaiting review vs all tenders (`GET /api/v1/tenders/`), allows registering tenders (`POST /api/v1/tenders/`), uploading RFPs (`POST /api/v1/tenders/{id}/documents`), and running AI clause analysis (`POST /api/v1/tenders/{id}/analyze`).
3. **Bidder network (`/bidders`)** — [`BidderAnalysisPage.tsx`](frontend/src/modules/bidder/pages/BidderAnalysisPage.tsx) & [`BidderNetworkGraph.tsx`](frontend/src/modules/bidder/components/BidderNetworkGraph.tsx):
   - Renders an interactive Three.js WebGL supplier-relationship graph (with static SVG fallback if WebGL is unavailable and `IntersectionObserver` off-screen pause) from `GET /api/v1/bidders`, `GET /api/v1/bidders/{id}/intelligence/relationships`, and `GET /api/v1/bidders/{id}/participations`, alongside minimum-awards and pairing-weight filters.
4. **Cases (`/cases`)** — [`InvestigationDashboardPage.tsx`](frontend/src/modules/investigation/pages/InvestigationDashboardPage.tsx):
   - Lists open/all cases (`GET /api/v1/investigations/cases`) with officer assignment (`POST /cases/{id}/assign`), evidence addition (`POST /cases/{id}/evidence`), dated audit log feed (`POST /cases/{id}/logs`), AI brief (`GET /cases/{id}/ai-brief`), and case closure behind a `Dialog` confirmation modal (`PATCH /cases/{id}/status`).
5. **Contracts (`/contracts`)** — [`ContractMonitorPage.tsx`](frontend/src/modules/contracts/pages/ContractMonitorPage.tsx):
   - Displays portfolio health KPIs (`GET /api/v1/contracts/analytics/health`), contract table sortable by `% Change`, amendment history drawer (`GET /contracts/{id}/history`), amendment creation (`POST /contracts/{id}/changes`), and anomaly check (`POST /contracts/{id}/analyze`).
6. **Reports (`/reports`)** — [`ReportsPage.tsx`](frontend/src/modules/reports/pages/ReportsPage.tsx):
   - Previews three live report types (Dataset & bidder intelligence summary with Recharts chart, Post-award contract health summary, Investigation case vigilance dossier) and explicitly reports that backend export is not supported yet instead of faking a download.

## Blocked / Missing Backend Functionality
- **Tender status review & escalation**: Missing `PATCH /api/v1/tenders/{tender_id}/status` to mark a tender reviewed, and `POST /api/v1/investigations/cases` rejects `"tender"` as `source_module` (`Literal["bidder", "contracts"]`).
- **Officer directory**: Missing `GET /api/v1/users` to populate an officer selector in Cases; officer UUIDs are entered manually.
- **Stage 3 Parquet datasets (`award_records`, `integrated_tenders`)**: Currently unavailable in this environment (`DATA_SOURCE_UNAVAILABLE`), so `/bidders/{id}/awards` surfaces that API message while `/bidders` and `/bidders/{id}/intelligence/relationships` load live data.
- **Report export & date filtering**: Missing `POST /api/v1/reports/export` (CSV/PDF export) and server-side `date_from`/`date_to` parameters on `/contracts/analytics/health` and `/investigations/cases`.
- **Visual reference comparison**: `tenderguard-theme-reference.html` was not attached in the workspace/request, so pixel-by-pixel diffing against that HTML file could not be run; all tokens, typography, layout, buttons, and motion rules were implemented strictly from the prompt specification.

### Workflow context follow-up
- Added the shared lifecycle context strip to every route with links for pre-publish audit, pre-award cartel hold, cross-department investigation, and post-award overrun monitoring. `/network` now redirects to the existing `/bidders` page so both requested and established links resolve.
- The shared strip displays the authenticated role only when `GET /api/v1/auth/me` provides it. Role switching and portal-event ingestion are explicitly disabled/unavailable because no matching backend routes exist; see [docs/endpoints.md](docs/endpoints.md).
- Tender, case, and contract detail remain list-row sheets rather than bookmarkable `/:id` routes; this frontend route gap and the missing unified tender context are documented in [docs/endpoints.md](docs/endpoints.md).

## Frontend Alignment & Demo Polish
- **`frontend/src/shared/layouts/DashboardLayout.tsx`**: Removed disabled `Signed-in role` dropdown and `Ingest tender event` limitation banners; streamlined the top lifecycle strip into a compact 4-stage navigation bar (`1. Tender intelligence`, `2. Bidder intelligence`, `3. Investigation intelligence`, `4. Contract intelligence`) with `2px` `--ink` border and `--panel` active tint.
- **`frontend/src/modules/overview/services/overviewService.ts` & `OverviewPage.tsx`**:
  - Promoted a 4-metric live KPI strip (`Bidder rows analyzed`, `Profiles needing review` in `--review`, `Monitored tenders`, `Open investigation cases` in `--alert` when `> 0`).
  - Updated the `Bidder entity resolution distribution` Recharts bar chart to use a logarithmic Y-axis (`scale="log"`) and direct formatted count labels above every bar (`LabelList`).
  - Updated the empty-state prompt and primary CTA to `"Upload tender PDF / CSV"` (`/tenders?upload=1`).
- **`frontend/src/modules/tender/pages/TenderListPage.tsx`**: Replaced `"Register tender"` terminology with `"Upload tender PDF / CSV"`, added `?upload=1` auto-open support and an inline `.pdf`/`.docx` attachment input on tender ingestion, and replaced disabled bottom escalation banners with `"Create investigation case"` and `"Inspect bidder network"` actions.
- **`frontend/src/modules/bidder/hooks/useBidderOverview.ts` & `BidderAnalysisPage.tsx`**: Preferred a `needs_review` company (`PYROTECH ELECTRONICS (P) LTD` when present) as initial selection, added a `"Focus: PYROTECH ELECTRONICS (P) LTD"` quick-select button, updated signal headings to `"Warning signals & alerts for review"`, and updated the primary button to `"Create investigation case"`.
- **`frontend/src/modules/investigation/pages/InvestigationDashboardPage.tsx`**: Updated header copy to reflect case creation from tender/bidder alerts, evidence attachment, officer assignment, and findings.
- **`frontend/src/modules/contracts/pages/ContractMonitorPage.tsx`**: Updated header copy to focus on post-award cost escalation, deadline extensions, and contract modifications, and added `"Escalate to case"` in the contract drawer.
- **`frontend/src/modules/reports/pages/ReportsPage.tsx`**: Filtered out `0`-count rows from the dataset summary table, formatted `snake_case` dataset keys to sentence case, and applied `scale="log"` + `LabelList` to the `Entity resolution grouped counts` chart.
