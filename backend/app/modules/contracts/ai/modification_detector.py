# Owner: Apeksha | Module: Contracts
from app.modules.contracts.models import ContractChange


def detect_excessive_modifications(changes: list[ContractChange]) -> tuple[int, bool]:
    """Flag contracts exhibiting frequent post-award scope or price modifications."""
    count = len(changes)
    return count, count >= 3
