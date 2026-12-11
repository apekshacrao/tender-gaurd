# Owner: Shared | Module: API
from fastapi import APIRouter

from app.auth.router import router as auth_router
from app.modules.bidder.intelligence.router import intelligence_overview_router
from app.modules.bidder.router import router as bidder_router
from app.modules.company.router import router as company_router
from app.modules.contracts.router import router as contracts_router
from app.modules.investigation.router import router as investigation_router
from app.modules.procurement.router import (
    awards_router,
    data_router,
    procurement_tenders_router,
    tender_subroutes_router,
)
from app.modules.tender.router import router as tender_router
from app.shared.audit import audit_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])
api_router.include_router(tender_router, prefix="/tenders", tags=["Tenders"])
api_router.include_router(tender_subroutes_router, prefix="/tenders", tags=["Tenders"])
api_router.include_router(
    procurement_tenders_router,
    prefix="/procurement/tenders",
    tags=["Historical Tenders (Stage 3)"],
)
api_router.include_router(company_router, prefix="/companies", tags=["Registered Companies"])
api_router.include_router(bidder_router, prefix="/bidders", tags=["Bidders & Cartels"])
api_router.include_router(intelligence_overview_router, prefix="/intelligence", tags=["Bidder Intelligence (Stage 6)"])
api_router.include_router(awards_router, prefix="/awards", tags=["Awards"])
api_router.include_router(data_router, prefix="/data", tags=["Data & Availability"])
api_router.include_router(investigation_router)
api_router.include_router(contracts_router, prefix="/contracts", tags=["Contracts & Health"])
api_router.include_router(audit_router)
