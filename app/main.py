from fastapi import FastAPI, Depends, Request, status
from fastapi.concurrency import asynccontextmanager
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from datetime import date, datetime
from app.deps import get_optional_user, get_db, AuthRedirect
from app.models import User, Pictures, ESP32_Devices, DeviceLogs
from sqlalchemy.orm import Session
from app.mqtt import mqtt_client, broker_address, broker_port
from app.api.routes.auth import router as auth_router
from app.api.routes.device import router as device_router
from app.api.routes.pictures import router as picture_router
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse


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


@app.exception_handler(AuthRedirect)
async def auth_redirect_handler(request: Request, exc: AuthRedirect):
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/", response_class=HTMLResponse)
def root(request: Request, current_user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    latest_time = None
    motion_count_today = 0
    latest_log = None
    latest_cam_nickname = None
    latest_cam_mac = None
    devices = []

    if current_user:
        today_start = datetime.combine(date.today(), datetime.min.time())
        latest = (
            db.query(Pictures)
            .join(ESP32_Devices, Pictures.deviceID == ESP32_Devices.deviceID)
            .filter(ESP32_Devices.username == current_user.username)
            .order_by(Pictures.time.desc())
            .first()
        )
        if latest:
            latest_time = latest.time

        device = (
            db.query(ESP32_Devices)
            .filter(ESP32_Devices.deviceID == latest.deviceID, ESP32_Devices.username == current_user.username)
            .first()
        )

        latest_cam_mac = device.macaddr if device else None
        latest_cam_nickname = device.nickname if device else None

        motion_count_today = (
            db.query(Pictures)
            .join(ESP32_Devices, Pictures.deviceID == ESP32_Devices.deviceID)
            .filter(ESP32_Devices.username == current_user.username)
            .filter(Pictures.time >= today_start)
            .count()
        )

        latest_log = (
            db.query(DeviceLogs)
            .join(ESP32_Devices, DeviceLogs.deviceID == ESP32_Devices.deviceID)
            .filter(ESP32_Devices.username == current_user.username)
            .order_by(DeviceLogs.time.desc())
            .first()
        )

        devices = (
            db.query(ESP32_Devices)
            .filter(ESP32_Devices.username == current_user.username)
            .all()
        )

    return templates.TemplateResponse(request, "index.html", {"request": request, "user": current_user, "latest_picture_time": latest_time, "motion_count_today": motion_count_today, "latest_log": latest_log, "latest_cam_nickname": latest_cam_nickname, "latest_cam_mac": latest_cam_mac, "devices": devices})
