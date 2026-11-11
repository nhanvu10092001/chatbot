"""Router package aggregator grouping sub-routers."""

from fastapi import APIRouter
from app.routers.auth_router import router as auth_router
from app.routers.admin_router import router as admin_router
from app.routers.workspace_router import router as workspace_router
from app.routers.chat_router import router as chat_router
from app.routers.document_router import router as document_router
from app.routers.webhook_router import router as webhook_router
from app.routers.memory_router import router as memory_router
from app.routers.user_router import router as user_router
from app.routers.mcp_router import router as mcp_router
from app.routers.connected_accounts_router import router as connected_accounts_router
from app.routers.voice_router import router as voice_router

router = APIRouter()

# Include sub-routers
router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(workspace_router)
router.include_router(chat_router)
router.include_router(document_router)
router.include_router(webhook_router)
router.include_router(memory_router)
router.include_router(user_router)
router.include_router(mcp_router)
router.include_router(connected_accounts_router)
router.include_router(voice_router)
