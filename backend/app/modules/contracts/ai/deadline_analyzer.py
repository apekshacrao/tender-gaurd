# Owner: Apeksha | Module: Contracts
from app.modules.contracts.models import Contract, ContractChange


def analyze_deadline_slippage(contract: Contract, changes: list[ContractChange]) -> bool:
    """Flag contracts with multiple deadline extensions or actual overrun past expected end date."""
    extensions = sum(1 for c in changes if c.new_end_date is not None)
    if extensions >= 2:
        return True
    if contract.actual_end_date and contract.expected_end_date:
        return contract.actual_end_date > contract.expected_end_date
    return False
