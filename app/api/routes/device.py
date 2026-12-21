from fastapi import APIRouter, Depends, HTTPException, status, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import random
import string

from app.database import get_db
from app.deps import get_current_user
from app.models import User, ESP32_Devices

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
    
    device = ESP32_Devices(macaddr=macaddr, status="off", username=current_user.username, nickname=nickname, syncstatus="desynced", password=None)
    db.add(device)
    db.commit()
    sync(macaddr=macaddr)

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
    send_mqtt_toggle(device.macaddr, device.status)
    db.commit()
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
        send_mqtt_toggle(device.macaddr, device.status)
    db.commit()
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
        send_mqtt_toggle(device.macaddr, device.status)
    db.commit()
    response = RedirectResponse(url="/device", status_code=status.HTTP_303_SEE_OTHER)
    return response

def send_mqtt_toggle(macaddr: str, message: str):
    topic = f"device/{macaddr}/toggle"
    # mqtt.send(topic, message)  # Placeholder for sending MQTT message to the device
    pass

def send_mqtt_password(macaddr: str, password: str):
    topic = f"device/{macaddr}/password"
    # mqtt.send(topic, password)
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


#generate a random password for the device and send it to the device via MQTT. The device will then use this password to authenticate future requests.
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


#if the device sends a request to /device/sync-confirm with the correct password, the server will mark the device as "synced". If the password is incorrect, it will mark the device as "desynced".
@router.post("/device/sync-confirm")
def sync_confirm(macaddr: str = Form(...), 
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
    else:
        device.syncstatus = "synced"
    db.commit()