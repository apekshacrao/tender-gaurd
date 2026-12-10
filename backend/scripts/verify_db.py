# Owner: Vishal | Module: Database Verification
"""Safe, read-only PostgreSQL and FastAPI dependency connectivity check."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import ENV_FILE_PATH, settings
from app.core.dependencies import get_db
from app.database.session import check_database_connection, get_safe_database_target


def verify_fastapi_get_db() -> dict[str, object]:
    """Verify FastAPI can inject a working SQLAlchemy session via get_db()."""
    probe_app = FastAPI()

    @probe_app.get("/_db_probe")
    def _db_probe(db: Session = Depends(get_db)) -> dict[str, object]:
        result = db.execute(text("SELECT 1 AS ok, current_database() AS db_name")).one()
        return {"ok": int(result.ok), "database": str(result.db_name)}

    with TestClient(probe_app) as client:
        response = client.get("/_db_probe")
        response.raise_for_status()
        return response.json()


def main() -> int:
    print(f"Env file path : {ENV_FILE_PATH} (exists={ENV_FILE_PATH.exists()})")
    print(f"Target DB URL : {get_safe_database_target()}")

    if settings.DATABASE_URL.startswith("sqlite"):
        print(
            "\n[FAIL] DATABASE_URL is currently using the SQLite fallback.\n"
            "Create backend/.env from backend/.env.example and set your PostgreSQL URL."
        )
        return 1

    if "YOUR_PASSWORD" in settings.DATABASE_URL:
        print(
            "\n[FAIL] DATABASE_URL still contains the placeholder 'YOUR_PASSWORD'.\n"
            "Update backend/.env with your actual tenderguard_app password."
        )
        return 1

    try:
        info = check_database_connection()
    except RuntimeError as exc:
        print(f"\n[FAIL] {exc}")
        return 1

    print("[PASS] PostgreSQL reachable and SELECT 1 succeeded.")
    print(f"  Database : {info.get('database')}")
    print(f"  User     : {info.get('user')}")
    print(f"  Version  : {info.get('version')}")

    if info.get("database") != "tenderguard_db":
        print(
            f"\n[WARN] Expected database 'tenderguard_db', but connected to '{info.get('database')}'."
        )
        return 1

    try:
        probe_payload = verify_fastapi_get_db()
    except Exception as exc:  # pragma: no cover - diagnostic script
        print(f"\n[FAIL] FastAPI get_db() probe failed: {exc.__class__.__name__}")
        return 1

    print(f"[PASS] FastAPI get_db() session injection succeeded: {probe_payload}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
