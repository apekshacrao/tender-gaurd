<!-- Owner: Shared | Module: Documentation -->
# Development Rules & Team Conventions

## 1. Ownership & Boundaries
- Only modify files inside your assigned module unless a shared contract change is approved by all 4 owners.
- Every file must include an ownership header at the top:
  - Python / YAML / Shell: `# Owner: <Name> | Module: <Module>`
  - TypeScript / CSS: `// Owner: <Name> | Module: <Module>`
  - Markdown / HTML: `<!-- Owner: <Name> | Module: <Module> -->`

## 2. Backend Coding Standards
- Python 3.11+ with strict type hints and Pydantic v2 models.
- All endpoints must return `APIResponse[T]` from `app.shared.schemas`.
- Never import ORM models or services across sibling modules directly; reference foreign tables by string table name (e.g., `ForeignKey("tenders.id")`).
- All database IDs must be `UUID` and monetary columns `Numeric(14, 2)` in UTC.

## 3. Frontend Coding Standards
- React 18 + TypeScript + Tailwind CSS.
- All API calls must go through `src/shared/api/client.ts` and mirror `src/shared/types/contracts.ts` and `src/shared/types/enums.ts`.
- Keep module UI components, hooks, services, and pages inside `src/modules/<module>/`.

## 4. Git & PR Checklist
- Branch from `develop`: `feature/<owner>-<module>-<topic>`.
- Run `pytest` in `backend/` and `npm run build` in `frontend/` before opening a PR.
- Never commit `.env` files, database binaries (`*.db`), or uploaded documents under `storage/uploads/*`.
