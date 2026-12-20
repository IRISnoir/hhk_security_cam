from fastapi import FastAPI, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.deps import get_optional_user
from app.models import User
from app.api.routes.auth import router as auth_router

app = FastAPI(title="HHK Security Cam")

app.include_router(auth_router)


@app.get("/", response_class=HTMLResponse)
def root(current_user: User | None = Depends(get_optional_user)):
    if current_user:
        return HTMLResponse(
            f"<h1>HHK Security Cam</h1>"
            f"<p>Welcome, {current_user.username}</p>"
            "<p><a href='/logout'>Logout</a></p>"
        )
    return HTMLResponse(
        "<h1>HHK Security Cam</h1>"
        "<p><a href='/register'>Register</a> | <a href='/login'>Login</a></p>"
    )
