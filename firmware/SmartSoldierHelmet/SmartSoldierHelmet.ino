/* Smart Soldier Helmet - educational prototype. ESP32 DevKit V1.
 * Install MFRC522, TinyGPSPlus, DHT sensor library (and Adafruit Unified Sensor),
 * PulseSensor Playground, ArduinoJson 7.x. Do not deploy as a safety device.
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <SPI.h>
#include <MFRC522.h>
#include <TinyGPSPlus.h>
#include <DHT.h>
#include <PulseSensorPlayground.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>
#include <freertos/queue.h>
#include <math.h>

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* FIREBASE_URL = "https://smart-soldier-helmet-default-rtdb.firebaseio.com";
// Optional short-lived Firebase ID token; use secure authenticated rules.
const char* FIREBASE_TOKEN = "";
// Existing prototype uses insecure TLS. For real use set false and supply a valid root CA.
const bool DEMO_INSECURE_TLS = true;
const char* FIREBASE_ROOT_CA = "";

constexpr int RFID_SS = 5, RFID_RST = 27, DHT_PIN = 4;
constexpr int GPS_RX = 16, GPS_TX = 17, PULSE_PIN = 34, BUZZER_PIN = 25;
constexpr int PULSE_THRESHOLD = 550;
constexpr bool PASSIVE_BUZZER = true;
// Provisional demo zone; verify and change together with dashboard/app.py.
constexpr double ZONE_LATITUDE = 11.289656, ZONE_LONGITUDE = 78.235959;
constexpr double ZONE_RADIUS_METERS = 300.0;
constexpr unsigned long UPLOAD_MS = 2000, RESET_POLL_MS = 1200, DHT_MS = 2000;
constexpr int HR_WARNING = 100, HR_CRITICAL = 120;
constexpr float TEMP_WARNING = 35.0f, TEMP_CRITICAL = 40.0f;

MFRC522 rfid(RFID_SS, RFID_RST);
DHT dht(DHT_PIN, DHT11);
TinyGPSPlus gps;
PulseSensorPlayground pulse;
SemaphoreHandle_t snapshotMutex;
QueueHandle_t resetQueue;

enum Auth : uint8_t { WAITING, AUTHORIZED, DENIED };
struct Snapshot {
  Auth auth;
  uint32_t revision;
  char soldier[16];
  char session[48];
  char uid[24];
  char resetId[80];
  float bpm, temp, humidity;
  double lat, lon;
  bool gpsOk, fence, buzzer;
  uint8_t health; // 0 no confirmed high threshold; 1 warning; 2 critical
};
struct ResetCommand { char id[80]; };
Snapshot sharedState{}, localState{};
bool pulseReady = false, gpsAfterScan = false;
unsigned long lastDht = 0, lastBeat = 0, deniedAt = 0, lastBuzzerTick = 0;
unsigned int beatsAfterScan = 0;
uint8_t hrWarnCount = 0, hrCritCount = 0, tempWarnCount = 0, tempCritCount = 0;
bool buzzerOn = false;

void publishSnapshot() {
  xSemaphoreTake(snapshotMutex, portMAX_DELAY);
  sharedState = localState;
  xSemaphoreGive(snapshotMutex);
}
Snapshot getSnapshot() {
  Snapshot out;
  xSemaphoreTake(snapshotMutex, portMAX_DELAY);
  out = sharedState;
  xSemaphoreGive(snapshotMutex);
  return out;
}
const char* authLabel(Auth value) {
  return value == AUTHORIZED ? "AUTHORIZED" : value == DENIED ? "DENIED" : "WAITING_FOR_SCAN";
}
void setBuzzer(bool on) {
  if (on == buzzerOn) return;
  buzzerOn = on;
  if (PASSIVE_BUZZER) {
    if (on) tone(BUZZER_PIN, 2000); else noTone(BUZZER_PIN);
  } else digitalWrite(BUZZER_PIN, on ? HIGH : LOW);
}
void clearSensors() {
  localState.bpm = NAN; localState.temp = NAN; localState.humidity = NAN;
  localState.lat = NAN; localState.lon = NAN; localState.gpsOk = false;
  localState.fence = false; localState.health = 0; localState.buzzer = false;
  gpsAfterScan = false; beatsAfterScan = 0; lastBeat = 0;
  hrWarnCount = hrCritCount = tempWarnCount = tempCritCount = 0;
  lastDht = millis() - DHT_MS;
  setBuzzer(false);
}
void changeAuth(Auth status, const char* soldier, const char* uid) {
  clearSensors();
  localState.auth = status;
  ++localState.revision;
  snprintf(localState.soldier, sizeof(localState.soldier), "%s", soldier);
  snprintf(localState.uid, sizeof(localState.uid), "%s", uid);
  snprintf(localState.session, sizeof(localState.session), "%08lx-%08lx-%08lx", (unsigned long)esp_random(), (unsigned long)millis(), (unsigned long)localState.revision);
  if (status == DENIED) deniedAt = millis();
  publishSnapshot();
  Serial.printf("RFID: %s | %s\n", authLabel(status), soldier);
}

void scanRFID() {
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) return;
  char uid[24] = "";
  size_t offset = 0;
  for (byte i=0; i<rfid.uid.size && offset+2<sizeof(uid); ++i) {
    snprintf(uid+offset, sizeof(uid)-offset, "%02X", rfid.uid.uidByte[i]); offset += 2;
  }
  rfid.PICC_HaltA(); rfid.PCD_StopCrypto1();
  if (strcmp(uid,"B6661306")==0) changeAuth(AUTHORIZED,"Soldier_001",uid);
  else if (strcmp(uid,"DBCBF006")==0) changeAuth(AUTHORIZED,"Soldier_002",uid);
  else changeAuth(DENIED,"",uid);
}

double distanceM(double lat, double lon) {
  const double rad = PI / 180.0;
  double p1 = ZONE_LATITUDE*rad, p2=lat*rad;
  double a = pow(sin((p2-p1)/2),2)+cos(p1)*cos(p2)*pow(sin((lon-ZONE_LONGITUDE)*rad/2),2);
  if(a<0) a=0; if(a>1) a=1;
  return 6371000.0*2*asin(sqrt(a));
}
uint8_t advanceCount(uint8_t value, bool condition) { return condition ? (value<2 ? value+1 : 2) : 0; }
void readSensors() {
  unsigned long now = millis();
  // Drain GPS UART continuously; only use fixes decoded after authentication.
  while (Serial2.available()) {
    char c = (char)Serial2.read();
    if (localState.auth == AUTHORIZED && gps.encode(c) && gps.location.isUpdated()) {
      double la = gps.location.lat(), lo = gps.location.lng();
      if (gps.location.isValid() && !(la==0 && lo==0)) {
        localState.lat=la; localState.lon=lo; gpsAfterScan=true;
      }
    }
  }
  if (pulseReady) pulse.sawNewSample(); // supports software sampling mode as well
  bool beat = pulseReady && pulse.sawStartOfBeat();
  if (localState.auth != AUTHORIZED) return;
  localState.gpsOk = gpsAfterScan && gps.location.isValid() && gps.location.age() <= 5000;
  localState.fence = localState.gpsOk && distanceM(localState.lat,localState.lon)>ZONE_RADIUS_METERS;
  if (beat) {
    if (beatsAfterScan<3) ++beatsAfterScan;
    lastBeat = now;
    int bpm = pulse.getBeatsPerMinute();
    if (beatsAfterScan>=2 && bpm>=30 && bpm<=220) {
      localState.bpm=bpm;
      hrWarnCount=advanceCount(hrWarnCount,bpm>=HR_WARNING);
      hrCritCount=advanceCount(hrCritCount,bpm>HR_CRITICAL);
    } else { localState.bpm=NAN; hrWarnCount=hrCritCount=0; }
  }
  if (lastBeat && now-lastBeat>4000) { localState.bpm=NAN; hrWarnCount=hrCritCount=0; beatsAfterScan=0; }
  if (now-lastDht>=DHT_MS) {
    lastDht=now;
    float t=dht.readTemperature(), h=dht.readHumidity();
    localState.temp = (isfinite(t) && t>=-10 && t<=60) ? t : NAN;
    localState.humidity = (isfinite(h) && h>=0 && h<=100) ? h : NAN;
    tempWarnCount=advanceCount(tempWarnCount,isfinite(localState.temp)&&localState.temp>=TEMP_WARNING);
    tempCritCount=advanceCount(tempCritCount,isfinite(localState.temp)&&localState.temp>=TEMP_CRITICAL);
  }
  localState.health = (hrCritCount>=2||tempCritCount>=2)?2:(hrWarnCount>=2||tempWarnCount>=2)?1:0;
}
void updateBuzzer() {
  unsigned long now=millis();
  bool on=false;
  if (localState.auth==DENIED) on=now-deniedAt<600;
  else if (localState.auth==AUTHORIZED) {
    if (localState.health==2) on=(now%400)<200;
    else if (localState.fence) on=(now%1000)<300;
    else if (localState.health==1) on=(now%2000)<150;
  }
  setBuzzer(on);
  localState.buzzer=(localState.auth==AUTHORIZED&&(localState.health>0||localState.fence))||(localState.auth==DENIED&&now-deniedAt<600);
}

// All network calls run on a separate FreeRTOS task, so HTTP does not block RFID scanning.
bool firebase(const char* method, const String& path, const String& payload, String& result) {
  if (WiFi.status()!=WL_CONNECTED) return false;
  WiFiClientSecure client;
  if (DEMO_INSECURE_TLS) client.setInsecure();
  else { if (!strlen(FIREBASE_ROOT_CA)) return false; client.setCACert(FIREBASE_ROOT_CA); }
  HTTPClient http;
  String url=String(FIREBASE_URL)+path+".json";
  if(strlen(FIREBASE_TOKEN)) url+="?auth="+String(FIREBASE_TOKEN);
  if(!http.begin(client,url)) return false;
  http.setConnectTimeout(1500); http.setTimeout(2500);
  http.addHeader("Content-Type","application/json");
  int code;
  if(strcmp(method,"GET")==0) code=http.GET();
  else if(strcmp(method,"PUT")==0) code=http.PUT(payload);
  else code=http.PATCH(payload);
  bool ok=code>=200&&code<300;
  if(ok) result=http.getString();
  else Serial.printf("Firebase %s %s: HTTP %d\n",method,path.c_str(),code);
  http.end();
  return ok;
}
bool putDoc(const String& path, JsonDocument& doc) {
  String body,response; serializeJson(doc,body); return firebase("PUT",path,body,response);
}
bool sendAuth(const Snapshot& s) {
  JsonDocument d;
  d["status"]=authLabel(s.auth); d["soldier_id"]=s.soldier;
  d["session_id"]=s.session; d["updated_at"][".sv"]="timestamp";
  // Do not transmit raw card UID; card identity is local and only a prototype access check.
  return putDoc("/RFID_Status/current",d);
}
bool sendTelemetry(const Snapshot& s) {
  JsonDocument d;
  d["soldier_id"]=s.soldier; d["session_id"]=s.session; d["rfid_status"]="AUTHORIZED";
  if(isfinite(s.bpm)) d["heart_rate"]=s.bpm; else d["heart_rate"]=nullptr;
  if(isfinite(s.temp)) d["temperature"]=s.temp; else d["temperature"]=nullptr;
  if(isfinite(s.humidity)) d["humidity"]=s.humidity; else d["humidity"]=nullptr;
  d["gps_available"]=s.gpsOk;
  if(s.gpsOk) {d["latitude"]=s.lat; d["longitude"]=s.lon;}
  else {d["latitude"]=nullptr;d["longitude"]=nullptr;}
  d["status"]=s.health==2?"CRITICAL":s.fence?"GEO-FENCE ALERT":s.health==1?"WARNING":(!s.gpsOk||!isfinite(s.bpm)||!isfinite(s.temp)||!isfinite(s.humidity))?"SENSOR WAITING":"NORMAL";
  d["buzzer_status"]=s.buzzer?"ALERT ACTIVE":"OFF";
  d["updated_at"][".sv"]="timestamp";
  String body,response; serializeJson(d,body);
  return firebase("PATCH",String("/")+s.soldier,body,response);
}
void networkTask(void*) {
  uint32_t publishedRevision=0;
  unsigned long lastPoll=0,lastUpload=0,lastReconnect=0;
  bool uploadImmediately=true;
  char pendingReset[80]="", handledReset[80]="";
  for(;;) {
    unsigned long now=millis();
    if(WiFi.status()!=WL_CONNECTED) {
      if(now-lastReconnect>=10000) {lastReconnect=now;WiFi.reconnect();}
      vTaskDelay(pdMS_TO_TICKS(100)); continue;
    }
    Snapshot s=getSnapshot();
    // A new scan has priority over periodic telemetry and reset polling.
    if(s.revision!=publishedRevision) {
      if(sendAuth(s)) {
        publishedRevision=s.revision;uploadImmediately=true;
        if(s.auth==DENIED) {
          JsonDocument denied; denied["status"]="DENIED";denied["updated_at"][".sv"]="timestamp";
          putDoc("/Unknown_Cards/rfid",denied);
        }
      }
      vTaskDelay(pdMS_TO_TICKS(20)); continue;
    }
    if(pendingReset[0] && strcmp(s.resetId,pendingReset)==0) {
      JsonDocument ack; ack["request_id"]=pendingReset;ack["status"]="RESET_DONE";ack["updated_at"][".sv"]="timestamp";
      if(putDoc("/System_Control/reset_ack",ack)) {
        snprintf(handledReset,sizeof(handledReset),"%s",pendingReset);pendingReset[0]='\0';
      }
    }
    now=millis();
    if(now-lastPoll>=RESET_POLL_MS) {
      lastPoll=now;
      String response;
      if(firebase("GET","/System_Control/reset_request","",response)) {
        JsonDocument request;
        if(!deserializeJson(request,response)) {
          const char* command=request["command"]|"";
          const char* id=request["request_id"]|"";
          if(strcmp(command,"RESET_TO_WAITING")==0&&strlen(id)>0&&strlen(id)<sizeof(pendingReset)&&strcmp(id,handledReset)!=0&&strcmp(id,pendingReset)!=0) {
            snprintf(pendingReset,sizeof(pendingReset),"%s",id);
            ResetCommand cmd{};snprintf(cmd.id,sizeof(cmd.id),"%s",id);xQueueOverwrite(resetQueue,&cmd);
          }
        }
      }
    }
    s=getSnapshot();now=millis();
    if(!pendingReset[0]&&s.auth==AUTHORIZED&&s.revision==publishedRevision&&(uploadImmediately||now-lastUpload>=UPLOAD_MS)) {
      lastUpload=now;uploadImmediately=false;sendTelemetry(s);
    }
    vTaskDelay(pdMS_TO_TICKS(40));
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(BUZZER_PIN,OUTPUT);digitalWrite(BUZZER_PIN,LOW);
  SPI.begin(18,19,23,RFID_SS);rfid.PCD_Init();
  dht.begin();Serial2.begin(9600,SERIAL_8N1,GPS_RX,GPS_TX);
  analogReadResolution(10);pulse.analogInput(PULSE_PIN);pulse.setThreshold(PULSE_THRESHOLD);pulseReady=pulse.begin();
  Serial.println(pulseReady?"Pulse sensor initialized":"Pulse sensor initialization failed");
  snapshotMutex=xSemaphoreCreateMutex();resetQueue=xQueueCreate(1,sizeof(ResetCommand));
  if(!snapshotMutex||!resetQueue) {Serial.println("Task initialization failed");while(true) delay(1000);}
  changeAuth(WAITING,"","");
  WiFi.mode(WIFI_STA);WiFi.setAutoReconnect(true);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
  if(xTaskCreate(networkTask,"firebase",12288,nullptr,1,nullptr)!=pdPASS) {Serial.println("Firebase task failed");while(true) delay(1000);}
  Serial.println("Ready for RFID scan. Waiting for Wi-Fi connection if needed.");
}
void loop() {
  ResetCommand cmd{};
  if(xQueueReceive(resetQueue,&cmd,0)==pdTRUE) {
    snprintf(localState.resetId,sizeof(localState.resetId),"%s",cmd.id);
    changeAuth(WAITING,"","");
    Serial.println("Dashboard reset applied; ready for new card");
  }
  scanRFID();readSensors();updateBuzzer();
  unsigned long now=millis();
  if(now-lastBuzzerTick>=50) {lastBuzzerTick=now;publishSnapshot();}
  delay(2);
}
