<!-- Owner: Shared | Module: Database -->
# TenderGuard Database Setup Guide

This guide explains how to configure the local **PostgreSQL** development environment for **TenderGuard** on Windows, connect with **pgAdmin 4**, set up `backend/.env`, and verify database connectivity safely.

---

## 1. Prerequisites & Required Versions

- **PostgreSQL**: PostgreSQL 16+ (local machine verified with **PostgreSQL 18**, service `postgresql-x64-18`, port `5432`)
- **pgAdmin 4**: Included with PostgreSQL 18 (`C:\Program Files\PostgreSQL\18\pgAdmin 4` / Start Menu → *PostgreSQL 18 → pgAdmin 4*)
- **Python**: **Python 3.11 or 3.12** (recommended per project docs; Python 3.11+ required)

---

## 2. Start & Verify the PostgreSQL Windows Service

Open **PowerShell as Administrator** (working directory can be any folder):

```powershell
# Check service status
Get-Service postgresql-x64-18

# Start the PostgreSQL service if Stopped
Start-Service postgresql-x64-18

# Verify PostgreSQL is accepting connections on port 5432
& "C:\Program Files\PostgreSQL\18\bin\pg_isready.exe" -h localhost -p 5432
```

Expected output from `pg_isready`:
```text
localhost:5432 - accepting connections
```

---

## 3. Connect Using pgAdmin 4

1. Open **pgAdmin 4** from the Windows Start Menu (*PostgreSQL 18 → pgAdmin 4*).
2. If prompted, enter your pgAdmin master password.
3. In the left **Object Explorer**, expand **Servers**.
   - If **PostgreSQL 18** is already listed, right-click it → **Connect Server**, enter your `postgres` superuser password, and skip to Step 4.
   - If no server is listed, right-click **Servers** → **Register → Server...**:
     - **General tab**: Name = `TenderGuard Local (PG 18)`
     - **Connection tab**:
       - Host name/address: `localhost`
       - Port: `5432`
       - Maintenance database: `postgres`
       - Username: `postgres`
       - Password: *(your PostgreSQL `postgres` superuser password)*
       - Optionally check **Save password** for local convenience, then click **Save**.

---

## 4. Create the Dedicated Role (`tenderguard_app`) and Database (`tenderguard_db`)

Avoid running the backend application as the `postgres` superuser. Create a dedicated application role and database instead.

### Method A — Using pgAdmin 4 GUI

1. **Create the application role**:
   - Expand **Servers → PostgreSQL 18**.
   - Right-click **Login/Group Roles → Create → Login/Group Role...**
   - **General tab**: Name = `tenderguard_app`
   - **Definition tab**: Password = *(choose a strong password and store it safely)*
   - **Privileges tab**: Enable **Can login?** = `Yes` (leave **Superuser?** = `No`)
   - Click **Save**.
2. **Create the database**:
   - Right-click **Servers → PostgreSQL 18 → Databases → Create → Database...**
   - **General tab**:
     - Database: `tenderguard_db`
     - Owner: `tenderguard_app`
   - Click **Save**.

### Method B — Using pgAdmin Query Tool (SQL)

1. Select the `postgres` database under **Servers → PostgreSQL 18 → Databases**, then open **Tools → Query Tool**.
2. Run each statement carefully (replace `YOUR_STRONG_PASSWORD` with your chosen password, and do **not** commit passwords to Git):

```sql
-- 1. Create the non-superuser application role (skip if it already exists)
CREATE ROLE tenderguard_app WITH LOGIN PASSWORD 'YOUR_STRONG_PASSWORD';

-- 2. Create the development database owned by tenderguard_app (skip if it already exists)
CREATE DATABASE tenderguard_db OWNER tenderguard_app;
```

To verify both exist:

```sql
SELECT rolname, rolsuper, rolcanlogin FROM pg_roles WHERE rolname = 'tenderguard_app';
SELECT datname FROM pg_database WHERE datname = 'tenderguard_db';
```

