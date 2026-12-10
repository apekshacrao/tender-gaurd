# Owner: Sushanth | Module: Investigation
from datetime import datetime, timezone
from uuid import uuid4


def generate_case_number() -> str:
    """Generate a deterministic-format unique investigation case identifier."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    short_id = uuid4().hex[:6].upper()
    return f"CASE-{stamp}-{short_id}"
