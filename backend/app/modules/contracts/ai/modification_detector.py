# Owner: Apeksha | Module: Contracts
from app.modules.contracts.models import ContractChange


def detect_excessive_modifications(changes: list[ContractChange]) -> tuple[int, bool]:
    """Flag contracts with at least three recorded post-award modifications."""
    count = len(changes)
    return count, count >= 3
