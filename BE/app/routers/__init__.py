"""Router package aggregator grouping sub-routers."""

from fastapi import APIRouter
from app.routers.config_router import router as config_router
from app.routers.chat_router import router as chat_router
from app.routers.document_router import router as document_router
from app.routers.webhook_router import router as webhook_router
from app.routers.memory_router import router as memory_router
from app.routers.auth_admin_router import router as auth_admin_router
from app.routers.features_router import router as features_router

router = APIRouter()

# Include sub-routers
router.include_router(config_router)
router.include_router(auth_admin_router)
router.include_router(features_router)
router.include_router(chat_router)
router.include_router(document_router)
router.include_router(webhook_router)
router.include_router(memory_router)
