# Smart Soldier Helmet — integrated prototype

## Before replacing anything
Back up your working `dashboard/app.py` and existing ESP32 sketch. This package preserves the established Firebase URL, soldier IDs, paths and pin assignments. It adds session IDs and Firebase server timestamps. Dashboard logic has been unit-tested; firmware compilation, live rendering, Firebase permissions, network timing and actual hardware operation are not verified in this environment.

## 1. ESP32 firmware
Open `firmware/SmartSoldierHelmet/SmartSoldierHelmet.ino` in Arduino IDE. Select your existing ESP32 board and COM port. Enter your own Wi-Fi name and password at the top; do not commit passwords to GitHub. Install these libraries in Library Manager if missing:
- MFRC522
- TinyGPSPlus
- DHT sensor library by Adafruit and Adafruit Unified Sensor
- PulseSensor Playground (current library; ESP32 support depends on board/core version)
- ArduinoJson 7.x

Verify the sketch before uploading. Pin mapping: RC522 SS=5, SCK=18, MOSI=23, MISO=19, RST=27; DHT11=4; GPS TX to GPIO16, GPS RX to GPIO17; pulse OUT=34; buzzer=25. RC522 is 3.3 V only. Confirm the GPS breakout and sensor supply requirements. Confirm buzzer type; change PASSIVE_BUZZER for active buzzer if needed, and use a driver if load exceeds GPIO limits. Open Serial Monitor at 115200 baud.

Firmware runs Firebase calls in a separate FreeRTOS task from the RFID reader. Target: send RFID changes as soon as the network task is available, upload sensor snapshot every two seconds, check reset requests about every 1.2 seconds. Network delays may increase these intervals. Only authorized sessions upload telemetry. Local warnings use sensor thresholds; buzzer sounds intermittently for confirmed warning/critical and outside-zone alerts, and briefly for a denied card. The GPS may take time to obtain a real fix.

## 2. Dashboard
Copy `dashboard/app.py` to your existing project's `dashboard/app.py`. Copy `requirements.txt` and `.streamlit/config.toml` to the project root if using the dark theme. From project root in PowerShell:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run dashboard/app.py
```

Use `py` instead of `python` if your Windows installation uses the Python launcher. Opening the dashboard requests a reset and waits for the matching ESP32 acknowledgement. Use one active dashboard session: a second browser session sends a new reset request. Scan after the reset completes. Sidebar has a retry/reset button and optional map embed.

## 3. Firebase / security
Existing paths: `/RFID_Status/current`, `/Soldier_001`, `/Soldier_002`, `/Unknown_Cards/rfid`, `/System_Control/reset_request`, `/System_Control/reset_ack`. New authorized sessions carry matching `session_id`, and telemetry uses server-resolved `updated_at` timestamps. Data older than 15 seconds is hidden; legacy records without session/timestamp are explicitly marked unverified and are not counted as confirmed health alerts. Server timestamps indicate upload time, not a separate timestamp for each sensor. The dashboard reads current RFID state, then telemetry, then rechecks RFID state to reduce race errors. A short in-flight network delay can still exist.

Do not make Firebase rules public. Authenticated rules must allow the specific intended clients to read/write their required paths; no rules are changed by this package. Optional dashboard token: `HELMET_FIREBASE_TOKEN` environment variable or Streamlit secret. Optional ESP32 token: `FIREBASE_TOKEN` (short-lived, requires renewal). Provision proper Firebase authentication and CA trust for non-demo use. ESP32's `DEMO_INSECURE_TLS = true` preserves prototype behavior; it does not authenticate the server. Switch to false and supply the appropriate root CA for secure TLS. RFID UID matching is easily cloned and not real secure authentication. Google Maps embed shares coordinates with the map provider; use only consenting demo subjects and turn it off if inappropriate.

## 4. Safe-zone and AI settings
The centre (11.289656, 78.235959) and 300-metre radius are provisional demo settings, not a verified site boundary. Update the constants in **both** firmware and Python to your intended test site before testing. Thresholds: heart rate warning 100–120 BPM, critical >120 BPM; ambient temperature warning 35–<40 C, critical >=40 C. DHT11 measures ambient air, not body temperature. These are prototype thresholds only. The Python model fits a Gaussian baseline to 500 reproducible synthetic samples (heart rate, air temperature, humidity) and displays an anomaly index 0–100. It is not a validated medical risk prediction and does not trigger the buzzer. Threshold alerts are separate from AI. The dashboard counts distinct uploads, while the hardware counts new beats and DHT reads, so alert confirmation times can differ. The event log is in-session only, not a permanent database audit log.

## 5. Demo acceptance tests
- Boot ESP32; dashboard receives matching reset acknowledgement and displays waiting for RFID.
- Scan each authorized card separately; new session appears and old readings are not shown as new-session data.
- Scan unknown card; access denied, brief buzzer, monitoring hidden; rescan authorized card.
- Wait for pulse, ambient air and GPS readings; missing/invalid measurements never show as zero or as normal.
- Check safe zone with valid GPS coordinates inside/outside the configured demo centre; do not change real person's location or use fabricated data without labeling a simulation.
- Use a safe bench simulation to test threshold warning/critical; do not intentionally induce extreme heart rate or heat exposure.
- Unplug ESP32 or disable its network; after stale timeout, old sensor data is hidden. Reconnect and confirm recovery.
- Reset from sidebar and rescan.
- Inspect Firebase for matching session IDs and server timestamps.

## Local logic tests
From this package root:

```powershell
python -m pip install pytest requests
python -m pytest -q tests
```

Seven test groups passed in the build environment. The firmware has not been compiled here because Arduino tooling and hardware are unavailable. No live database writes were performed during creation.
