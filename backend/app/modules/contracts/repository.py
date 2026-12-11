# Owner: Apeksha | Module: Contracts
from typing import Optional
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.contracts.models import Contract, ContractChange, ProcurementMetric


class ContractsRepository:
    """Data-access layer for contracts, change orders, and procurement metrics."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_number(self, contract_number: str) -> Optional[Contract]:
        return self.db.query(Contract).filter(Contract.contract_number == contract_number).first()

    def get_by_id(self, contract_id: UUID) -> Optional[Contract]:
        return self.db.query(Contract).filter(Contract.id == contract_id).first()

    def list_contracts(self, offset: int = 0, limit: int = 20) -> tuple[list[Contract], int]:
        query = self.db.query(Contract).order_by(Contract.created_at.desc())
        return query.offset(offset).limit(limit).all(), query.count()

    def list_all_contracts(self) -> list[Contract]:
        return self.db.query(Contract).all()

    def count_all_changes(self) -> int:
        return self.db.query(ContractChange).count()

    def create_contract(self, contract: Contract) -> Contract:
        self.db.add(contract)
        try:
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise
        self.db.refresh(contract)
        return contract

    def save_contract(self, contract: Contract) -> Contract:
        self.db.add(contract)
        self.db.commit()
        self.db.refresh(contract)
        return contract

    def create_change(self, change: ContractChange) -> ContractChange:
        self.db.add(change)
        self.db.commit()
        self.db.refresh(change)
        return change

    def apply_change(self, contract: Contract, change: ContractChange) -> ContractChange:
        """Persist a contract update and its history record in one transaction."""
        self.db.add(contract)
        self.db.add(change)
        try:
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise
        self.db.refresh(change)
        return change

    def get_change_by_id(self, contract_id: UUID, change_id: UUID) -> Optional[ContractChange]:
        return (
            self.db.query(ContractChange)
            .filter(ContractChange.id == change_id, ContractChange.contract_id == contract_id)
            .first()
        )

    def list_changes(self, contract_id: UUID) -> list[ContractChange]:
        return (
            self.db.query(ContractChange)
            .filter(ContractChange.contract_id == contract_id)
            .order_by(ContractChange.created_at.asc())
            .all()
        )

    def create_metric_snapshot(self, metric: ProcurementMetric) -> ProcurementMetric:
        self.db.add(metric)
        self.db.commit()
        self.db.refresh(metric)
        return metric
