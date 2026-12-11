<!-- Owner: Shared | Module: Infrastructure -->
# TenderGuard

TenderGuard is an AI-assisted platform for public procurement integrity. It helps detect bid rigging, cartel collusion, restrictive tender clauses, and post-award contract anomalies across the full procurement lifecycle.

## Team and Modules

| Team Member | Module | Backend | Frontend | Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| **Chinmay** | Tender Intelligence | `backend/app/modules/tender/` | `frontend/src/modules/tender/` | Tender ingestion, document parsing, restrictive clause detection, price and similarity analysis |
| **Vishal** | Bidder and Cartel Detection | `backend/app/modules/bidder/` | `frontend/src/modules/bidder/` | Company registry, relationship graphs, bid evaluation, cartel and price anomaly detection |
| **Sushanth** | Investigation and Case Management | `backend/app/modules/investigation/` | `frontend/src/modules/investigation/` | Case lifecycle, evidence vault, investigator assignments, AI alert explanations and reporting |
| **Apeksha** | Contracts and Health Analytics | `backend/app/modules/contracts/` | `frontend/src/modules/contracts/` | Post-award contract tracking, change orders, cost and deadline anomaly detection, health metrics |

## Getting Started

The fastest way to run the full stack is with Docker Compose.

```bash
cp backend/.env.example backend/.env
docker-compose up --build
```

Once the containers are up, the services are available at:

- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- Swagger API docs: http://localhost:8000/docs

### Running Locally Without Docker

**Backend** (Python 3.11+, FastAPI)

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

**Frontend** (React, Vite, TypeScript)

```bash
cd frontend
npm install
npm run dev
```

## Running Tests

```bash
cd backend
pytest
```

## Contributing

All development follows a protected branch model:

```text
main ──▶ develop ──▶ feature/<owner>-<module>-<short-description>
```

- `main` holds production-ready releases only. Direct pushes are not allowed.
- `develop` is the integration branch for verified module pull requests.
- `feature/*` branches are short-lived and created from `develop`. For example: `feature/chinmay-tender-clause-analyzer`.

See [docs/development_rules.md](docs/development_rules.md) for PR review, shared contract rules, and migration policies.
