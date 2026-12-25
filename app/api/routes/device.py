import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import random
import string

from app.database import get_db
from app.deps import get_current_user
from app.models import User, ESP32_Devices, DeviceLogs
from app.mqtt import mqtt_client

router = APIRouter()

templates = Jinja2Templates(directory="app/templates")


@router.get("/device", response_class=HTMLResponse)
def device_page(request: Request, 
           current_user: User = Depends(get_current_user),
           db = Depends(get_db)):
    
    devices = db.query(ESP32_Devices).filter(ESP32_Devices.username == current_user.username).all()
    
    return templates.TemplateResponse(request, "device/index.html", {"request": request, "user": current_user, "devices": devices})

@router.get("/device/register", response_class=HTMLResponse)
def add_device_page(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request, "device/register.html", {"request": request, "user": current_user})



@router.post("/device/register")
def add_device(
    macaddr: str = Form(...),
    nickname: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Device of this MAC Address already registered",
        )
    macaddr = macaddr.upper()
    
    device = ESP32_Devices(macaddr=macaddr, status="on", username=current_user.username, nickname=nickname, syncstatus="desynced", password=None)
    db.add(device)
    db.commit()

    send_mqtt_toggle(device.macaddr, "on")

    # Attempt immediate sync - RISKS UNKNOWN
    random_password = generate_password()
    send_mqtt_password(macaddr, random_password)
    device.password = random_password
    db.commit()

    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response

@router.post("/device/deregister")
def deregister_device(
    macaddr: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr, ESP32_Devices.username == current_user.username).first()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )
    
    db.delete(device)
    db.commit()
    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response



@router.post("/device/toggle")
def toggle_device(
    macaddr: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr, ESP32_Devices.username == current_user.username).first()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )
    
    device.status = "on" if device.status == "off" else "off"
    db.commit()

    send_mqtt_toggle(device.macaddr, device.status)
    
    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response

@router.post("/device/on_all")
def on_all_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    devices = db.query(ESP32_Devices).filter(ESP32_Devices.username == current_user.username).all()
    if not devices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No devices found",
        )
    
    for device in devices:
        device.status = "on"
        db.commit()
        send_mqtt_toggle(device.macaddr, device.status)

    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response

@router.post("/device/off_all")
def off_all_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    devices = db.query(ESP32_Devices).filter(ESP32_Devices.username == current_user.username).all()
    if not devices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No devices found",
        )
    
    for device in devices:
        device.status = "off"
        db.commit()
        send_mqtt_toggle(device.macaddr, device.status)

    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response



#on/off
def send_mqtt_toggle(macaddr: str, message: str):
    topic = f"device/{macaddr}/toggle"
    print(f"Sending MQTT message to topic '{topic}': {message}")
    mqtt_client.publish(topic, message)
    pass

#password
def send_mqtt_password(macaddr: str, password: str):
    topic = f"device/{macaddr}/password"
    print(f"Sending MQTT password to topic '{topic}': {password}")
    mqtt_client.publish(topic, password)
    pass



# !!! CHUA TEST XONG, CANH BAO !!!
def generate_password() -> str:
    characters = string.ascii_letters + string.digits
    return ''.join(random.choice(characters) for _ in range(32))

@router.post("/device/sync/all", response_class=HTMLResponse)
def sync_all_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    devices = db.query(ESP32_Devices).filter(ESP32_Devices.username == current_user.username).all()
    if not devices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No devices found",
        )
    
    for device in devices:
        random_password = generate_password()
        send_mqtt_password(device.macaddr, random_password)
        device.password = random_password
    db.commit()
    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response

@router.post("/device/sync/{macaddr}", response_class=HTMLResponse)
def sync(macaddr: str, 
         current_user: User = Depends(get_current_user), 
         db: Session = Depends(get_db)):
    
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr).first()

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )
    
    random_password = generate_password()
    send_mqtt_password(macaddr, random_password)
    device.password = random_password
    db.commit()
    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response



# Used by IoT device: macaddr, status, password
@router.post("/device/sync-confirm")
def sync_confirm(macaddr: str = Form(...),
                 status: str = Form(...),
                 lightSensor: str = Form(...),
                 temperature: str = Form(...),
                 password: str = Form(...),
                 db: Session = Depends(get_db)):
    
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr).first()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    if device.password != password:
        device.syncstatus = "desynced"

        # Attempt resync - RISKS UNKNOWN
        random_password = generate_password()
        device.password = random_password
        send_mqtt_password(macaddr, random_password)
        db.commit()
    else:
        device.syncstatus = "synced"
        device.status = status
        log = DeviceLogs(deviceID=device.deviceID, status=status, lightSensor=lightSensor, temperature=temperature, time=datetime.datetime.now(), syncstatus=device.syncstatus)
        db.add(log)
        db.commit()


@router.get("/device/sensor/{macaddr}")
def device_sensor(macaddr: str, db: Session = Depends(get_db)):
    device = db.query(ESP32_Devices).filter(ESP32_Devices.macaddr == macaddr).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")

    log = (
        db.query(DeviceLogs)
        .filter(DeviceLogs.deviceID == device.deviceID)
        .order_by(DeviceLogs.time.desc())
        .first()
    )
    if not log:
        return JSONResponse(content={"lightSensor": None, "temperature": None, "time": None})

    return JSONResponse(content={
        "lightSensor": log.lightSensor,
        "temperature": log.temperature,
        "time": log.time.isoformat() if log.time else None,
    })