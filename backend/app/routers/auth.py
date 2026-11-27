from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.entities import User
from backend.app.schemas.dto import LoginIn, TokenOut, UserOut
from backend.app.core.security import verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api", tags=["auth"])

@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return TokenOut(access_token=create_access_token(user.id))

@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
