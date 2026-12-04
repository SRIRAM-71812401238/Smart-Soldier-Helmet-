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
[data-testid="stVerticalBlock"]{gap:.75rem!important}
[data-testid="stHorizontalBlock"]{align-items:stretch!important;gap:.8rem!important}
.head{display:flex;justify-content:space-between;align-items:center;gap:16px;background:linear-gradient(100deg,#2a3b20,#111a0f);border:1px solid #637b48;border-left:7px solid var(--olive);border-radius:7px;padding:15px 21px;box-shadow:0 8px 24px #0007}
.brand{font:900 clamp(27px,3vw,39px)/1 'Barlow Condensed',sans-serif;letter-spacing:2px;color:#d8e99a}
.sub,.headright,.label,.small,.data,.foot{font-family:'Share Tech Mono',monospace}
.sub{font-size:11px;color:#c1cdaa;letter-spacing:1.5px;margin-top:5px}
.headright{text-align:right;color:#d2dfc0;font-size:11px;line-height:1.6}
.metric{background:linear-gradient(145deg,#26351f,#141e12);border:1px solid var(--line);border-top:4px solid #819b52;border-radius:7px;padding:14px 16px;min-height:112px;box-shadow:0 6px 17px #0005}
.label{font-size:11px;color:#b7c5a6;letter-spacing:1.4px}
.value{font:800 clamp(24px,2.7vw,36px)/1.15 'Barlow Condensed',sans-serif;color:#eff5df;margin-top:9px}
.msub{font:10px 'Share Tech Mono',monospace;color:#9eaf8b;margin-top:5px}
.panel{box-sizing:border-box;background:linear-gradient(145deg,#202f1b,#111a10);border:1px solid #526641;border-top:4px solid #829c52;border-radius:8px;padding:17px 18px;min-height:clamp(310px,43vh,440px);height:100%;box-shadow:0 7px 20px #0006}
.ptitle{font:800 clamp(18px,1.6vw,22px) 'Barlow Condensed',sans-serif;color:#d0e58d;letter-spacing:1.8px;border-bottom:1px solid #435438;padding-bottom:10px;margin-bottom:13px}
.pill{display:inline-block;border:1px solid currentColor;border-radius:4px;padding:6px 10px;font:12px 'Share Tech Mono',monospace;letter-spacing:1px;margin:3px 0 12px}
.good{color:var(--green)!important}.warn{color:var(--yellow)!important}.danger{color:var(--red)!important}.muted{color:var(--muted)!important}
.big{font:800 clamp(25px,2.5vw,34px) 'Barlow Condensed',sans-serif;color:var(--text);margin:9px 0}
.small{font-size:12px;line-height:1.75;color:#c0cbb4}
.data{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #3c4b31;padding:10px 0;font-size:12px;color:#c3cfb6}
.data b{color:#f0f4e8;text-align:right}
.alert{border:1px solid #9b4842;border-left:6px solid #f0645c;background:linear-gradient(90deg,#451916,#241310);border-radius:6px;padding:13px 16px;color:#ffd0cb;font:700 13px 'Share Tech Mono',monospace;margin-top:12px}
.event{border:1px solid #536642;border-left:6px solid #a7c568;background:#172315;border-radius:6px;padding:12px 15px;color:#dce8cb;font:12px 'Share Tech Mono',monospace}
.event.danger{border-color:#a64b45;border-left-color:#ff6258;background:#321614;color:#ffc1bb}
.foot{text-align:center;color:#8c9c79;font-size:10px;letter-spacing:1.4px;padding:6px}
.flash{position:fixed;inset:0;z-index:999999;pointer-events:none;display:flex;align-items:center;justify-content:center;background:rgba(220,0,0,.24);box-shadow:inset 0 0 0 12px #ff2929,inset 0 0 120px #f00;animation:flashPulse .32s steps(2,end) infinite}
.flashbox{background:#8f0808;border:4px solid #ffaaa3;border-radius:10px;padding:28px 42px;text-align:center;color:#fff;font:900 clamp(30px,5vw,68px)/1.2 'Barlow Condensed',sans-serif;letter-spacing:3px;box-shadow:0 0 60px #f00}
.flashbox small{display:block;font:700 14px 'Share Tech Mono',monospace;letter-spacing:2px;margin-top:12px}
@keyframes flashPulse{0%,100%{opacity:1}50%{opacity:.22}}

/* Responsive layout: desktop, tablet and phone */
*{box-sizing:border-box}
img,svg,iframe{max-width:100%}
.stMarkdown,.element-container{min-width:0}
.data span,.data b{overflow-wrap:anywhere;word-break:break-word}
@media(min-width:1200px){
  .block-container{padding:1rem clamp(1rem,2vw,2rem) .7rem!important}
  .panel{min-height:clamp(340px,48vh,520px);padding:clamp(16px,1.4vw,24px)}
  .metric{min-height:clamp(112px,15vh,150px);padding:clamp(13px,1.2vw,20px)}
}
@media(max-width:1100px){
  .block-container{padding:.75rem!important}
  .head{padding:13px 15px}
  .headright{font-size:10px}
  .panel{min-height:300px;padding:14px}
  .value{font-size:clamp(22px,3vw,32px)}
}
@media(max-width:700px){
  .block-container{padding:.5rem .55rem!important}
  [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;gap:.55rem!important}
  [data-testid="stHorizontalBlock"]>[data-testid="column"]{
    flex:1 1 100%!important;width:100%!important;min-width:100%!important;
  }
  .head{padding:12px;gap:8px}
  .brand{font-size:clamp(23px,7vw,32px);letter-spacing:1px}
  .sub{font-size:9px;letter-spacing:.7px;line-height:1.4}
  .headright{display:none}
  .metric{min-height:92px;padding:11px 12px}
  .label{font-size:10px}
  .value{font-size:clamp(25px,8vw,34px)}
  .msub{font-size:9px}
  .panel{min-height:0!important;height:auto!important;padding:14px;margin-bottom:4px}
  .ptitle{font-size:19px;letter-spacing:1px}
  .data{font-size:11px;gap:8px}
  .small{font-size:11px}
  .flash{padding:12px;box-shadow:inset 0 0 0 6px #ff2929,inset 0 0 60px #f00}
  .flashbox{padding:22px 15px;font-size:clamp(28px,9vw,44px)}
  .flashbox small{font-size:11px;line-height:1.5}
}
@media(min-width:701px) and (max-width:1100px){
  [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important}
  [data-testid="stHorizontalBlock"]>[data-testid="column"]{
    min-width:calc(50% - .5rem)!important;flex:1 1 calc(50% - .5rem)!important;
  }
}

</style>
""",
    unsafe_allow_html=True,
)


def render_dashboard():
    # Poll all paths used by the existing ESP32 sketch, plus the optional live-state path.
    soldier_data, soldier_ok = firebase_get(SOLDIER_ID)
    unknown_data, unknown_ok = firebase_get("Unknown_Cards")
    live_data, live_ok = firebase_get("RFID_Status/current")

    soldier_data = as_dict(soldier_data)
    unknown_data = as_dict(unknown_data)
    live_data = as_dict(live_data)

    # Existing ESP32 code PATCHes {rfid:{uid,soldier,status,scan_time_ms}} at these paths.
    soldier_scan = as_dict(soldier_data.get("rfid"))
    unknown_scan = as_dict(unknown_data.get("rfid"))

    # Prefer the explicit live path when it contains a scan. Otherwise fall back to
    # the two paths written by the original ESP32 sketch.
    scan_candidates = []
    if live_data.get("status"):
        scan_candidates.append(live_data)

    for candidate in (soldier_scan, unknown_scan):
        if candidate.get("status"):
            scan_candidates.append(candidate)

    def scan_timestamp(item):
        try:
            return int(item.get("scan_time_ms") or item.get("updated_at_ms") or 0)
        except (TypeError, ValueError):
            return 0

    if scan_candidates:
        current_scan = max(scan_candidates, key=scan_timestamp)
        raw_status = str(current_scan.get("status", "WAITING FOR SCAN")).upper()
        uid = str(current_scan.get("uid") or "--")
        holder = str(current_scan.get("soldier") or SOLDIER_ID)
        # Accept common status spellings used by sketches.
        if raw_status in ("DENIED", "UNAUTHORIZED", "ACCESS DENIED"):
            rfid_status = "ACCESS DENIED"
            rfid_class = "danger"
            unauthorized = True
        elif raw_status in ("AUTHORIZED", "ACCESS GRANTED"):
            rfid_status = "AUTHORIZED"
            rfid_class = "good"
            unauthorized = False
        else:
            rfid_status = "WAITING FOR SCAN"
            rfid_class = "muted"
            unauthorized = False
    else:
        current_scan = {}
        uid, holder = "--", SOLDIER_ID
        rfid_status, rfid_class, unauthorized = "WAITING FOR SCAN", "muted", False

    # Detect a newly changed scan so the red flash happens once per unique event.
    scan_key = "|".join(
        str(current_scan.get(k, "")) for k in ("uid", "status", "scan_time_ms", "updated_at_ms")
    )
    if "last_scan_key" not in st.session_state:
        st.session_state.last_scan_key = scan_key
    if "flash_until" not in st.session_state:
        st.session_state.flash_until = 0.0
    if unauthorized and scan_key and scan_key != st.session_state.last_scan_key:
        st.session_state.flash_until = time.monotonic() + 3.0
    st.session_state.last_scan_key = scan_key
    show_flash = unauthorized and time.monotonic() < st.session_state.flash_until

    heart_rate = soldier_data.get("heart_rate", "--")
    temperature = soldier_data.get("temperature", "--")
    health_status = str(soldier_data.get("status", "NO DATA")).upper()
    firebase_connected = soldier_ok or unknown_ok or live_ok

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
    if health_status == "CRITICAL":
        ai_prediction, risk = "CRITICAL CONDITION", "CRITICAL RISK"
    elif health_status == "HEALTH ALERT":
        ai_prediction, risk = "ABNORMAL PATTERN", "ELEVATED RISK"
    elif health_status == "NORMAL":
        ai_prediction, risk = "NORMAL PATTERN", "LOW RISK"
    else:
        ai_prediction, risk = "WAITING FOR DATA", "UNKNOWN"

    if health_status == "NO DATA":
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
        f'<span class="{firebase_class}">{firebase_label}</span><br>UPDATE: MANUAL</div></div>',
        unsafe_allow_html=True,
    )

    if show_flash:
        st.markdown(
            '<div class="flash"><div class="flashbox">🚨 ACCESS DENIED 🚨'
            '<small>UNAUTHORIZED RFID CARD DETECTED</small></div></div>',
            unsafe_allow_html=True,
        )

    metrics = [
        ("SOLDIER IDENTIFICATION", SOLDIER_ID, "ACTIVE HELMET PROFILE"),
        ("HEART RATE", f"{heart_rate} BPM", "LIVE FIREBASE SENSOR VALUE"),
        ("TEMPERATURE", f"{temperature} °C", "FIREBASE SENSOR VALUE"),
        ("MISSION STATUS", mission, "CURRENT SYSTEM CONDITION"),
    ]
    cols = st.columns(4, gap="small")
    for col, (label, value, sub) in zip(cols, metrics):
        with col:
            st.markdown(
                f'<div class="metric"><div class="label">{label}</div>'
                f'<div class="value">{value}</div><div class="msub">{sub}</div></div>',
                unsafe_allow_html=True,
            )

    left, middle, right = st.columns([1, 1, 1], gap="small")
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
            "Firebase is checked only when the page loads or you press CHECK LATEST DATA. "
            "If a card scan is written to a different Firebase path, tell me the exact path."
        )


# Firebase is read once per page load. No automatic or manual refresh control.
render_dashboard()
