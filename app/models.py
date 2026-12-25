from sqlalchemy import Column, String, Integer, DateTime
from app.database import Base


class User(Base):
    __tablename__ = "Users"

    username = Column(String, primary_key=True, index=True)
    password = Column(String, nullable=False)
    warning = Column(String, nullable=False)

class ESP32_Devices(Base):
    __tablename__ = "ESP32_Devices"

    deviceID = Column(Integer, primary_key=True, index=True)
    macaddr = Column(String, nullable=False)
    status = Column(String, nullable=False)
    username = Column(String, nullable=False)
    nickname = Column(String, nullable=True)
    syncstatus = Column(String, nullable=False)
    password = Column(String, nullable=True)

class Pictures(Base):
    __tablename__ = "Pictures"

    pictureName = Column(String, primary_key=True, index=True)
    deviceID = Column(Integer, nullable=False)
    time = Column(DateTime, nullable=False)

class DeviceLogs(Base):
    __tablename__ = "DeviceLogs"

    logID = Column(Integer, primary_key=True, index=True)
    deviceID = Column(Integer, nullable=False)
    status = Column(String, nullable=False)
    lightSensor = Column(String, nullable=False)
    temperature = Column(String, nullable=False)
    time = Column(DateTime, nullable=False)
    syncstatus = Column(String, nullable=False)
