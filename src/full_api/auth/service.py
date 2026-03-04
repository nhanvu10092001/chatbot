from typing import List
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from auth.models import Account
from auth.utils import hash_password, verify_password, create_access_token, get_user_from_token


async def register(data: dict, db: Session):
    """Tạo tài khoản mới."""
    if db.query(Account).filter(Account.username == data["username"]).first():
        raise HTTPException(status_code=400, detail="Username already registered")
    if db.query(Account).filter(Account.email == data["email"]).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    new_account = Account(
        username=data["username"],
        email=data["email"],
        hashed_password=hash_password(data["password"]),
        full_name=data.get("full_name"),
    )
    db.add(new_account)
    db.commit()
    db.refresh(new_account)
    return new_account


async def login(data: dict, db: Session):
    """Đăng nhập và trả về JWT access token."""
    user = db.query(Account).filter(Account.username == data["username"]).first()
    if not user or not verify_password(data["password"], user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")

    access_token = create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}


async def get_me(token: str, db: Session):
    """Lấy thông tin user đang đăng nhập."""
    user = get_user_from_token(token, db)
    return user


async def list_accounts(token: str, db: Session):
    """Lấy danh sách tất cả accounts."""
    get_user_from_token(token, db)  # Verify token
    return db.query(Account).all()


async def get_account(token: str, account_id: str, db: Session):
    """Lấy thông tin account theo ID."""
    get_user_from_token(token, db)
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


async def update_account(token: str, account_id: str, data: dict, db: Session):
    """Cập nhật thông tin account."""
    current_user = get_user_from_token(token, db)
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if current_user.id != account.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not authorized to update this account")

    for key, value in data.items():
        if value is not None:
            setattr(account, key, value)

    db.commit()
    db.refresh(account)
    return account


async def change_password(token: str, account_id: str, data: dict, db: Session):
    """Đổi mật khẩu."""
    current_user = get_user_from_token(token, db)
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if current_user.id != account.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not authorized")

    if not verify_password(data["old_password"], account.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect old password")

    account.hashed_password = hash_password(data["new_password"])
    db.commit()
    return {"message": "Password changed successfully"}


async def delete_account(token: str, account_id: str, db: Session):
    """Xoá account."""
    current_user = get_user_from_token(token, db)
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if current_user.id != account.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not authorized to delete this account")

    db.delete(account)
    db.commit()
    return {"message": "Account deleted successfully"}


async def get_user_settings(token: str, db: Session):
    """Lấy settings của user hiện tại."""
    from auth.models import UserSettings
    from auth.crypto import mask_api_key, decrypt_api_key

    user = get_user_from_token(token, db)
    settings = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()

    if not settings or not settings.openai_api_key:
        return {"openai_api_key_masked": None, "has_openai_key": False}

    try:
        plain_key = decrypt_api_key(settings.openai_api_key)
        masked = mask_api_key(plain_key)
    except Exception:
        masked = "****"

    return {"openai_api_key_masked": masked, "has_openai_key": True}


async def update_user_settings(token: str, data: dict, db: Session):
    """Cập nhật settings của user (encrypt API key trước khi lưu)."""
    from auth.models import UserSettings
    from auth.crypto import encrypt_api_key, mask_api_key

    user = get_user_from_token(token, db)
    settings = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()

    if not settings:
        settings = UserSettings(user_id=user.id)
        db.add(settings)

    # Encrypt and save API key
    if "openai_api_key" in data and data["openai_api_key"] is not None:
        plain_key = data["openai_api_key"]
        if plain_key:
            settings.openai_api_key = encrypt_api_key(plain_key)
        else:
            settings.openai_api_key = None

    db.commit()
    db.refresh(settings)

    masked = mask_api_key(plain_key) if plain_key else None
    return {
        "message": "Settings updated successfully",
        "openai_api_key_masked": masked,
        "has_openai_key": bool(settings.openai_api_key),
    }
