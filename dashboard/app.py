import math
from datetime import datetime, timezone

import requests
import streamlit as st
import streamlit.components.v1 as components

# ============================================================
# PAGE CONFIG
# ============================================================
st.set_page_config(
    page_title="Smart Soldier Helmet",
    page_icon="🪖",
    layout="wide",
    initial_sidebar_state="collapsed",
)

FIREBASE_URL = "https://smart-soldier-helmet-default-rtdb.firebaseio.com"
SOLDIER_NAMES = {
    "Soldier_001": "SOLDIER 1",
    "Soldier_002": "SOLDIER 2",
}
REQUEST_TIMEOUT = 5
REFRESH_SECONDS = 5

ZONE_LATITUDE = 11.101802
ZONE_LONGITUDE = 76.966400
ZONE_RADIUS_METERS = 300

# ESP32 firmware must listen to this path and acknowledge the request.
RESET_REQUEST_PATH = "/System_Control/reset_request"
RESET_ACK_PATH = "/System_Control/reset_ack"


# ============================================================
# FIREBASE HELPERS
# ============================================================
def firebase_request(method, path, payload=None):
    url = f"{FIREBASE_URL}{path}.json"
    try:
        response = requests.request(
            method,
            url,
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        return response.json(), None
    except requests.RequestException as exc:
        return None, str(exc)


def firebase_get(path):
    return firebase_request("GET", path)


def firebase_put(path, payload):
    return firebase_request("PUT", path, payload)


def safe_float(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def distance_m(lat1, lon1, lat2, lon2):
    radius = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 2 * radius * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def top_card(label, value, note):
    st.markdown(
        f"""
        <div class="top-card">
            <div class="card-label">{label}</div>
            <div class="card-value">{value}</div>
            <div class="card-note">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def show_waiting(message="Scan an authorized soldier RFID card to begin monitoring."):
    st.markdown(
        f"""
        <div class="status-pill status-wait">WAITING FOR SCAN</div>
        <div class="big-status">WAITING FOR AUTHENTICATION</div>
        <div class="small-mono">{message}</div>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# PAGE-LOAD RESET
# This runs once for a new Streamlit browser session, not every
# 5-second fragment refresh. ESP32 must process and acknowledge it.
# ============================================================
if "helmet_reset_request_id" not in st.session_state:
    request_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    reset_payload = {
        "command": "RESET_TO_WAITING",
        "request_id": request_id,
        "requested_at": datetime.now(timezone.utc).isoformat(),
    }

    _, reset_error = firebase_put(RESET_REQUEST_PATH, reset_payload)

    st.session_state.helmet_reset_request_id = request_id
    st.session_state.helmet_reset_pending = True
    st.session_state.helmet_reset_error = reset_error


# ============================================================
# MILITARY DASHBOARD STYLE
# ============================================================
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800;900&family=Share+Tech+Mono&display=swap');
:root{--army:#a6b85b;--bright:#d4e58a;--line:#465637;--text:#e5eadc}
html,body,[data-testid="stAppViewContainer"],.stApp{background:#090e08;color:var(--text)}
[data-testid="stHeader"]{height:0;visibility:hidden}
[data-testid="stToolbar"]{visibility:hidden;height:0}
[data-testid="stDecoration"]{display:none}
.block-container{max-width:1800px;padding:12px 16px 6px 16px!important}
.stApp{background:radial-gradient(ellipse at 12% 0%,rgba(111,132,61,.18),transparent 34%),linear-gradient(145deg,#090d08,#11170f 55%,#080b07)}
p,label,.stMarkdown{color:var(--text)}
.command-header{display:flex;justify-content:space-between;align-items:center;gap:16px;background:linear-gradient(110deg,#24321d,#11190f);border:1px solid #596d3b;border-left:7px solid var(--army);border-radius:5px;padding:13px 24px;margin:0 0 9px 0;min-height:82px}
.command-title{font-family:'Barlow Condensed',sans-serif;font-size:clamp(27px,3vw,40px);font-weight:900;color:var(--bright);letter-spacing:2px;line-height:1}
.command-subtitle{font-family:'Share Tech Mono',monospace;font-size:10px;color:#c0c9ad;letter-spacing:1.7px;margin-top:5px}
.header-right{text-align:right;font-family:'Share Tech Mono',monospace;font-size:10px;line-height:1.7;color:#d0dda9;white-space:nowrap}
.top-card{background:linear-gradient(145deg,#20291b,#141b12);border:1px solid var(--line);border-top:3px solid #71864a;border-radius:5px;padding:11px 15px;height:94px;overflow:hidden}
.card-label{font-family:'Share Tech Mono',monospace;color:#aab69a;font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.card-value{font-family:'Barlow Condensed',sans-serif;color:#eff4df;font-size:clamp(22px,2.3vw,34px);font-weight:800;line-height:1.15;margin-top:9px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card-note{font-family:'Share Tech Mono',monospace;color:#a6b58d;font-size:9px;letter-spacing:.7px;margin-top:4px}
.panel{background:linear-gradient(145deg,rgba(29,39,25,.98),rgba(15,22,14,.98));border:1px solid #4b5c39;border-top:3px solid #71864a;border-radius:5px;padding:12px 15px;min-height:335px;height:100%;overflow:hidden}
.panel-title{font-family:'Barlow Condensed',sans-serif;font-size:clamp(16px,1.7vw,23px);font-weight:800;color:var(--bright);letter-spacing:1.1px;text-transform:uppercase;border-bottom:1px solid #465637;padding-bottom:8px;margin-bottom:9px;white-space:normal}
.status-pill{display:inline-block;border:1px solid #71925a;border-radius:3px;padding:5px 9px;font-family:'Share Tech Mono',monospace;font-size:10px;letter-spacing:1px;color:#a8dc91;margin:1px 0 8px}
.status-denied{border-color:#a54c45;color:#ffaaa0;background:#301616}
.status-wait{border-color:#8c8146;color:#e5d58b;background:#2b2713}
.big-status{font-family:'Barlow Condensed',sans-serif;font-size:clamp(21px,2vw,29px);font-weight:800;color:#f0f4df;line-height:1.1;margin:6px 0}
.small-mono{font-family:'Share Tech Mono',monospace;font-size:10px;line-height:1.6;color:#c2cbb6}
.data-row{display:flex;justify-content:space-between;gap:8px;border-bottom:1px solid #394631;padding:8px 0;font-family:'Share Tech Mono',monospace;font-size:10px;color:#c3ccb8}
.data-row b{color:#f0f4df;text-align:right}
.bottom-strip{border:1px solid #465637;border-left:5px solid #a6b85b;border-radius:4px;padding:7px 12px;margin-top:7px;background:#172116;font-family:'Share Tech Mono',monospace;font-size:10px;color:#d2dfb9}
.footer{text-align:center;color:#82906e;font-family:'Share Tech Mono',monospace;font-size:9px;letter-spacing:1.3px;padding:6px 0 0}
iframe{border:1px solid #566a3c;border-radius:4px}
@media(max-width:900px){.panel{min-height:300px}.command-header{align-items:flex-start}.header-right{font-size:8px}}
</style>
""",
    unsafe_allow_html=True,
)


# ============================================================
# LIVE DASHBOARD
# ============================================================
@st.fragment(run_every=f"{REFRESH_SECONDS}s")
def live_dashboard():
    now = datetime.now().strftime("%d %b %Y | %H:%M:%S")

    # While the ESP32 reset is pending, do not read or show old soldier data.
    if st.session_state.get("helmet_reset_pending", True):
        ack, ack_error = firebase_get(RESET_ACK_PATH)
        expected_id = st.session_state.helmet_reset_request_id

        if isinstance(ack, dict) and ack.get("request_id") == expected_id:
            st.session_state.helmet_reset_pending = False
        else:
            st.markdown(
                f"""
                <div class="command-header">
                  <div>
                    <div class="command-title">🪖 SMART SOLDIER HELMET</div>
                    <div class="command-subtitle">AI-ENABLED FIELD SAFETY / TACTICAL COMMAND CENTER</div>
                  </div>
                  <div class="header-right">● RESETTING HELMET<br>{now}<br>WAITING FOR ESP32 ACK</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            cols = st.columns(4, gap="small")
            labels = [
                ("SOLDIER IDENTIFICATION", "WAITING FOR SCAN", "RFID AUTHENTICATION"),
                ("HEART RATE", "-- BPM", "LOCKED UNTIL AUTHORIZED"),
                ("TEMPERATURE", "-- °C", "LOCKED UNTIL AUTHORIZED"),
                ("MISSION STATUS", "STANDBY", "RESET IN PROGRESS"),
            ]
            for col, (label, value, note) in zip(cols, labels):
                with col:
                    top_card(label, value, note)

            left, middle, right = st.columns(3, gap="small")
            with left:
                st.markdown('<div class="panel"><div class="panel-title">📍 GPS / GEO-FENCE LOCATION</div>', unsafe_allow_html=True)
                show_waiting("Location is hidden until the ESP32 confirms reset and a valid card is scanned.")
                st.markdown("</div>", unsafe_allow_html=True)
            with middle:
                st.markdown('<div class="panel"><div class="panel-title">❤️ HEALTH MONITORING / AI ANALYSIS</div>', unsafe_allow_html=True)
                show_waiting("Old Firebase sensor values are being ignored.")
                st.markdown("</div>", unsafe_allow_html=True)
            with right:
                st.markdown('<div class="panel"><div class="panel-title">🔐 RFID AUTHENTICATION / SECURITY</div>', unsafe_allow_html=True)
                show_waiting("RFID reader should remain active and scan for a valid card.")
                st.markdown("</div>", unsafe_allow_html=True)

            if ack_error:
                st.warning(f"Waiting for ESP32 reset acknowledgement. Firebase read: {ack_error}")
            else:
                st.info("The dashboard will unlock after the ESP32 acknowledges this reset request.")
            st.markdown('<div class="footer">AI-ENABLED SMART SOLDIER HELMET • RESET HANDSHAKE</div>', unsafe_allow_html=True)
            return

    # Read current authentication state before reading any soldier telemetry.
    auth, auth_error = firebase_get("/RFID_Status/current")
    if auth_error:
        st.error(f"Firebase authentication read error: {auth_error}")
        return

    auth = auth if isinstance(auth, dict) else {}
    rfid_status = str(auth.get("status", "WAITING_FOR_SCAN")).strip().upper()
    soldier_id = str(auth.get("soldier_id", "")).strip()

    authorized = (
        rfid_status in {"AUTHORIZED", "ACCESS GRANTED"}
        and soldier_id in SOLDIER_NAMES
    )
    denied = rfid_status in {"ACCESS DENIED", "DENIED", "UNAUTHORIZED"}

    soldier_data = {}
    soldier_error = None

    # Crucial: old soldier data is never read unless current RFID state is authorized.
    if authorized:
        soldier_data, soldier_error = firebase_get(f"/{soldier_id}")
        if not isinstance(soldier_data, dict):
            soldier_data = {}

    if authorized:
        heart_rate = safe_float(soldier_data.get("heart_rate"))
        temperature = safe_float(soldier_data.get("temperature"))
        humidity = safe_float(soldier_data.get("humidity"))
        health_status = str(soldier_data.get("status", "UNKNOWN")).upper()
        soldier_label = SOLDIER_NAMES[soldier_id]
        mission = health_status.replace("_", " ")
        header_status = f"LIVE MONITORING | {soldier_label}"
    elif denied:
        heart_rate = temperature = humidity = None
        health_status = "LOCKED"
        soldier_label = "ACCESS DENIED"
        mission = "ACCESS DENIED"
        header_status = "SECURITY ALERT | ACCESS DENIED"
    else:
        heart_rate = temperature = humidity = None
        health_status = "LOCKED"
        soldier_label = "WAITING FOR SCAN"
        mission = "AWAITING AUTHENTICATION"
        header_status = "WAITING FOR RFID AUTHENTICATION"

    st.markdown(
        f"""
        <div class="command-header">
          <div>
            <div class="command-title">🪖 SMART SOLDIER HELMET</div>
            <div class="command-subtitle">AI-ENABLED FIELD SAFETY / TACTICAL COMMAND CENTER</div>
          </div>
          <div class="header-right">● {header_status}<br>{now}<br>FIREBASE: CONNECTED<br>AUTO-REFRESH: {REFRESH_SECONDS} SEC</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        top_card("SOLDIER IDENTIFICATION", soldier_label, "RFID AUTHENTICATION")
    with c2:
        top_card("HEART RATE", f"{heart_rate:.0f} BPM" if heart_rate is not None else "-- BPM", "LIVE FIREBASE SENSOR VALUE")
    with c3:
        top_card("TEMPERATURE", f"{temperature:.1f} °C" if temperature is not None else "-- °C", "DHT11 AIR TEMPERATURE")
    with c4:
        top_card("MISSION STATUS", mission, "CURRENT SYSTEM CONDITION")

    left, middle, right = st.columns([1.02, 1.02, 1.0], gap="small")

    # GPS / Google Maps panel
    with left:
        st.markdown('<div class="panel"><div class="panel-title">📍 GPS / GEO-FENCE LOCATION</div>', unsafe_allow_html=True)
        if authorized:
            lat = safe_float(soldier_data.get("latitude"))
            lon = safe_float(soldier_data.get("longitude"))
            gps_flag = soldier_data.get("gps_available", False)
            gps_ok = (
                gps_flag is True or str(gps_flag).lower() == "true"
            ) and lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180

            if gps_ok:
                dist = distance_m(ZONE_LATITUDE, ZONE_LONGITUDE, lat, lon)
                fence = "INSIDE SAFE ZONE" if dist <= ZONE_RADIUS_METERS else "GEO-FENCE ALERT"
                map_url = f"https://maps.google.com/maps?q={lat:.6f},{lon:.6f}&z=16&output=embed"
                st.markdown(
                    f'<div class="status-pill">GPS FIX: ACTIVE</div>'
                    f'<div class="small-mono">{lat:.6f}, {lon:.6f} | {fence} | {dist:.0f} m from zone</div>',
                    unsafe_allow_html=True,
                )
                components.iframe(map_url, height=205, scrolling=False)
                st.markdown(
                    f'<div class="small-mono">SAFE ZONE RADIUS: {ZONE_RADIUS_METERS} m<br>MAP POSITION: HELMET GPS</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="status-pill status-wait">LOCATION WAITING</div>'
                    '<div class="big-status">GPS FIX NOT AVAILABLE</div>'
                    '<div class="small-mono">Waiting for NEO-6M GPS coordinates from the helmet.</div>',
                    unsafe_allow_html=True,
                )
        elif denied:
            st.markdown(
                '<div class="status-pill status-denied">ACCESS DENIED</div>'
                '<div class="big-status">LOCATION LOCKED</div>'
                '<div class="small-mono">Unknown RFID card detected. Soldier location is hidden.</div>',
                unsafe_allow_html=True,
            )
        else:
            show_waiting("Scan an authorized card to enable helmet GPS.")
        st.markdown("</div>", unsafe_allow_html=True)

    # Health panel
    with middle:
        st.markdown('<div class="panel"><div class="panel-title">❤️ HEALTH MONITORING / AI ANALYSIS</div>', unsafe_allow_html=True)
        if authorized:
            st.markdown(f'<div class="status-pill">HEALTH: {health_status}</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="data-row"><span>HEART RATE</span><b>{heart_rate:.0f} BPM</b></div>'
                if heart_rate is not None else
                '<div class="data-row"><span>HEART RATE</span><b>NO DATA</b></div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="data-row"><span>AIR TEMPERATURE</span><b>{temperature:.1f} °C</b></div>'
                if temperature is not None else
                '<div class="data-row"><span>AIR TEMPERATURE</span><b>NO DATA</b></div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="data-row"><span>HUMIDITY</span><b>{humidity:.1f} %</b></div>'
                if humidity is not None else
                '<div class="data-row"><span>HUMIDITY</span><b>NO DATA</b></div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="data-row"><span>AI HEALTH PREDICTION</span><b>NOT CONNECTED</b></div>'
                '<div class="data-row"><span>RISK LEVEL</span><b>NOT CALCULATED</b></div>'
                '<div class="small-mono" style="margin-top:9px">Sensor values refresh every 5 seconds. AI prediction is not enabled yet.</div>',
                unsafe_allow_html=True,
            )
        elif denied:
            st.markdown(
                '<div class="status-pill status-denied">ACCESS DENIED</div>'
                '<div class="big-status">MONITORING STOPPED</div>'
                '<div class="small-mono">Health readings are hidden. ESP32 must stop sensor uploads until a valid card is scanned.</div>',
                unsafe_allow_html=True,
            )
        else:
            show_waiting("Health values remain locked until RFID authentication succeeds.")
        st.markdown("</div>", unsafe_allow_html=True)

    # RFID / security panel
    with right:
        st.markdown('<div class="panel"><div class="panel-title">🔐 RFID AUTHENTICATION / SECURITY</div>', unsafe_allow_html=True)
        if authorized:
            st.markdown(
                f'<div class="status-pill">AUTHORIZED</div>'
                f'<div class="data-row"><span>CARD HOLDER</span><b>{SOLDIER_NAMES[soldier_id]}</b></div>'
                '<div class="data-row"><span>RFID STATUS</span><b>AUTHORIZED</b></div>'
                '<div class="data-row"><span>FIREBASE LINK</span><b>CONNECTED</b></div>'
                '<div class="data-row"><span>HELMET STATUS</span><b>ACTIVE</b></div>'
                '<div class="small-mono" style="margin-top:18px;color:#9fd28c">✓ REGISTERED SOLDIER VERIFIED</div>',
                unsafe_allow_html=True,
            )
        elif denied:
            st.markdown(
                '<div class="status-pill status-denied">ACCESS DENIED</div>'
                '<div class="big-status">UNKNOWN CARD</div>'
                '<div class="data-row"><span>AUTHENTICATION</span><b>REJECTED</b></div>'
                '<div class="data-row"><span>SENSOR MONITORING</span><b>STOPPED</b></div>'
                '<div class="data-row"><span>RFID READER</span><b>ACTIVE / SCANNING</b></div>'
                '<div class="small-mono" style="margin-top:18px;color:#ffaaa0">ACCESS DENIED remains until a valid card is scanned.</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="status-pill status-wait">WAITING FOR SCAN</div>'
                '<div class="big-status">RFID SCANNER READY</div>'
                '<div class="data-row"><span>AUTHENTICATION</span><b>PENDING</b></div>'
                '<div class="data-row"><span>SENSOR MONITORING</span><b>LOCKED</b></div>'
                '<div class="data-row"><span>RFID READER</span><b>ACTIVE / SCANNING</b></div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    event = (
        "SYSTEM OPERATIONAL — RECEIVING LIVE PARAMETERS"
        if authorized else
        "SECURITY LOCK ACTIVE — UNKNOWN RFID CARD REJECTED"
        if denied else
        "WAITING FOR AUTHORIZED RFID SCAN"
    )
    st.markdown(f'<div class="bottom-strip">● {event}</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="bottom-strip">LATEST EVENT | {now} | RFID STATUS: {rfid_status} | AUTO UPDATE: EVERY {REFRESH_SECONDS} SECONDS</div>',
        unsafe_allow_html=True,
    )
    if soldier_error:
        st.warning(f"Soldier data read issue: {soldier_error}")
    st.markdown(
        '<div class="footer">AI-ENABLED SMART SOLDIER HELMET • LIVE FIREBASE MONITORING • TACTICAL COMMAND VIEW</div>',
        unsafe_allow_html=True,
    )


live_dashboard()
