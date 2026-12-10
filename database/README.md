<!-- Owner: Shared | Module: Database -->
# Database Management

This directory stores database migration artifacts and deterministic seed scripts for **TenderGuard**.

## Directory Structure

- `migrations/`: Alembic revision history and SQL migration snapshots.
- `seed_data/`: Sample procurement tenders, shell company networks, alerts, cases, and contracts for local testing.

## Commands

```bash
# Create a new migration (run from backend/)
alembic revision --autogenerate -m "describe_change"

# Apply migrations
alembic upgrade head
```

## Rules

1. Every schema change across `tender`, `bidder`, `investigation`, or `contracts` must be coordinated in `develop` before merging.
2. Primary keys across all domain tables must use `UUID`.
3. Monetary fields must use `Numeric(14, 2)` and timestamps must be stored in UTC (`TIMESTAMP WITH TIME ZONE`).
