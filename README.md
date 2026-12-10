<!-- Owner: Shared | Module: Infrastructure -->
# TenderGuard

**TenderGuard** is an AI-assisted public procurement integrity and anti-corruption platform designed to detect bid rigging, cartel collusion, restrictive tender clauses, and post-award contract anomalies across the full procurement lifecycle.

## Module Ownership

| Team Member | Module | Backend Path | Frontend Path | Core Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| **Chinmay** | Tender Intelligence | `backend/app/modules/tender/` | `frontend/src/modules/tender/` | Tender ingestion, document parsing, restrictive clause detection, price & similarity analysis |
| **Vishal** | Bidder & Cartel Detection | `backend/app/modules/bidder/` | `frontend/src/modules/bidder/` | Company registry, relationship graphs, bid evaluation, cartel & price anomaly detection |
| **Sushanth** | Investigation & Case Mgmt | `backend/app/modules/investigation/` | `frontend/src/modules/investigation/` | Case lifecycle, evidence vault, investigator assignments, AI alert explanation & reporting |
| **Apeksha** | Contracts & Health Analytics | `backend/app/modules/contracts/` | `frontend/src/modules/contracts/` | Post-award contract tracking, change orders, cost/deadline anomaly detection, health metrics |

## Git Branch Workflow

All development follows a strict protected branch model:

```text
main ──▶ develop ──▶ feature/<owner>-<module>-<short-description>
```

1. `main`: Production-ready releases only. Direct pushes are prohibited.
2. `develop`: Integration branch for verified module pull requests.
3. `feature/*`: Short-lived feature branches created from `develop` (e.g., `feature/chinmay-tender-clause-analyzer`).

See [docs/development_rules.md](docs/development_rules.md) for PR review, shared contract rules, and migration policies.

## Local Setup

### Option 1: Docker Compose (Recommended)

```bash
cp backend/.env.example backend/.env
docker-compose up --build
```

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:8000
- **API Docs (Swagger)**: http://localhost:8000/docs

### Option 2: Local Development

#### Backend (Python 3.11+ / FastAPI)
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

#### Frontend (React + Vite + TypeScript)
```bash
cd frontend
npm install
npm run dev
```

#### Running Tests
```bash
cd backend
pytest
```
