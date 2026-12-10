# Owner: Shared | Module: API
from fastapi import APIRouter

from app.auth.router import router as auth_router
from app.modules.bidder.router import router as bidder_router
from app.modules.contracts.router import router as contracts_router
from app.modules.investigation.router import router as investigation_router
from app.modules.tender.router import router as tender_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])
api_router.include_router(tender_router, prefix="/tenders", tags=["Tenders"])
api_router.include_router(bidder_router, prefix="/bidders", tags=["Bidders & Cartels"])
api_router.include_router(investigation_router, prefix="/investigations", tags=["Investigations"])
api_router.include_router(contracts_router, prefix="/contracts", tags=["Contracts & Health"])
