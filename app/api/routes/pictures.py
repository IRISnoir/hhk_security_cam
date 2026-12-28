from fastapi import APIRouter, Depends, File, Form, HTTPException, status, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from datetime import datetime, timezone
import os

from app.database import get_db
from app.models import ESP32_Devices, User, Pictures
from app.deps import get_current_user

router = APIRouter()

templates = Jinja2Templates(directory="app/templates")

PICTURES_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "pictures")
os.makedirs(PICTURES_DIR, exist_ok=True)

@router.get('/picture', response_class=HTMLResponse)
def picture_page(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    pictures = (
        db.query(Pictures, ESP32_Devices)
        .join(ESP32_Devices, Pictures.deviceID == ESP32_Devices.deviceID)
        .filter(ESP32_Devices.username == current_user.username)
        .order_by(Pictures.time)
        .all()
    )
    return templates.TemplateResponse(request, "pictures/index.html", {"user": current_user.username, "pictures": pictures, "request": request})

@router.get('/picture/detail/{pictureName}', response_class=HTMLResponse)
def picture_page(
    request: Request,
    pictureName: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = (
        db.query(Pictures, ESP32_Devices)
        .join(ESP32_Devices, Pictures.deviceID == ESP32_Devices.deviceID)
        .filter(ESP32_Devices.username == current_user.username, Pictures.pictureName == pictureName)
        .first()
    )
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Picture not found")
    picture, device = result

    return templates.TemplateResponse(request, "pictures/detail.html", {"user": current_user.username, "picture": picture, "device": device, "request": request})



# curl -X POST http://localhost:8000/picture/upload -F "file=@photo.jpg" -F "macaddr=XX:XX:XX:XX:XX:XX"
# Used by IoT device: macaddr, password, file
@router.post("/picture/upload")
def add_picture(
    file: UploadFile = File(...),
    macaddr: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    macaddr_filename = macaddr.upper().replace(":", "-")
    
    device = (
        db.query(ESP32_Devices)
        .filter(ESP32_Devices.macaddr == macaddr)
        .first()
    )
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    user = db.query(User).filter(User.username == device.username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if device.password != password:
        device.syncstatus = "desynced"
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Incorrect password.")

    user.warning = "on"
    db.commit()

    new_filename = f"{macaddr_filename}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}.jpeg"

    file_path = os.path.join(PICTURES_DIR, new_filename)
    with open(file_path, "wb") as buffer:
        buffer.write(file.file.read())

    picture = Pictures(
        pictureName=new_filename,
        deviceID=device.deviceID,
        time=datetime.now(timezone.utc),
    )
    db.add(picture)
    db.commit()
    db.refresh(picture)

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
            "message": "Picture uploaded successfully",
            "pictureName": picture.pictureName,
            "deviceID": picture.deviceID,
            "time": picture.time.isoformat(),
        },
    )