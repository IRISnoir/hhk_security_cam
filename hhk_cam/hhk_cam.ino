#include <WiFi.h>
#include <PubSubClient.h>
#include <HTTPClient.h>
#include <Preferences.h>

//Connection
const char* ssid = "wifi_phongthi";
const char* password = "123456789";
const char* mqtt_server = "192.168.1.XX";
const int   mqtt_port = 1883;
const char* mqtt_user = "hhk_cam";
const char* mqtt_pass = "hhksecuritycam";
const char* api_host = "localhost";
const int api_port = 8000;

// ===== State =====
WiFiClient espClient;
PubSubClient client(espClient);
Preferences prefs;

//Functionality
String macaddr, deviceId, topicToggle, topicPassword, topicStream, deviceKey;
bool armed = true;

//Heartbeat
unsigned long last_heartbeat = 0;
const unsigned long heartbeat_interval = 5000;

//Stream
unsigned long stream_begin = 0;
const unsigned long stream_time = 30000;

//Stats
float lightSensor_value = 0;
float temperature_value = 0;

void setup_wifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\nIP: " + WiFi.localIP().toString());
  Serial.println("MAC: " + WiFi.macAddress());
}


void callback(char* topic, byte* payload, unsigned int length) {
  String message;
  for (unsigned int i = 0; i < length; i++) message += (char)payload[i];
  String t = topic;
  Serial.println("[" + t + "] " + message);

  if (t == topicToggle) {
    armed = (message == "on");
    Serial.println("Armed: " + armed);
  }
  
  else if (t == topicPassword) {
    if (length == 0) return;
    deviceKey = message;
    prefs.putString("key", deviceKey);
    Serial.println("New key saved");
  }

  else if (t == topicStream) {
    if (message == "on") {
      Serial.println("Begin/Refresh stream.");
      //    millis() - 30s - stream end
      //stream_begin - 30s - stream end (unconventional I know but oh well)
      stream_begin = millis();
    }
    else if (message == "off") {
      Serial.println("End stream.");
      //                                      V You are here (still streaming)
      //   before stream - 30s - begin stream - 30s - end stream
      //                                      V You are here (stream ended prematurely)
      //set stream begin - 30s -  end stream  - 30s - end stream
      stream_begin = millis() - stream_time();
    }
  }
}
void reconnect_mqtt() {
  while (!client.connected()) {
    Serial.print("MQTT...");
    if (client.connect(deviceId.c_str(), mqtt_user, mqtt_pass)) {
      Serial.println("connected");
      client.subscribe(topicToggle.c_str());
      client.subscribe(topicPassword.c_str());
      client.subscribe(topicStream.c_str());
    } else {
      Serial.printf("failed rc=%d, retry in 5 s\n", client.state());
      delay(5000);
    }
  }
}

//setup pref, connect wifi, get mac, setup topics & mqtt
void setup() {
  Serial.begin(115200);

  prefs.begin("cfg", false);
  deviceKey = prefs.getString("key", "");

  setup_wifi();

  macaddr = WiFi.macAddress();

  deviceId      = "Device-" + macaddr;
  topicToggle   = "device/" + macaddr + "/toggle";
  topicPassword = "device/" + macaddr + "/password";
  topicStream   = "device/" + macaddr + "/stream";

  client.setServer(mqtt_server, mqtt_port);
  client.setCallback(callback);
}


void sendHeartbeat() { //sync request to server
  HTTPClient http;
  http.begin(String("http://") + api_host + ":" + api_port + "/device/sync-confirm");
  http.setTimeout(2000);
  http.addHeader("Content-Type", "application/x-www-form-urlencoded");

  String body = "macaddr=" + macaddr + 
  "&status=" + (armed ? "on" : "off") + 
  "&password=" + prefs.getString("key") + 
  "&lightSensor=" + lightSensor_value + 
  "&temperature=" + temperature_value;
  int code = http.POST(body);

  Serial.print("sync-confirm -> ");
  Serial.println(code);
  http.end();
}
void sendPicture() {}

void sendStream() {}


void loop() {
  if (!client.connected()) reconnect_mqtt();
  client.loop();

  unsigned long current_time = millis();

  // check time if past interval
  if (current_time >= last_heartbeat + heartbeat_interval) {
    last_heartbeat = current_time;
    sendHeartbeat();
  }

  // check if stream is still running
  //                V current_time (stream still on)
  // stream begin - 30s - stream end
  if (current_time <= stream_begin + stream_time) {
    sendStream();
  }
}