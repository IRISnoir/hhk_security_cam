from fastapi import FastAPI, Depends, Request
from fastapi.concurrency import asynccontextmanager
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.deps import get_optional_user
from app.models import User
from app.mqtt import mqtt_client, broker_address, broker_port
from app.api.routes.auth import router as auth_router
from app.api.routes.device import router as device_router
from app.api.routes.pictures import router as picture_router
from fastapi.staticfiles import StaticFiles


@asynccontextmanager
async def lifespan(app: FastAPI):
    mqtt_client.connect(broker_address, broker_port)
    mqtt_client.loop_start()
    yield
    mqtt_client.loop_stop()
    mqtt_client.disconnect()

app = FastAPI(title="HHK Security Cam", lifespan=lifespan)

templates = Jinja2Templates(directory="app/templates")

app.include_router(auth_router)
app.include_router(device_router)
app.include_router(picture_router)

app.mount("/pictures", StaticFiles(directory="app/api/static/pictures"), name="pictures")

@app.get("/", response_class=HTMLResponse)
def root(request: Request, current_user: User | None = Depends(get_optional_user)):
    return templates.TemplateResponse(request, "index.html", {"request": request, "user": current_user})
