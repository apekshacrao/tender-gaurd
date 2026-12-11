# Owner: Apeksha | Module: Contracts
SUPPORTED_CONTRACT_CURRENCY = "INR"


def normalize_contract_currency(value: str) -> str:
    """Normalize INR casing and reject currencies unsupported by Contract Intelligence."""
    currency = value.strip().upper()
    if currency != SUPPORTED_CONTRACT_CURRENCY:
        raise ValueError("Only INR is supported for contracts")
    return SUPPORTED_CONTRACT_CURRENCY
