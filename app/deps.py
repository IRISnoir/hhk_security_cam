from jose import jwt
from fastapi import Depends, HTTPException, status, Cookie
from sqlalchemy.orm import Session

from app.config import SECRET_KEY, ALGORITHM
from app.database import get_db
from app.models import User


def get_optional_user(
    db: Session = Depends(get_db),
    access_token: str | None = Cookie(None),
) -> User | None:
    if not access_token:
        return None
    token = access_token
    if token.startswith("Bearer "):
        token = token[len("Bearer "):]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
    except Exception:
        return None
    return db.query(User).filter(User.username == username).first()


def get_current_user(
    db: Session = Depends(get_db),
    access_token: str | None = Cookie(None),
):
    user = get_optional_user(db, access_token)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user
