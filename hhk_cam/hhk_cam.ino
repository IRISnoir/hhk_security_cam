#include <WiFi.h>
#include <PubSubClient.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <DHT.h>
#include <Adafruit_NeoPixel.h>
#include "esp_camera.h"

#define DHT11_PIN 2
#define LDR_PIN 1
#define PIR_PIN 21
#define BUZZER_PIN 14
#define NEOPIXEL 39
#define NUM_LEDS 12

// Camera pins of the ESP32-S3-N16R8 camera board.
// The same pins work for the OV2640, OV3660 and OV5640 versions.
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  15
#define SIOD_GPIO_NUM  4
#define SIOC_GPIO_NUM  5
#define Y9_GPIO_NUM    16
#define Y8_GPIO_NUM    17
#define Y7_GPIO_NUM    18
#define Y6_GPIO_NUM    12
#define Y5_GPIO_NUM    10
#define Y4_GPIO_NUM    8
#define Y3_GPIO_NUM    9
#define Y2_GPIO_NUM    11
#define VSYNC_GPIO_NUM 6
#define HREF_GPIO_NUM  7
#define PCLK_GPIO_NUM  13

//Connection
const char* ssid = "wifi_phongthi";
const char* password = "123456789";
const char* mqtt_server = "192.168.31.182";
const int   mqtt_port = 1883;
const char* mqtt_user = "esp32_client";
const char* mqtt_pass = "123456";
const char* api_host = "192.168.31.193";
const int api_port = 8000;

//Parts init
// DHT11
DHT dht11(DHT11_PIN, DHT11);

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

//Photo capture
unsigned long last_capture = 0;
const unsigned long capture_cooldown = 2000;

//Stream
bool stream_active = false;
unsigned long stream_lease_expires_at = 0;
const unsigned long STREAM_LEASE_MS = 30000;
const unsigned long STREAM_PUSH_INTERVAL_MS = 150;
const int STREAM_MAX_FAILS = 10;
int stream_failures = 0;
unsigned long last_stream_send = 0;

//Stats
int lightSensor_value = 0;
float temperature_value = 0;
int pir_value = 0;

//Buzzer
const int melody[] = {400, 200, 400, 200};
const int duration[] = {150, 150, 150, 150};
bool alarm_active = false;
int alarm_note_index = 0;
unsigned long alarm_note_started = 0;

//LED
Adafruit_NeoPixel ring(NUM_LEDS, NEOPIXEL, NEO_RGB + NEO_KHZ800);

//Camera
camera_fb_t *fb;

void setup_wifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\nIP: " + WiFi.localIP().toString());
  Serial.println("MAC: " + WiFi.macAddress());
}


bool initCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer   = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM;  c.pin_d1 = Y3_GPIO_NUM;
  c.pin_d2 = Y4_GPIO_NUM;  c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM;  c.pin_d5 = Y7_GPIO_NUM;
  c.pin_d6 = Y8_GPIO_NUM;  c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk  = XCLK_GPIO_NUM;
  c.pin_pclk  = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM;
  c.pin_href  = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM;     // on older core 2.x this is pin_sscb_sda
  c.pin_sccb_scl = SIOC_GPIO_NUM;     // and pin_sscb_scl
  c.pin_pwdn  = PWDN_GPIO_NUM;
  c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size   = FRAMESIZE_VGA;     // 640x480: plenty for snapshots
  c.jpeg_quality = 12;                // lower number = better quality, bigger file
  c.fb_count     = 2;
  c.fb_location  = CAMERA_FB_IN_PSRAM;
  c.grab_mode    = CAMERA_GRAB_LATEST;

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("camera init failed: 0x%x\n", err);
    return false;
  }

  sensor_t* s = esp_camera_sensor_get();
  if (s->id.PID == OV3660_PID) {      // OV3660 quirks (same as the official example)
    s->set_vflip(s, 1);
    s->set_brightness(s, 1);
    s->set_saturation(s, -2);
  }
  return true;
}


