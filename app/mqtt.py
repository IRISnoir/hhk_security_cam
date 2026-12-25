import paho.mqtt.client as mqtt
from app.config import MQTT_BROKER, MQTT_PORT, MQTT_USERNAME, MQTT_PASSWORD

broker_address = MQTT_BROKER
broker_port = int(MQTT_PORT)

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT Broker!")
    else:
        print(f"Failed to connect, return code {rc} (5 = bad username/password, 4 = refused)")

def on_disconnect(client, userdata, rc):
    print("Disconnected from MQTT Broker")

def on_log(client, userdata, level, buf):
    print(f"MQTT Log: {buf}")

def setup_mqtt():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, "hhk_security_cam_mqtt_client")

    if MQTT_USERNAME:
        client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)

    client.on_connect = on_connect
    client.on_log = on_log
    client.on_disconnect = on_disconnect

    return client


mqtt_client = setup_mqtt()