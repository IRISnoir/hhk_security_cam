import os

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import ESP32_Devices, User
from app.mqtt import mqtt_client

FOOTAGE_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "stream")
os.makedirs(FOOTAGE_DIR, exist_ok=True)

router = APIRouter()

templates = Jinja2Templates(directory="app/templates")

#NOT DONE [PLACEHOLDER]
@router.get('/stream/{macaddr}', response_class=HTMLResponse)
def retrieve_stream(macaddr: str,
                 request: Request,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr, ESP32_Devices.username == user.username).first()
    if not device:
        raise HTTPException(
            status_code=404,
            detail="Device not found or you do not have permission to access it."
        )
    
    return templates.TemplateResponse(request, "stream/index.html", {"user": user.username, "macaddr": macaddr, "nickname": device.nickname, "request": request})

#on/off
def send_mqtt_stream_command(macaddr: str, message: str):
    topic = f"device/{macaddr}/stream"
    print(f"Sending MQTT message to topic '{topic}': {message}")
    mqtt_client.publish(topic, message)



#send mqtt, then redirect to /stream/{macaddr}
@router.post('/stream/{macaddr}/start')
def start_stream(macaddr: str,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr, ESP32_Devices.username == user.username).first()
    if not device:
        raise HTTPException(
            status_code=404,
            detail="Device not found or you do not have permission to access it."
        )
    
    send_mqtt_stream_command(device.macaddr, "on")
    response = RedirectResponse(url=f"/stream/{macaddr}", status_code=303)
    return response

#send mqtt, no redirect
@router.post('/stream/{macaddr}/refresh')
def refresh_stream(macaddr: str,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr, ESP32_Devices.username == user.username).first()
    if not device:
        raise HTTPException(
            status_code=404,
            detail="Device not found or you do not have permission to access it."
        )
    send_mqtt_stream_command(device.macaddr, "on")



@router.post('/stream/{macaddr}/end')
def end_stream(macaddr: str,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr, ESP32_Devices.username == user.username).first()
    if not device:
        raise HTTPException(
            status_code=404,
            detail="Device not found or you do not have permission to access it."
        )
    send_mqtt_stream_command(device.macaddr, "off")
    response = RedirectResponse(url="/device", status_code=303)
    return response



#IoT device
@router.post('/stream/upload-footage')
def upload_footage(macaddr: str = Form(...),
                   password: str = Form(...),
                   footage_frame: UploadFile = File(...),
                   db: Session = Depends(get_db)):
    macaddr_filename = macaddr.upper().replace(":", "-")

    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr).first()
    if not device:
        raise HTTPException(
            status_code=404,
            detail="Device not found."
        )
    user = db.query(User).filter(User.username == device.username).first()
    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found."
        )
    if device.password != password:
        device.syncstatus = "desynced"
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Incorrect password."
        )

    # Save the uploaded footage frame to the appropriate directory
    new_filename = f"{macaddr_filename}_stream.jpeg"

    file_path = os.path.join(FOOTAGE_DIR, new_filename)
    with open(file_path, "wb") as buffer:
        buffer.write(footage_frame.file.read())