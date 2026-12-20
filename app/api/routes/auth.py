from fastapi import APIRouter, Depends, HTTPException, status, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.database import get_db
from app.deps import get_optional_user, get_current_user
from app.models import User
from app.schemas import UserCreate, UserOut, Token
from app.auth import hash_password, verify_password, create_access_token

router = APIRouter()

LOGIN_LINK = "<p><a href='/login'>Already have an account? Login</a></p>"
REGISTER_LINK = "<p><a href='/register'>Need an account? Register</a></p>"


@router.get("/register", response_class=HTMLResponse)
def register_page():
    return HTMLResponse(
        "<h2>Register</h2>"
        "<form method='post' action='/register'>"
        "<p><input name='username' placeholder='username' required></p>"
        "<p><input name='password' type='password' placeholder='password' required></p>"
        "<p><button type='submit'>Register</button></p>"
        "</form>"
        + LOGIN_LINK
    )


@router.post("/register", response_model=UserOut)
def register(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user_in = UserCreate(username=username, password=password)
    user = User(username=user_in.username, password=hash_password(user_in.password))
    db.add(user)
    db.commit()
    return UserOut(username=user.username)


@router.get("/login", response_class=HTMLResponse)
def login_page():
    return HTMLResponse(
        "<h2>Login</h2>"
        "<form method='post' action='/login'>"
        "<p><input name='username' placeholder='username' required></p>"
        "<p><input name='password' type='password' placeholder='password' required></p>"
        "<p><button type='submit'>Login</button></p>"
        "</form>"
        + REGISTER_LINK
    )


@router.post("/login")
def login(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    access_token = create_access_token(data={"sub": user.username})
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(key="access_token", value=f"Bearer {access_token}", httponly=True)
    return response


@router.get("/logout")
def logout():
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(key="access_token")
    return response
