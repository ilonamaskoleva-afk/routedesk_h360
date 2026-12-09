from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.core.config import settings
from backend.app.core.rate_limit import login_limiter
from backend.app.models.entities import User
from backend.app.schemas.dto import LoginIn, TokenOut, UserOut
from backend.app.core.security import verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api", tags=["auth"])

@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    limiter_keys = (f"ip:{client_ip}", f"email:{email}")

    for key in limiter_keys:
        if not login_limiter.allow(key):
            raise HTTPException(
                status_code=429,
                detail="Слишком много попыток входа. Повторите позже.",
                headers={"Retry-After": str(settings.login_rate_limit_window_seconds)},
            )

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    for key in limiter_keys:
        login_limiter.reset(key)
    return TokenOut(access_token=create_access_token(user.id))

@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
