import math
import time
from datetime import datetime

import requests
import streamlit as st
from streamlit_geolocation import streamlit_geolocation

st.set_page_config(
    page_title="Smart Soldier Helmet | Tactical Command Center",
    page_icon="🪖",
    layout="wide",
    initial_sidebar_state="collapsed",
)

FIREBASE_URL = "https://smart-soldier-helmet-default-rtdb.firebaseio.com"
SOLDIER_ID = "Soldier_001"
ZONE_LATITUDE = 11.101802
ZONE_LONGITUDE = 76.966400
ZONE_RADIUS = 300
REQUEST_TIMEOUT = 4


def firebase_get(path):
    """Read one Firebase RTDB path. Return (data, success)."""
    try:
        response = requests.get(
            f"{FIREBASE_URL}/{path}.json", timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
        return response.json(), True
    except (requests.RequestException, ValueError):
        return None, False


def as_dict(value):
    return value if isinstance(value, dict) else {}


def distance_m(lat1, lon1, lat2, lon2):
    earth_radius = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return earth_radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800;900&family=Share+Tech+Mono&display=swap');
:root{--line:#526641;--olive:#b4ca70;--text:#edf3e3;--muted:#b1bea2;--red:#ff7168;--yellow:#ecd078;--green:#9cdb91}
html,body,[data-testid="stAppViewContainer"],.stApp{background:radial-gradient(ellipse at 10% 0%,#29391f 0%,transparent 38%),linear-gradient(135deg,#080c07,#111b0f 55%,#080c07)!important;color:var(--text)!important}
[data-testid="stHeader"],footer,#MainMenu,[data-testid="stSidebar"]{display:none!important}
.block-container{max-width:100%!important;padding:.75rem 1.15rem .45rem!important}
[data-testid="stVerticalBlock"]{gap:.9rem!important}
[data-testid="stHorizontalBlock"]{align-items:stretch!important;gap:1rem!important}
.head{display:flex;justify-content:space-between;align-items:center;gap:16px;background:linear-gradient(100deg,#2a3b20,#111a0f);border:1px solid #637b48;border-left:7px solid var(--olive);border-radius:7px;padding:15px 21px;box-shadow:0 8px 24px #0007}
.brand{font:900 clamp(27px,3vw,39px)/1 'Barlow Condensed',sans-serif;letter-spacing:2px;color:#d8e99a}
.sub,.headright,.label,.small,.data,.foot{font-family:'Share Tech Mono',monospace}
.sub{font-size:11px;color:#c1cdaa;letter-spacing:1.5px;margin-top:5px}
.headright{text-align:right;color:#d2dfc0;font-size:11px;line-height:1.6}
.metric{background:linear-gradient(145deg,#26351f,#141e12);border:1px solid var(--line);border-top:4px solid #819b52;border-radius:7px;padding:14px 16px;min-height:112px;box-shadow:0 6px 17px #0005}
.label{font-size:11px;color:#b7c5a6;letter-spacing:1.4px}
.value{font:800 clamp(24px,2.7vw,36px)/1.15 'Barlow Condensed',sans-serif;color:#eff5df;margin-top:9px}
.msub{font:10px 'Share Tech Mono',monospace;color:#9eaf8b;margin-top:5px}
.panel{box-sizing:border-box;background:linear-gradient(145deg,#202f1b,#111a10);border:1px solid #526641;border-top:4px solid #829c52;border-radius:8px;padding:19px 20px;min-height:clamp(320px,43vh,440px);height:100%;box-shadow:0 7px 20px #0006}
.ptitle{font:800 clamp(18px,1.6vw,22px) 'Barlow Condensed',sans-serif;color:#d0e58d;letter-spacing:1.8px;border-bottom:1px solid #435438;padding-bottom:10px;margin-bottom:13px}
.pill{display:inline-block;border:1px solid currentColor;border-radius:4px;padding:6px 10px;font:12px 'Share Tech Mono',monospace;letter-spacing:1px;margin:3px 0 12px}
.good{color:var(--green)!important}.warn{color:var(--yellow)!important}.danger{color:var(--red)!important}.muted{color:var(--muted)!important}
.big{font:800 clamp(25px,2.5vw,34px) 'Barlow Condensed',sans-serif;color:var(--text);margin:9px 0}
.small{font-size:12px;line-height:1.75;color:#c0cbb4}
.data{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #3c4b31;padding:10px 0;font-size:12px;color:#c3cfb6}
.data b{color:#f0f4e8;text-align:right}
.alert{border:1px solid #9b4842;border-left:6px solid #f0645c;background:linear-gradient(90deg,#451916,#241310);border-radius:6px;padding:13px 16px;color:#ffd0cb;font:700 13px 'Share Tech Mono',monospace;margin-top:12px}

.access-overlay{position:fixed;inset:0;z-index:999999;background:rgba(0,0,0,.48);display:flex;align-items:center;justify-content:center;padding:20px;pointer-events:none}
.access-overlay-card{width:min(620px,92vw);text-align:center;padding:30px 26px;border:2px solid #ff5148;border-top:7px solid #ff5148;border-radius:10px;background:rgba(35,8,8,.88);box-shadow:0 0 28px rgba(255,45,45,.42),inset 0 0 24px rgba(255,45,45,.08);backdrop-filter:blur(5px)}
.access-overlay-card.blinking{animation:accessPulse .45s ease-in-out infinite alternate}
.access-overlay-title{font:900 clamp(34px,5vw,58px)/1 'Barlow Condensed',sans-serif;letter-spacing:3px;color:#ff625b;text-shadow:0 0 14px rgba(255,50,50,.65)}
.access-overlay-sub{font:700 clamp(13px,1.7vw,17px) 'Share Tech Mono',monospace;letter-spacing:1.5px;color:#ffe0dd;margin-top:14px}
.access-overlay-status{font:700 12px 'Share Tech Mono',monospace;letter-spacing:2px;color:#ff8a83;margin-top:18px}
@keyframes accessPulse{from{box-shadow:0 0 18px rgba(255,45,45,.25),inset 0 0 18px rgba(255,45,45,.04)}to{box-shadow:0 0 36px rgba(255,45,45,.58),inset 0 0 26px rgba(255,45,45,.12)}}
.event{border:1px solid #536642;border-left:6px solid #a7c568;background:#172315;border-radius:6px;padding:12px 15px;color:#dce8cb;font:12px 'Share Tech Mono',monospace}
.event.danger{border-color:#a64b45;border-left-color:#ff6258;background:#321614;color:#ffc1bb}
.foot{text-align:center;color:#8c9c79;font-size:10px;letter-spacing:1.4px;padding:6px}
@media(max-width:900px){.panel{min-height:260px}.headright{display:none}.block-container{padding:.5rem!important}}
</style>
""",
    unsafe_allow_html=True,
)


def render_dashboard():
    # Read Firebase records without deleting or changing anything in the database.
    soldier_data, soldier_ok = firebase_get(SOLDIER_ID)
    unknown_data, unknown_ok = firebase_get("Unknown_Cards")
    live_data, live_ok = firebase_get("RFID_Status/current")

    soldier_data = as_dict(soldier_data)
    unknown_data = as_dict(unknown_data)
    live_data = as_dict(live_data)

    soldier_scan = as_dict(soldier_data.get("rfid"))
    unknown_scan = as_dict(unknown_data.get("rfid"))
    records = {"live": live_data, "soldier": soldier_scan, "unknown": unknown_scan}

    def scan_signature(item):
        return tuple(str(item.get(key, "")) for key in
                     ("uid", "soldier", "status", "scan_time_ms", "updated_at_ms"))

    # On a fresh dashboard session, existing Firebase scans become the baseline.
    # They remain in Firebase but are not displayed as a new scan.
    if "rfid_baseline" not in st.session_state:
        st.session_state.rfid_baseline = {
            name: scan_signature(item) for name, item in records.items()
        }
        st.session_state.active_scan = None
    else:
        changed_records = []
        for name, item in records.items():
            if item.get("status") and scan_signature(item) != st.session_state.rfid_baseline.get(name):
                changed_records.append(item)
                st.session_state.rfid_baseline[name] = scan_signature(item)

        if changed_records:
            def scan_timestamp(item):
                try:
                    return int(item.get("scan_time_ms") or item.get("updated_at_ms") or 0)
                except (TypeError, ValueError):
                    return 0
            st.session_state.active_scan = max(changed_records, key=scan_timestamp).copy()

    current_scan = st.session_state.active_scan
    firebase_connected = soldier_ok or unknown_ok or live_ok

    if current_scan:
        raw_status = str(current_scan.get("status", "")).upper()
        uid = str(current_scan.get("uid") or "--")
        if raw_status in ("DENIED", "UNAUTHORIZED", "ACCESS DENIED"):
            rfid_status, rfid_class, unauthorized = "ACCESS DENIED", "danger", True
            holder = "UNAUTHORIZED USER"
        elif raw_status in ("AUTHORIZED", "ACCESS GRANTED"):
            rfid_status, rfid_class, unauthorized = "AUTHORIZED", "good", False
            holder = str(current_scan.get("soldier") or SOLDIER_ID)
        else:
            rfid_status, rfid_class, unauthorized = "WAITING FOR SCAN", "muted", False
            holder, uid = "WAITING", "--"
    else:
        uid, holder = "--", "WAITING"
        rfid_status, rfid_class, unauthorized = "WAITING FOR SCAN", "muted", False


    # Blink only for the first 3.5 seconds of each unauthorized scan.
    # Keep the red alert visible after the blinking stops.
    if unauthorized:
        current_unauthorized_signature = scan_signature(current_scan)
        if st.session_state.get("unauthorized_animation_signature") != current_unauthorized_signature:
            st.session_state.unauthorized_animation_signature = current_unauthorized_signature
            st.session_state.unauthorized_animation_started = time.time()

        animation_started = st.session_state.get("unauthorized_animation_started", time.time())
        should_blink = (time.time() - animation_started) < 3.5
        overlay_card_class = "access-overlay-card blinking" if should_blink else "access-overlay-card"

        st.markdown(
            '<div class="access-overlay">'
            f'<div class="{overlay_card_class}">'
            '<div class="access-overlay-title">ACCESS DENIED</div>'
            '<div class="access-overlay-sub">UNAUTHORIZED ACCESS</div>'
            '<div class="access-overlay-status">UNKNOWN RFID CARD DETECTED&nbsp; • &nbsp;AUTHENTICATION FAILED</div>'
            '</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.session_state.pop("unauthorized_animation_signature", None)
        st.session_state.pop("unauthorized_animation_started", None)

    # Hide old sensor readings unless a newly scanned authorized card is active.
    authorized = bool(current_scan) and rfid_status == "AUTHORIZED"
    if authorized:
        heart_rate = soldier_data.get("heart_rate", 0)
        temperature = soldier_data.get("temperature", 0)
        health_status = str(soldier_data.get("status", "NO DATA")).upper()
        identification = SOLDIER_ID
    elif unauthorized:
        heart_rate, temperature = 0, 0
        health_status = "INVALID"
        identification = "UNAUTHORIZED USER"
    else:
        heart_rate, temperature = 0, 0
        health_status = "WAITING FOR SCAN"
        identification = "WAITING FOR SCAN"

    # Location is browser/computer location, not the helmet's NEO-6M GPS.
    location = streamlit_geolocation()
    location_detected = bool(
        location
        and location.get("latitude") is not None
        and location.get("longitude") is not None
    )
    if location_detected:
        lat, lon = float(location["latitude"]), float(location["longitude"])
        accuracy = location.get("accuracy")
        distance = distance_m(ZONE_LATITUDE, ZONE_LONGITUDE, lat, lon)
        geofence = "INSIDE ZONE" if distance <= ZONE_RADIUS else "OUTSIDE ZONE"
        geo_class = "good" if distance <= ZONE_RADIUS else "danger"
        location_html = (
            f'<div class="data"><span>LATITUDE</span><b>{lat:.6f}</b></div>'
            f'<div class="data"><span>LONGITUDE</span><b>{lon:.6f}</b></div>'
            f'<div class="data"><span>DISTANCE TO SAFE ZONE</span><b>{distance:.0f} m</b></div>'
            f'<div class="data"><span>ACCURACY</span><b>{float(accuracy):.0f} m</b></div>'
        )
    else:
        geofence, geo_class = "LOCATION WAITING", "warn"
        location_html = (
            '<div class="big">LOCATION WAITING</div>'
            '<div class="small">Allow browser location permission to display current '
            'coordinates and geo-fence status.</div>'
        )

    health_abnormal = health_status in ("HEALTH ALERT", "CRITICAL")
    if unauthorized:
        ai_prediction, risk = "INVALID", "INVALID"
        mission = "ACCESS DENIED"
    elif not authorized:
        ai_prediction, risk = "WAITING", "WAITING"
        mission = "WAITING FOR SCAN"
    if unauthorized or not authorized:
        pass
    elif health_status == "CRITICAL":
        ai_prediction, risk = "CRITICAL CONDITION", "CRITICAL RISK"
    elif health_status == "HEALTH ALERT":
        ai_prediction, risk = "ABNORMAL PATTERN", "ELEVATED RISK"
    elif health_status == "NORMAL":
        ai_prediction, risk = "NORMAL PATTERN", "LOW RISK"
    else:
        ai_prediction, risk = "WAITING FOR DATA", "UNKNOWN"

    if unauthorized or not authorized:
        pass
    elif health_status == "NO DATA":
        mission = "AWAITING SENSOR DATA"
    elif health_abnormal and geofence == "OUTSIDE ZONE":
        mission = "CRITICAL ALERT"
    elif health_abnormal:
        mission = "HEALTH ALERT"
    elif geofence == "OUTSIDE ZONE":
        mission = "GEO-FENCE ALERT"
    else:
        mission = "SYSTEM OPERATIONAL"

    now = datetime.now().strftime("%d %b %Y  |  %H:%M:%S")
    firebase_label = "CONNECTED" if firebase_connected else "OFFLINE"
    firebase_class = "good" if firebase_connected else "danger"

    st.markdown(
        f'<div class="head"><div><div class="brand">🪖 SMART SOLDIER HELMET</div>'
        f'<div class="sub">AI-ENABLED FIELD SAFETY  /  TACTICAL COMMAND CENTER</div></div>'
        f'<div class="headright">● LIVE MONITORING<br>{now}<br>FIREBASE: '
        f'<span class="{firebase_class}">{firebase_label}</span><br>AUTO-REFRESH: 2 SEC</div></div>',
        unsafe_allow_html=True,
    )


    metrics = [
        ("SOLDIER IDENTIFICATION", identification, "RFID AUTHENTICATION"),
        ("HEART RATE", f"{heart_rate} BPM", "LIVE FIREBASE SENSOR VALUE" if authorized else "NO AUTHORIZED SENSOR DATA"),
        ("TEMPERATURE", f"{temperature} °C", "FIREBASE SENSOR VALUE" if authorized else "NO AUTHORIZED SENSOR DATA"),
        ("MISSION STATUS", mission, "CURRENT SYSTEM CONDITION"),
    ]
    cols = st.columns(4, gap="medium")
    for col, (label, value, sub) in zip(cols, metrics):
        with col:
            st.markdown(
                f'<div class="metric"><div class="label">{label}</div>'
                f'<div class="value">{value}</div><div class="msub">{sub}</div></div>',
                unsafe_allow_html=True,
            )

    left, middle, right = st.columns([1, 1, 1], gap="medium")
    with left:
        st.markdown(
            f'<div class="panel"><div class="ptitle">📍 GPS / GEO-FENCE LOCATION</div>'
            f'<div class="pill {geo_class}">{geofence}</div>{location_html}'
            f'<div class="small muted" style="margin-top:15px">SAFE ZONE RADIUS: {ZONE_RADIUS} m'
            f'<br>REFERENCE: {ZONE_LATITUDE:.6f}, {ZONE_LONGITUDE:.6f}</div></div>',
            unsafe_allow_html=True,
        )

    with middle:
        health_class = "danger" if health_abnormal else "good" if health_status == "NORMAL" else "warn"
        st.markdown(
            f'<div class="panel"><div class="ptitle">❤️ HEALTH MONITORING / AI ANALYSIS</div>'
            f'<div class="pill {health_class}">HEALTH: {health_status}</div>'
            f'<div class="data"><span>HEART RATE</span><b>{heart_rate} BPM</b></div>'
            f'<div class="data"><span>TEMPERATURE</span><b>{temperature} °C</b></div>'
            f'<div class="data"><span>AI HEALTH PREDICTION</span><b>{ai_prediction}</b></div>'
            f'<div class="data"><span>RISK LEVEL</span><b class="{health_class}">{risk}</b></div>'
            f'<div class="small muted" style="margin-top:15px">AI indication uses the latest health status received from Firebase.</div></div>',
            unsafe_allow_html=True,
        )

    with right:
        if unauthorized:
            rfid_message = (
                '<div class="alert">🚨 UNAUTHORIZED CARD DETECTED<br>'
                'ACCESS DENIED — CHECK CARD AUTHORIZATION</div>'
            )
        elif rfid_status == "AUTHORIZED":
            rfid_message = (
                '<div class="small good" style="margin-top:18px">✓ REGISTERED SOLDIER VERIFIED</div>'
            )
        else:
            rfid_message = (
                '<div class="small muted" style="margin-top:18px">PRESENT AN RFID CARD TO THE READER.<br>'
                'DASHBOARD IS WAITING FOR THE NEXT SCAN.</div>'
            )

        st.markdown(
            f'<div class="panel"><div class="ptitle">🔐 RFID AUTHENTICATION / SECURITY</div>'
            f'<div class="pill {rfid_class}">{rfid_status}</div>'
            f'<div class="data"><span>CARD HOLDER</span><b>{holder}</b></div>'
            f'<div class="data"><span>CARD UID</span><b>{uid}</b></div>'
            f'<div class="data"><span>FIREBASE LINK</span><b class="{firebase_class}">{firebase_label}</b></div>'
            f'{rfid_message}</div>',
            unsafe_allow_html=True,
        )

    if unauthorized:
        banner = '<div class="event danger">🚨 ACCESS DENIED — UNAUTHORIZED RFID CARD DETECTED</div>'
    elif mission in ("CRITICAL ALERT", "HEALTH ALERT", "GEO-FENCE ALERT"):
        banner = f'<div class="event danger">⚠ {mission} — COMMAND CENTER ATTENTION REQUIRED</div>'
    elif mission == "SYSTEM OPERATIONAL":
        banner = '<div class="event">● SYSTEM OPERATIONAL — RECEIVED PARAMETERS NORMAL</div>'
    else:
        banner = '<div class="event">● SYSTEM STANDBY — WAITING FOR SENSOR / LOCATION DATA</div>'
    st.markdown(banner, unsafe_allow_html=True)

    event_text = (
        f"UNAUTHORIZED RFID SCAN • UID {uid}" if unauthorized
        else f"Latest RFID status: {rfid_status}" if rfid_status == "AUTHORIZED"
        else "Monitoring active • waiting for the next RFID scan"
    )
    st.markdown(
        f'<div class="event {"danger" if unauthorized else ""}">LATEST EVENT  |  {now}  |  {event_text}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="foot">AI-ENABLED SMART SOLDIER HELMET • LIVE FIREBASE MONITORING • TACTICAL COMMAND VIEW</div>',
        unsafe_allow_html=True,
    )

    with st.expander("Firebase connection diagnostics"):
        st.write("Soldier_001 path:", "OK" if soldier_ok else "FAILED")
        st.write("Unknown_Cards path:", "OK" if unknown_ok else "FAILED")
        st.write("RFID_Status/current path:", "OK" if live_ok else "FAILED")
        st.write("Latest selected RFID record:", current_scan or "No scan record found")
        st.caption(
            "This dashboard checks all three paths every 2 seconds. Existing records at page load are treated as old baseline data; only later changes are displayed. "
            "If a card scan is written to a different Firebase path, tell me the exact path."
        )


# Streamlit fragments rerun this dashboard automatically without requiring a browser refresh.
if hasattr(st, "fragment"):
    @st.fragment(run_every="2s")
    def live_dashboard():
        render_dashboard()

    live_dashboard()
else:
    st.warning(
        "Your Streamlit version does not support automatic fragment refresh. "
        "Update Streamlit with: py -m pip install --upgrade streamlit"
    )
    if st.button("Refresh dashboard now"):
        st.rerun()
    render_dashboard()
