<!-- Owner: Shared | Module: Documentation -->
# TenderGuard Architecture

## Overview

TenderGuard uses a **modular monolith** architecture on the backend (`FastAPI` + `SQLAlchemy` + `PostgreSQL 16`) paired with a **feature-sliced React + TypeScript** frontend (`Vite` + `Tailwind CSS`). Each of the four domain modules is owned independently by one engineer and communicates strictly through shared contracts (`app/shared/enums.py`, `app/shared/schemas.py`, and REST API endpoints under `/api/v1`).

## High-Level System Diagram

```text
+-------------------------------------------------------------------+
|                     Frontend (React + Vite)                       |
|  [Tender UI]  [Bidder/Cartel UI]  [Investigation UI]  [Contracts] |
+---------------------------------+---------------------------------+
                                  | HTTPS / JSON (APIResponse[T])
                                  v
+-------------------------------------------------------------------+
|                   Backend API Gateway (/api/v1)                   |
|           FastAPI + JWT Auth + Shared Enums/Exceptions            |
+--------+-----------------+-------------------+--------------------+
         |                 |                   |
         v                 v                   v
+----------------+ +----------------+ +-----------------+ +------------------+
| Tender Module  | | Bidder Module  | | Investigation   | | Contracts Module |
| (Chinmay)      | | (Vishal)       | | (Sushanth)      | | (Apeksha)        |
| /tenders       | | /bidders       | | /investigations | | /contracts       |
| PyMuPDF + AI   | | NetworkX + ML  | | Case/Evidence   | | Cost/Deadline AI |
+--------+-------+ +--------+-------+ +--------+--------+ +---------+--------+
         |                  |                  |                    |
         +------------------+---------+--------+--------------------+
                                      |
                                      v
                +-------------------------------------------+
                | PostgreSQL 16 + Local/Object File Storage |
                +-------------------------------------------+
```

## Module Boundaries & Ownership

1. **Auth (`backend/app/auth/`)**: User registration, JWT authentication, and RBAC dependencies.
2. **Tender (`backend/app/modules/tender/`, Owner: Chinmay)**: Tender lifecycle, PDF document parsing via PyMuPDF, restrictive clause scoring, document similarity, and baseline price checks.
3. **Bidder (`backend/app/modules/bidder/`, Owner: Vishal)**: Company profiles, director/address/IP relationship graphs via NetworkX, bid ingestion, cartel detection, and risk alerts.
4. **Investigation (`backend/app/modules/investigation/`, Owner: Sushanth)**: Alert-to-case escalation, evidence file vault, investigator assignment, audit logs, and Ollama-assisted case narratives.
5. **Contracts (`backend/app/modules/contracts/`, Owner: Apeksha)**: Post-award contract tracking, change order monitoring, cost/deadline anomaly AI, and procurement health analytics.

## Architectural Rules

- **Zero Circular Imports**: Domain modules never import ORM models or routers from sibling modules; cross-module references use UUID foreign keys (`ForeignKey("table.id")`) and REST/DTO contracts.
- **Uniform Response Envelope**: Every endpoint returns `APIResponse[T]` (`{ success, message, data, error }`).
- **Local AI Privacy**: Optional LLM reasoning (`alert_explainer`, `clause_analyzer`, `report_generator`) targets local `OLLAMA_BASE_URL` with deterministic rule-based fallbacks when offline.
