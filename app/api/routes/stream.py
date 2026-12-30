import asyncio
import os
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import ESP32_Devices, User
from app.mqtt import mqtt_client

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
FOOTAGE_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "stream")
LEASE_DIR = os.path.join(FOOTAGE_DIR, "leases")
os.makedirs(LEASE_DIR, exist_ok=True)

LEASE_SECONDS = 30
MAX_FRAME_BYTES = 2 * 1024 * 1024


def _lease_path(macaddr: str) -> str:
    return os.path.join(LEASE_DIR, f"{macaddr.upper().replace(':', '-')}.lease")


def _lease_active(macaddr: str) -> bool:
    try:
        with open(_lease_path(macaddr), encoding="ascii") as f:
            expires = float(f.read())
    except (FileNotFoundError, ValueError):
        return False
    if expires <= time.time():
        try:
            os.remove(_lease_path(macaddr))
        except FileNotFoundError:
            pass
        return False
    return True


def _set_lease(macaddr: str) -> None:
    path = _lease_path(macaddr)
    temp = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(temp, "w", encoding="ascii") as f:
        f.write(str(time.time() + LEASE_SECONDS))
    os.replace(temp, path)


def _owned_device(macaddr: str, username: str, db: Session) -> ESP32_Devices:
    device = db.query(ESP32_Devices).filter(
        ESP32_Devices.macaddr == macaddr,
        ESP32_Devices.username == username,
    ).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found.")
    return device


def _publish(macaddr: str, command: str) -> None:
    result = mqtt_client.publish(f"device/{macaddr}/stream", command, retain=False)
    if result.rc != 0:
        raise HTTPException(status_code=503, detail="MQTT publish failed.")


@router.get("/stream/{macaddr}", response_class=HTMLResponse)
def stream_page(
    macaddr: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _owned_device(macaddr, user.username, db)
    return templates.TemplateResponse(request, "stream/index.html", {
        "request": request, "user": user.username,
        "macaddr": device.macaddr, "nickname": device.nickname,
    })


@router.post("/stream/start/{macaddr}")
def start_stream(
    macaddr: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _owned_device(macaddr, user.username, db)
    _set_lease(device.macaddr)
    try:
        _publish(device.macaddr, "on")
    except HTTPException:
        try:
            os.remove(_lease_path(device.macaddr))
        except FileNotFoundError:
            pass
        raise
    return {"lease_seconds": LEASE_SECONDS}


@router.post("/stream/stop/{macaddr}")
def stop_stream(
    macaddr: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _owned_device(macaddr, user.username, db)
    try:
        os.remove(_lease_path(device.macaddr))
    except FileNotFoundError:
        pass
    frame_path = os.path.join(FOOTAGE_DIR, f"{device.macaddr.upper().replace(':', '-')}_stream.jpeg")
    try:
        os.remove(frame_path)
    except FileNotFoundError:
        pass
    _publish(device.macaddr, "off")
    return {"status": "stopped"}


@router.post("/stream/frame", status_code=status.HTTP_204_NO_CONTENT)
async def receive_frame(request: Request, db: Session = Depends(get_db)):
    macaddr = request.headers.get("X-Macaddr", "")
    password = request.headers.get("X-Password", "")
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found.")
    if not password or password != device.password:
        raise HTTPException(status_code=403, detail="Incorrect device password.")
    if not _lease_active(device.macaddr):
        raise HTTPException(status_code=409, detail="No active viewer lease.")
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "image/jpeg":
        raise HTTPException(status_code=400, detail="Expected image/jpeg.")

    frame = bytearray()
    async for chunk in request.stream():
        frame.extend(chunk)
        if len(frame) > MAX_FRAME_BYTES:
            raise HTTPException(status_code=413, detail="Frame exceeds 2 MB.")
    if len(frame) < 4 or frame[:2] != b"\xff\xd8" or frame[-2:] != b"\xff\xd9":
        raise HTTPException(status_code=400, detail="Invalid JPEG frame.")
    if not _lease_active(device.macaddr):
        raise HTTPException(status_code=409, detail="No active viewer lease.")

    path = os.path.join(FOOTAGE_DIR, f"{device.macaddr.upper().replace(':', '-')}_stream.jpeg")
    temp = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(temp, "wb") as f:
            f.write(frame)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


async def _mjpeg_frames(macaddr: str):
    path = os.path.join(FOOTAGE_DIR, f"{macaddr.upper().replace(':', '-')}_stream.jpeg")
    version = None
    while _lease_active(macaddr):
        try:
            info = os.stat(path)
            if info.st_mtime_ns != version:
                with open(path, "rb") as f:
                    frame = f.read()
                version = info.st_mtime_ns
                yield (b"--frame\r\nContent-Type: image/jpeg\r\n" +
                       f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii") + frame + b"\r\n")
        except FileNotFoundError:
            pass
        await asyncio.sleep(0.05)


@router.get("/stream/view/{macaddr}")
def view_stream(
    macaddr: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _owned_device(macaddr, user.username, db)
    if not _lease_active(device.macaddr):
        raise HTTPException(status_code=409, detail="No active viewer lease.")
    return StreamingResponse(
        _mjpeg_frames(device.macaddr),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