---

## 5. Python Virtual Environment & Dependencies

Run all commands below from **`backend/`** (`c:\Users\Vishal S Naik\MyProjects\tender-gaurd\backend`):

```powershell
# Create virtual environment with Python 3.11 (or 3.12)
py -3.11 -m venv .venv

# Activate the virtual environment (PowerShell)
.\.venv\Scripts\Activate.ps1

# Upgrade pip and install backend dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Verify key imports (still from **`backend/`** with `.venv` active):

```powershell
python -c "import fastapi, sqlalchemy, psycopg2, alembic, pydantic, pydantic_settings, pandas, numpy, networkx, sklearn, pymupdf, jose, passlib; print('All imports OK')"
```

---

## 6. Configure `backend/.env`

From **`backend/`**:

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env` (never commit this file; it is listed in `.gitignore`) and replace `YOUR_PASSWORD` with the `tenderguard_app` password:

```env
DATABASE_URL=postgresql+psycopg2://tenderguard_app:YOUR_PASSWORD@localhost:5432/tenderguard_db
```

> **Special characters in passwords:** If your password contains `@`, `:`, `/`, `#`, `%`, or `?`, URL-encode those characters in `DATABASE_URL` (for example `@` → `%40`, `#` → `%23`).
>
> **Docker Compose note:** `docker-compose.yml` uses `postgres:5432` (the Docker service hostname) rather than `localhost:5432` when running containers.

---

## 7. Test the Database Connection (Read-Only)

From **`backend/`** with `.venv` activated:

```powershell
python scripts/verify_db.py
```

Expected output:

```text
Env file path : ...\backend\.env (exists=True)
Target DB URL : postgresql+psycopg2://tenderguard_app:***@localhost:5432/tenderguard_db
[PASS] PostgreSQL reachable and SELECT 1 succeeded.
  Database : tenderguard_db
  User     : tenderguard_app
  Version  : PostgreSQL 18.4...
[PASS] FastAPI get_db() session injection succeeded: {'ok': 1, 'database': 'tenderguard_db'}
```

---

## 8. Alembic Database Migrations

Run all Alembic commands from **`backend/`** with `.venv` activated:

```powershell
# Check current revision
alembic current

# View migration history
alembic history

# Apply all pending migrations
alembic upgrade head

# Generate a new migration after model changes
alembic revision --autogenerate -m "describe_change"

# Roll back the most recent migration (if needed)
alembic downgrade -1
```

---

## 9. Common Connection Errors & Solutions

| Error | Likely Cause | Fix |
| :--- | :--- | :--- |
| `connection to server at "localhost", port 5432 failed: Connection refused` | PostgreSQL service is stopped | Run `Start-Service postgresql-x64-18` in an **Administrator PowerShell** |
| `password authentication failed for user "tenderguard_app"` | Wrong password or unencoded special character in `backend/.env` | Verify password in pgAdmin or URL-encode special characters (`@` → `%40`, etc.) |
| `database "tenderguard_db" does not exist` | Database not created yet | Create `tenderguard_db` owned by `tenderguard_app` in pgAdmin 4 |
| `[FAIL] DATABASE_URL is currently using the SQLite fallback` | `backend/.env` missing | Copy `backend/.env.example` to `backend/.env` and update `DATABASE_URL` |
| `permission denied for schema public` (on future migrations) | Database owner mismatch | Ensure `tenderguard_db` is owned by `tenderguard_app`: `ALTER DATABASE tenderguard_db OWNER TO tenderguard_app;` |

---

## Rules

1. Every schema change across `tender`, `bidder`, `investigation`, or `contracts` must be coordinated before merging.
2. Primary keys across all domain tables must use `UUID`.
3. Monetary fields must use `Numeric(14, 2)` and timestamps must be stored in UTC (`TIMESTAMP WITH TIME ZONE`).