void callback(char* topic, byte* payload, unsigned int length) {
  String message;
  for (unsigned int i = 0; i < length; i++) message += (char)payload[i];
  String t = topic;
  Serial.println("[" + t + "] " + message);

  if (t == topicToggle) {
    armed = (message == "on");
    Serial.println("Armed: " + String(armed));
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
      stream_active = true;
      stream_lease_expires_at = millis() + STREAM_LEASE_MS;
      stream_failures = 0;
    }
    else if (message == "off") {
      Serial.println("End stream.");
      stream_active = false;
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

  dht11.begin();
  ring.begin();
  pinMode(PIR_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  ring.setBrightness(30);

  prefs.begin("cfg", false);
  deviceKey = prefs.getString("key", "");

  setup_wifi();

  macaddr = WiFi.macAddress();

  deviceId      = "Device-" + macaddr;
  topicToggle   = "device/" + macaddr + "/toggle";
  topicPassword = "device/" + macaddr + "/password";
  topicStream   = "device/" + macaddr + "/stream";

  if (!initCamera()) {
    Serial.println("Camera initialization failed!");
  } else {
    Serial.println("Camera initialized successfully!");
  }

  camera_fb_t* fb = esp_camera_fb_get();
  if (fb) {
    Serial.printf("Camera test OK, Captured: %u bytes\n", fb->len);   // expect roughly 20-80 KB
    esp_camera_fb_return(fb);                          // always give the buffer back
  } else {
    Serial.println("Capture failed");
  }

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
void sendPicture() {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) return;

  String head = "--xx\r\nContent-Disposition: form-data; name=\"macaddr\"\r\n\r\n" + macaddr +
    "\r\n--xx\r\nContent-Disposition: form-data; name=\"password\"\r\n\r\n" + prefs.getString("key", "") +
    "\r\n--xx\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
  String tail = "\r\n--xx--\r\n";

  size_t total = head.length() + fb->len + tail.length();
  uint8_t* body = (uint8_t*) ps_malloc(total);      // one buffer, in PSRAM
  if (body) {
    memcpy(body, head.c_str(), head.length());
    memcpy(body + head.length(), fb->buf, fb->len);
    memcpy(body + head.length() + fb->len, tail.c_str(), tail.length());

    HTTPClient http;
    http.begin(String("http://") + api_host + ":" + api_port + "/picture/upload");
    http.setTimeout(4000);
    http.addHeader("Content-Type", "multipart/form-data; boundary=xx");
    int code = http.POST(body, total);
    Serial.println(code);
    if (code != 200) Serial.println(http.getString());
    http.end();
    free(body);
  }
  esp_camera_fb_return(fb);
}
void sendStream() {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) {
    if (++stream_failures >= STREAM_MAX_FAILS) stream_active = false;
    return;
  }

  HTTPClient http;
  http.begin(String("http://") + api_host + ":" + api_port + "/stream/frame");
  http.setTimeout(4000);
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-Macaddr", macaddr);
  http.addHeader("X-Password", prefs.getString("key", ""));
  int code = http.POST(fb->buf, fb->len);
  if (code == 409 || code == 403) {
    stream_active = false;
  } else if (code >= 200 && code < 300) {
    stream_failures = 0;
  } else if (++stream_failures >= STREAM_MAX_FAILS) {
    stream_active = false;
  }
  http.end();
  esp_camera_fb_return(fb);
}



void startAlarm() {
  alarm_active = true;
  alarm_note_index = 0;
  alarm_note_started = millis();
  tone(BUZZER_PIN, melody[alarm_note_index], duration[alarm_note_index]);
}

void updateAlarm(unsigned long current_time) {
  if (!alarm_active) return;
  if (current_time - alarm_note_started < (unsigned long)(duration[alarm_note_index] + 30)) return;

  noTone(BUZZER_PIN);
  alarm_note_index++;
  if (alarm_note_index >= 4) {
    alarm_active = false;
    return;
  }

  alarm_note_started = current_time;
  tone(BUZZER_PIN, melody[alarm_note_index], duration[alarm_note_index]);
}


void loop() {
  if (!client.connected()) reconnect_mqtt();
  client.loop();

  unsigned long current_time = millis();
  updateAlarm(current_time);

  // get part info
  temperature_value = dht11.readTemperature();
  lightSensor_value = analogRead(LDR_PIN);
  pir_value = digitalRead(PIR_PIN);

  // check time if past interval
  if (current_time >= last_heartbeat + heartbeat_interval) {
    last_heartbeat = current_time;
    sendHeartbeat();
  }

  // check if capture cooldown finished
  if (current_time >= last_capture + capture_cooldown) {
    if (pir_value == HIGH) {
      last_capture = current_time;
      Serial.println("Motion detected.");
      if (lightSensor_value >= 2000) {
        ring.fill(ring.Color(255, 255, 255));
        ring.show();
        if (!stream_active) delay(1000);
      }
      sendPicture();
      startAlarm();
      ring.clear();
      ring.show();
    }
  }

  if (stream_active && (int32_t)(current_time - stream_lease_expires_at) >= 0) {
    stream_active = false;
  }
  if (stream_active) {
    if (current_time >= last_stream_send + STREAM_PUSH_INTERVAL_MS) {
      last_stream_send = current_time;
      sendStream();
    }
  }
}
