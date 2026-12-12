from fastapi import APIRouter

from .endpoints import (
    cases,
    document_processing,
    documents,
    health,
    overview,
    policies,
    reasoning,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(cases.router)
router.include_router(documents.router)
router.include_router(document_processing.router)
router.include_router(policies.router)
router.include_router(overview.router)
router.include_router(reasoning.router)