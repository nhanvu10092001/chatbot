from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from database import get_db
from auth import service
from auth.schemas import (
    AccountCreate,
    AccountUpdate,
    AccountChangePassword,
    LoginRequest,
    UserSettingsUpdate,
)
from auth.utils import gettoken

router = APIRouter(prefix="/auth", tags=["AUTH"])


@router.post("/register")
async def register(request: AccountCreate, db: Session = Depends(get_db)):
    return await service.register(request.model_dump(), db)


@router.post("/login")
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    return await service.login(request.model_dump(), db)


@router.get("/me")
async def get_me(request: Request, db: Session = Depends(get_db)):
    token = gettoken(request)
    return await service.get_me(token, db)


@router.get("/accounts")
async def list_accounts(request: Request, db: Session = Depends(get_db)):
    token = gettoken(request)
    return await service.list_accounts(token, db)


@router.get("/accounts/{account_id}")
async def get_account(request: Request, account_id: str, db: Session = Depends(get_db)):
    token = gettoken(request)
    return await service.get_account(token, account_id, db)


@router.put("/accounts/{account_id}")
async def update_account(request: Request, account_id: str, account_update: AccountUpdate, db: Session = Depends(get_db)):
    token = gettoken(request)
    return await service.update_account(token, account_id, account_update.model_dump(exclude_unset=True), db)


@router.put("/accounts/{account_id}/change_password")
async def change_password(request: Request, account_id: str, passwords: AccountChangePassword, db: Session = Depends(get_db)):
    token = gettoken(request)
    return await service.change_password(token, account_id, passwords.model_dump(), db)


@router.delete("/accounts/{account_id}")
async def delete_account(request: Request, account_id: str, db: Session = Depends(get_db)):
    token = gettoken(request)
    return await service.delete_account(token, account_id, db)


# ==================== User Settings ====================
@router.get("/settings")
async def get_settings(request: Request, db: Session = Depends(get_db)):
    """Get current user's settings (masked API key)."""
    token = gettoken(request)
    return await service.get_user_settings(token, db)


@router.put("/settings")
async def update_settings(request: Request, settings: UserSettingsUpdate, db: Session = Depends(get_db)):
    """Update current user's settings (OpenAI API key)."""
    token = gettoken(request)
    return await service.update_user_settings(token, settings.model_dump(exclude_unset=True), db)
