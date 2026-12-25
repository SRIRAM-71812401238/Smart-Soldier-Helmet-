"""Smart Soldier Helmet — Streamlit tactical command dashboard.

Run: python -m pip install "streamlit>=1.37,<2"
     python -m streamlit run app.py

Reads the current ESP32 MPU6500/SOS firmware's Firebase RTDB contract.
No fabricated sensor values. No writes except an operator-confirmed reset.
"""
from __future__ import annotations

import html
import json
import math
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import streamlit as st

# Match the uploaded ESP32 firmware. Override both coordinates together
# (and the firmware constants) when moving the demonstration safe zone.
FIREBASE_URL = os.getenv(
    "HELMET_FIREBASE_URL",
    "https://smart-soldier-helmet-default-rtdb.firebaseio.com",
).rstrip("/")
FIREBASE_TOKEN = os.getenv("HELMET_FIREBASE_TOKEN", "")
SOLDIER_NAMES = {"Soldier_001": "SOLDIER 1", "Soldier_002": "SOLDIER 2"}
ZONE_LATITUDE = float(os.getenv("HELMET_ZONE_LATITUDE", "11.289656"))
ZONE_LONGITUDE = float(os.getenv("HELMET_ZONE_LONGITUDE", "78.235959"))
ZONE_RADIUS_METERS = float(os.getenv("HELMET_ZONE_RADIUS", "300"))
REFRESH_SECONDS = 2
REQUEST_TIMEOUT = 3
STALE_SECONDS = 15
RESET_TIMEOUT = 25
RESET_REQUEST_PATH = "/System_Control/reset_request"
RESET_ACK_PATH = "/System_Control/reset_ack"
IST = timezone(timedelta(hours=5, minutes=30))
MOTION_FIELDS = (
    "accel_x_g", "accel_y_g", "accel_z_g",
    "gyro_x_dps", "gyro_y_dps", "gyro_z_dps",
)

CSS = """
<style>
:root{--bg:#0a0f0d;--panel:#151f1a;--panel2:#111914;--line:#344438;--olive:#b1c98b;--text:#edf3e9;--muted:#a5b5a9;--dim:#819489;--green:#a5d792;--amber:#f1cc79;--red:#ff9892;--blue:#a5c7ed}
html,body,.stApp,[data-testid="stAppViewContainer"]{background:#0a0f0d;color:var(--text)}
.stApp{background:radial-gradient(ellipse at 8% 0%,#283a27 0%,transparent 34%),linear-gradient(145deg,#0a100c,#111a15 48%,#0a0f0d)}
.block-container{max-width:1540px;padding:1.35rem 1.65rem 2rem}
[data-testid="stHeader"]{background:transparent}
[data-testid="stDecoration"]{display:none}
[data-testid="stMarkdownContainer"] p{color:var(--muted)}
[data-testid="stCaptionContainer"] p{color:#b2c1b3!important}
[data-testid="stMarkdownContainer"] a{color:#c2d99d}
[data-testid="stVerticalBlock"]{gap:.6rem}
.helmet-ui,.helmet-ui *{box-sizing:border-box}
.helmet-ui{font-family:Inter,"Segoe UI",system-ui,sans-serif;font-size:14px;color:var(--text);line-height:1.45}
.helmet-ui h1,.helmet-ui h2,.helmet-ui h3,.helmet-ui p{margin:0;padding:0;color:inherit;text-align:left;overflow-wrap:anywhere}
.hdr{display:flex;align-items:center;justify-content:space-between;gap:20px;position:relative;padding:22px 26px;border:1px solid #45583e;border-left:5px solid #9bb375;background:linear-gradient(110deg,#253623,#17241b 56%,#141e18);border-radius:10px;box-shadow:0 12px 28px #0005;overflow:hidden}
.brand{display:flex;align-items:center;gap:16px;min-width:0}
.brand-icon{display:grid;place-items:center;flex:none;width:54px;height:54px;background:#182517;border:1px solid #6c8451;border-radius:12px;font-size:29px}
.hdr h1{font-weight:800;font-size:clamp(24px,3vw,39px);line-height:1.08;letter-spacing:-.045em;color:#edf2df}
.sub{font-size:12px;letter-spacing:.06em;color:#b7c6a8;margin-top:7px!important;font-weight:500}
.hdr-meta{display:flex;flex-direction:column;align-items:flex-end;gap:7px;min-width:150px}
.time{font-size:12px;font-variant-numeric:tabular-nums;color:#b8c7b3;text-align:right}
.pill{display:inline-flex;align-items:center;gap:7px;line-height:1.25;font-size:11px;font-weight:750;padding:6px 10px;border-radius:999px;border:1px solid #526249;background:#1b291e;color:#c8dfb6;letter-spacing:.035em;white-space:normal}
.pill.good{background:#1e3424;border-color:#426a47;color:#b9e9ac}
.pill.warn{background:#302b1b;border-color:#736139;color:#f4d48b}
.pill.bad{background:#401e1d;border-color:#9a5350;color:#ffb5ae}
.pill.neutral{background:#212a25;border-color:#44564a;color:#bccbc0}
.dot{display:inline-block;width:7px;height:7px;flex:none;border-radius:50%;background:currentColor}
.alert{margin-top:9px;display:flex;gap:14px;align-items:center;padding:19px 22px;border:1px solid #7d653c;border-left:5px solid #dfb964;border-radius:10px;background:linear-gradient(105deg,#322a1a,#222119);box-shadow:0 9px 26px #0004;color:#f4d69b}
.alert h2{font-size:21px;line-height:1.1;letter-spacing:.02em;font-weight:850}
.alert p{margin-top:6px!important;font-size:13px;color:#f0d9af}
.alert.sos{padding:24px 25px;background:linear-gradient(105deg,#852522,#591d1d 55%,#341b1a);border:2px solid #ff8d84;border-left:9px solid #ffb4ac;color:#fff4f2;animation:sosPulse 2.4s ease-in-out infinite}
.alert.sos h2{font-size:clamp(26px,3.6vw,43px);letter-spacing:.035em}
.alert.sos p{color:#ffe5e1;font-weight:600}
.alert.danger{background:linear-gradient(105deg,#4c2121,#292017);border-color:#ab605b;color:#ffc0bb}
.alert.danger p{color:#ffd3cf}
.alert-symbol{flex:none;display:grid;place-items:center;width:48px;height:48px;border:1px solid currentColor;border-radius:9px;font-weight:800;font-size:20px;letter-spacing:.03em}
.alert.sos .alert-symbol{height:62px;width:62px;font-size:23px}
@keyframes sosPulse{0%,100%{box-shadow:0 0 0 0 #ff67553a,0 10px 28px #0005}50%{box-shadow:0 0 0 5px #ff67551c,0 10px 32px #d92b2333}}
@media(prefers-reduced-motion:reduce){.alert.sos{animation:none}}
.denied-overlay{position:fixed;inset:0;z-index:999999;display:grid;place-items:center;pointer-events:none;background:#420b0bcf;backdrop-filter:blur(2px);will-change:opacity;animation:deniedDismiss 3s linear forwards}
.denied-overlay-inner{text-align:center;padding:24px;max-width:90vw;color:#fff4f3}
.denied-overlay-inner strong{font-size:clamp(32px,7vw,76px);font-weight:900;line-height:1.1;letter-spacing:.02em;display:block}
.denied-overlay-inner span{font-size:16px;color:#ffd6d3;display:block;margin-top:14px}
@keyframes deniedDismiss{0%,80%{opacity:1;visibility:visible}100%{opacity:0;visibility:hidden}}

.section{font-weight:800;color:#dce7d7;font-size:16px;letter-spacing:.015em;margin:18px 0 10px!important}
.summary{display:grid;grid-template-columns:1.15fr repeat(3,1fr) 1.3fr;gap:10px}
.metric{position:relative;min-width:0;padding:15px 16px 13px;border:1px solid var(--line);border-radius:9px;background:linear-gradient(145deg,#202d23,#161f19);box-shadow:0 7px 17px #0003}
.metric:before{content:"";position:absolute;left:15px;right:15px;top:0;height:2px;background:linear-gradient(90deg,#8ba866,transparent)}
.metric.warn:before{background:linear-gradient(90deg,#e0b867,transparent)}
.metric.bad:before{background:linear-gradient(90deg,#ea7b72,transparent)}
.label{color:#b1c0b0;font-size:11px;font-weight:650;letter-spacing:.06em;text-transform:uppercase}
.metric-value{font-size:clamp(25px,2.55vw,37px);font-weight:800;letter-spacing:-.05em;line-height:1.1;color:#eff6e9;margin-top:12px;font-variant-numeric:tabular-nums;word-break:normal;overflow-wrap:anywhere}
.metric-value.word{font-size:clamp(19px,1.9vw,28px);letter-spacing:-.025em}
.unit{color:#b5c7b0;font-weight:600;font-size:12px;letter-spacing:0;margin-left:4px}
.metric-note{font-size:11px;color:#9eafa1;margin-top:6px;min-height:16px;overflow-wrap:anywhere}
.metric.good .metric-value{color:#b9e2ad}
.metric.warn .metric-value{color:#f4d48b}
.metric.bad .metric-value{color:#ffb1a9}
.main-grid{display:grid;grid-template-columns:1.12fr 1fr .94fr;gap:12px;margin-top:12px;align-items:stretch}
.panel{min-width:0;background:linear-gradient(145deg,#18241b,#111a15);border:1px solid var(--line);border-radius:10px;padding:17px;box-shadow:0 8px 20px #0004}
.panel-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:15px;flex-wrap:wrap}
.panel h2{font-size:17px;font-weight:780;letter-spacing:-.015em;color:#e6eee1;line-height:1.25}
.panel-sub{font-size:11px;color:#9aaca0;margin-top:3px}
.map{position:relative;min-height:236px;border:1px solid #3e5344;border-radius:7px;overflow:hidden;background:radial-gradient(ellipse at 50% 50%,#25362a,#121b16)}
.map iframe{height:236px;width:100%;border:0;display:block;background:#18241b}
.map-empty{min-height:236px;display:flex;align-items:center;justify-content:center;text-align:center;padding:20px;background:repeating-linear-gradient(0deg,transparent 0px,transparent 31px,#31423955 32px),repeating-linear-gradient(90deg,transparent 0px,transparent 31px,#31423955 32px)}
.map-empty .target{margin:auto;width:68px;height:68px;border-radius:50%;border:1px dashed #638458;display:grid;place-items:center;color:#abc998;font-size:28px;box-shadow:0 0 0 15px #6d96551b}
.map-empty strong{display:block;margin-top:23px;color:#dce9d8;font-size:15px}
.map-empty small{display:block;color:#a8b8ae;margin-top:5px;font-size:12px}
.data-row{display:flex;justify-content:space-between;align-items:flex-start;gap:9px;padding:10px 0;border-bottom:1px solid #314036;font-size:12px;color:#aebdb1}
.data-row:last-child{border-bottom:0;padding-bottom:0}
.data-row b{color:#edf4e8;font-weight:650;text-align:right;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.data-row b.good{color:#b4dfa6}.data-row b.warn{color:#eacb84}.data-row b.bad{color:#ffaaa0}
.zone{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 0 4px;font-size:12px;color:#aebdb1}
.map-link{font-size:12px;text-decoration:underline!important;color:#c7dea0!important}
.hero-state{border:1px solid #3c5140;border-radius:8px;background:#19291e;padding:15px;margin-bottom:7px}
.hero-state .big{color:#e1f0db;font-size:21px;font-weight:770;letter-spacing:-.03em;margin-top:8px}
.hero-state.warn{background:#302b1c;border-color:#6c5c35}
.hero-state.bad{background:#352120;border-color:#7e4744}
.hero-state.neutral{background:#1b2620;border-color:#3b4f42}
.hero-state .note{font-size:12px;color:#b8c6b8;margin-top:5px}
.ai-card{padding:12px;margin-top:13px;border:1px solid #384a3e;border-radius:8px;background:#111a15}
.ai-card strong{display:block;font-size:12px;color:#d9e7d5}
.ai-card p{color:#a7b5aa;margin-top:5px!important;font-size:12px}
.motion-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px}
.motion-panel{min-width:0;background:#19251d;border:1px solid #394c3c;border-radius:8px;padding:13px}
.motion-panel h3{font-size:14px;font-weight:730;color:#e3eee0;margin-bottom:12px}
.axis{display:grid;grid-template-columns:21px minmax(0,1fr) 76px;gap:9px;align-items:center;margin:12px 0;font-variant-numeric:tabular-nums}
.axis-label{font-weight:750;font-size:12px;color:#d4e3d2}
.axis-track{height:13px;border-radius:4px;position:relative;background:#0d1710;border:1px solid #34483a;overflow:hidden}
.axis-track:after{content:"";position:absolute;left:50%;top:0;bottom:0;width:1px;background:#86988c}
.axis-fill{height:100%;position:absolute;border-radius:3px;opacity:.9}
.axis-value{text-align:right;font-size:13px;font-weight:700;color:#e7f0e4}
.motion-meta{display:flex;justify-content:space-between;gap:12px;margin-top:12px;padding-top:10px;border-top:1px solid #35463b;color:#aec2ae;font-size:12px}
.motion-meta b{color:#edf4e9}
.motion-bottom{margin-top:12px!important;color:#9eb0a3;font-size:12px}
.footer-grid{display:grid;grid-template-columns:1fr .75fr;gap:12px;margin-top:12px}
.event{display:grid;grid-template-columns:10px 76px minmax(0,1fr);align-items:start;gap:10px;padding:8px 0;border-bottom:1px solid #314036}
.event:last-child{border-bottom:0}
.event-dot{width:8px;height:8px;border-radius:50%;background:#a8c69b;margin-top:5px}
.event-dot.warn{background:#e8c173}.event-dot.bad{background:#f68b82}
.event-time{font-size:11px;font-variant-numeric:tabular-nums;color:#a8b9ab}
.event-text{font-size:12px;color:#e1eadd;overflow-wrap:anywhere}
.footer{margin:15px 0 0;color:#95a697;font-size:11px;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;border-top:1px solid #293a2e;padding-top:12px}
.stButton>button{background:#26372b;color:#edf5e7;border:1px solid #667d57;border-radius:8px;font-weight:650;font-size:13px;min-height:38px}
.stButton>button:hover{background:#3a4e36;color:#fff;border-color:#94af79}
.stButton>button:disabled{opacity:.6;color:#bfcaba}
@media(max-width:1100px){.summary{grid-template-columns:repeat(3,minmax(0,1fr))}.main-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.main-grid>.panel:first-child{grid-column:span 2}.map iframe,.map-empty{height:270px;min-height:270px}}
@media(max-width:700px){.block-container{padding:1rem .75rem 1.5rem}.hdr{align-items:flex-start;flex-direction:column;padding:16px;gap:14px}.hdr-meta{align-items:flex-start;min-width:0}.time{text-align:left}.brand{gap:10px}.brand-icon{width:43px;height:43px;font-size:24px}.sub{font-size:10px;letter-spacing:.04em}.summary{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.summary .metric:last-child{grid-column:span 2}.metric{padding:12px}.metric-value{font-size:28px}.metric-value.word{font-size:21px}.main-grid,.motion-grid,.footer-grid{grid-template-columns:1fr}.main-grid>.panel:first-child{grid-column:auto}.panel{padding:14px}.alert{padding:14px;gap:10px}.alert.sos{padding:17px 14px}.alert.sos .alert-symbol{height:46px;width:46px;font-size:17px}.alert h2{font-size:19px}.map iframe,.map-empty{height:220px;min-height:220px}.axis{grid-template-columns:17px minmax(0,1fr) 70px;gap:6px}.event{grid-template-columns:9px 67px minmax(0,1fr)}}
</style>
"""


def esc(value):
    return html.escape(str(value), quote=True)


def finite(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def number(value, digits=1, unit=""):
    return "—" if value is None else f"{value:.{digits}f}{unit}"


def local_time(ts=None):
    return datetime.fromtimestamp(ts if ts is not None else time.time(), IST).strftime("%H:%M:%S")


def timestamp_age(value, now):
    stamp = finite(value)
    if stamp is None or stamp <= 0:
        return None
    # Firebase .sv timestamp is milliseconds. Accept seconds for older exports.
    if stamp > 1e11:
        stamp /= 1000
    age = now - stamp
    # A substantially future timestamp is not a reliable freshness signal.
    return None if age < -5 else max(0, age)


def firebase_request(path, method="GET", payload=None):
    """Return (data, error); avoid exposing token/URL in errors."""
    url = FIREBASE_URL + path + ".json"
    if FIREBASE_TOKEN:
        url += "?" + urlencode({"auth": FIREBASE_TOKEN})
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, method=method, headers={
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Cache-Control": "no-cache",
    })
    try:
        with urlopen(req, timeout=REQUEST_TIMEOUT) as res:
            return json.load(res), None
    except HTTPError as err:
        return None, f"Firebase HTTP {err.code}"
    except (URLError, TimeoutError, OSError):
        return None, "Firebase connection unavailable"
    except (ValueError, UnicodeError):
        return None, "Invalid Firebase response"


def auth_info(raw):
    raw = raw if isinstance(raw, dict) else {}
    status = str(raw.get("status", "WAITING_FOR_SCAN")).strip().upper().replace("_", " ")
    sid = str(raw.get("soldier_id", "")).strip()
    session = str(raw.get("session_id", "")).strip()
    authorized = status in {"AUTHORIZED", "ACCESS GRANTED"} and sid in SOLDIER_NAMES
    denied = status in {"DENIED", "ACCESS DENIED", "UNAUTHORIZED"} or (
        status in {"AUTHORIZED", "ACCESS GRANTED"} and sid not in SOLDIER_NAMES
    )
    return {"authorized": authorized, "denied": denied, "soldier": sid, "session": session,
            "status": "AUTHORIZED" if authorized else "ACCESS DENIED" if denied else "WAITING FOR SCAN"}


def distance_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * 6371000 * math.asin(math.sqrt(max(0, min(1, a))))


def derive_view(auth, data, auth_error=None, data_error=None, pending=None,
                last_sos=None, now=None):
    """Pure view model: strict session match, freshness, and valid-value checks."""
    now = time.time() if now is None else now
    a = auth_info(auth)
    d = data if isinstance(data, dict) else {}
    matched = bool(a["authorized"] and a["session"] and
                   str(d.get("session_id", "")) == a["session"] and
                   str(d.get("soldier_id", "")) == a["soldier"] and
                   str(d.get("rfid_status", "")).upper() == "AUTHORIZED")
    age = timestamp_age(d.get("updated_at"), now) if matched else None
    fresh = bool(matched and age is not None and age <= STALE_SECONDS)
    live = bool(not auth_error and not data_error and not pending and fresh)
    # Only show historical SOS if it belongs to the known current session, or
    # authentication is temporarily unavailable. Never present it as live.
    remembered = last_sos if isinstance(last_sos, dict) else None
    stored_sos = bool(matched and d.get("sos_active") is True)
    known_sos = bool(remembered and (auth_error or (
        a["authorized"] and a["session"] == remembered.get("session") and
        a["soldier"] == remembered.get("soldier"))))
    sos = bool(live and stored_sos)
    stale_sos = bool(not sos and not live and (stored_sos or known_sos))
    sos_name = SOLDIER_NAMES.get(a["soldier"] if stored_sos else
                                (remembered or {}).get("soldier", ""), "SOLDIER")
    if auth_error:
        state, headline = "offline", "LINK UNAVAILABLE"
    elif pending:
        state, headline = "reset", "RESET PENDING"
    elif a["denied"]:
        state, headline = "denied", "ACCESS DENIED"
    elif not a["authorized"]:
        state, headline = "waiting", "WAITING FOR SCAN"
    elif not live:
        state, headline = ("stale", "TELEMETRY STALE") if matched else ("sync", "SYNCING SESSION")
        if data_error:
            state, headline = "stale", "TELEMETRY UNAVAILABLE"
    else:
        state, headline = "live", "MONITORING ACTIVE"
    hr = finite(d.get("heart_rate")) if live else None
    temp = finite(d.get("temperature")) if live else None
    hum = finite(d.get("humidity")) if live else None
    if hr is not None and not 30 <= hr <= 220: hr = None
    if temp is not None and not -10 <= temp <= 60: temp = None
    if hum is not None and not 0 <= hum <= 100: hum = None
    lat = finite(d.get("latitude")) if live else None
    lon = finite(d.get("longitude")) if live else None
    gps = bool(live and d.get("gps_available") is True and lat is not None and lon is not None
               and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat != 0 or lon != 0))
    dist = distance_m(ZONE_LATITUDE, ZONE_LONGITUDE, lat, lon) if gps else None
    vals = [finite(d.get(k)) for k in MOTION_FIELDS] if live else [None]*6
    motion = bool(live and d.get("motion_available") is True and all(x is not None for x in vals))
    if not motion: vals = [None]*6
    raw_status = str(d.get("status", "UNKNOWN")).strip().upper().replace("_"," ") if live else headline
    status_map = {
        "NORMAL":"NORMAL", "WARNING":"HEALTH ALERT", "HEALTH ALERT":"HEALTH ALERT",
        "CRITICAL":"CRITICAL", "GEO-FENCE ALERT":"GEO-FENCE ALERT",
        "SENSOR WAITING":"SENSOR WAITING", "UNKNOWN":"STATUS UNKNOWN",
    }
    mission = "SOS EMERGENCY" if sos else status_map.get(raw_status, "STATUS UNKNOWN") if live else headline
    buzzer = str(d.get("buzzer_status", "UNKNOWN")).upper() if live else "—"
    if buzzer not in {"OFF","ALERT ACTIVE","UNKNOWN","—"}: buzzer = "UNKNOWN"
    return {**a, "state":state, "headline":headline, "live":live, "matched":matched,
            "fresh":fresh, "age":age, "hr":hr, "temp":temp, "hum":hum,
            "gps":gps, "lat":lat if gps else None, "lon":lon if gps else None, "distance":dist,
            "motion":motion, "axes":vals, "sos":sos, "stale_sos":stale_sos,
            "sos_name":sos_name, "sos_reported":live and isinstance(d.get("sos_active"), bool),
            "mission":mission, "firmware_status":raw_status, "buzzer":buzzer,
            "auth_error":auth_error, "data_error":data_error, "pending":pending,
            "timestamp":d.get("updated_at") if live else None}


def pill(label, tone="neutral"):
    return f'<span class="pill {tone}"><span class="dot"></span>{esc(label)}</span>'


def metric(label, value, note, unit="", tone="neutral", word=False):
    return (f'<div class="metric {tone}"><div class="label">{esc(label)}</div>'
            f'<div class="metric-value{" word" if word else ""}">{esc(value)}'
            f'{f"<span class=unit>{esc(unit)}</span>" if unit else ""}</div>'
            f'<div class="metric-note">{esc(note)}</div></div>')


def data_row(label, value, tone=""):
    return f'<div class="data-row"><span>{esc(label)}</span><b class="{tone}">{esc(value)}</b></div>'


def panel_head(title, subtitle, status, tone):
    return (f'<div class="panel-head"><div><h2>{esc(title)}</h2>'
            f'<div class="panel-sub">{esc(subtitle)}</div></div>{pill(status,tone)}</div>')


def alert(title, message, style="warn", symbol="!"):
    return (f'<section role="alert" class="alert {style}"><div class="alert-symbol">{esc(symbol)}</div>'
            f'<div><h2>{esc(title)}</h2><p>{esc(message)}</p></div></section>')


def mission_tone(v):
    if v["sos"] or v["mission"] in {"CRITICAL", "ACCESS DENIED"}: return "bad"
    if v["mission"] in {"HEALTH ALERT","GEO-FENCE ALERT","SENSOR WAITING"} or not v["live"]: return "warn"
    return "good" if v["mission"] == "NORMAL" else "neutral"


def render_header(v, now=None):
    now = time.time() if now is None else now
    link = "FIREBASE OFFLINE" if v["auth_error"] else "FIREBASE CONNECTED"
    tone = "bad" if v["auth_error"] else "good"
    clock = datetime.fromtimestamp(now, IST).strftime("%d %b %Y · %H:%M:%S IST")
    out = (
        '<div class="helmet-ui"><header class="hdr"><div class="brand">'
        '<div class="brand-icon" aria-hidden="true">🪖</div><div>'
        '<h1>SMART SOLDIER HELMET</h1><p class="sub">TACTICAL COMMAND DASHBOARD · AI-ENABLED SAFETY PROTOTYPE</p>'
        '</div></div><div class="hdr-meta">'+pill(link,tone)
        +f'<div class="time">{esc(clock)}</div></div></header>'
    )
    if v["sos"]:
        out += alert("SOS EMERGENCY", f'{v["sos_name"]} · Manual emergency request · Buzzer: {v["buzzer"]}. Alert remains latched until session reset or change.', "sos", "SOS")
    elif v["stale_sos"]:
        out += alert("LAST KNOWN SOS — UPDATE NOT CONFIRMED",
                     "A previous SOS was recorded. Live confirmation is unavailable; do not interpret the missing update as an all-clear.", "danger", "SOS")
    elif v["state"] == "denied":
        out += alert("ACCESS DENIED","Unknown or unauthorized RFID card. Soldier telemetry is locked until a registered card is scanned.", "danger", "!")

    elif v["state"] == "offline":
        out += alert("CONNECTION LOST","Unable to read Firebase. Live sensor values are hidden until the connection is restored.")
    elif v["state"] == "reset":
        out += alert("RESET REQUEST IN PROGRESS","Waiting for the ESP32 reset acknowledgement. Previous-session telemetry is hidden.")
    elif v["state"] == "stale":
        out += alert("TELEMETRY UNAVAILABLE","The helmet is not delivering a confirmed fresh update. Check power, Wi-Fi and Firebase.")
    elif v["state"] == "live" and v["mission"] in {"CRITICAL","GEO-FENCE ALERT","HEALTH ALERT"}:
        out += alert(v["mission"], "The ESP32 reported an abnormal condition. Review the live telemetry and the alert status.", "danger" if v["mission"]=="CRITICAL" else "warn")
    return out + "</div>"


def map_panel(v):
    if v["gps"]:
        in_zone = v["distance"] <= ZONE_RADIUS_METERS
        zone_status = "INSIDE SAFE ZONE" if in_zone else "GEO-FENCE ALERT"
        tone = "good" if in_zone else "warn"
        coords = f'{v["lat"]:.6f}, {v["lon"]:.6f}'
        # The prior dashboard uses a Google Maps embed; keep that feature.
        url = "https://maps.google.com/maps?" + urlencode({"q":coords,"z":16,"output":"embed"})
        external = "https://www.google.com/maps/search/?" + urlencode({"api":1,"query":coords})
        area = (f'<div class="map"><iframe title="Live helmet GPS map" src="{esc(url)}" '
                'loading="lazy" referrerpolicy="no-referrer" allowfullscreen></iframe></div>'
                f'<div class="zone">{pill(zone_status,tone)}<a class="map-link" href="{esc(external)}" target="_blank" rel="noopener noreferrer">Open map ↗</a></div>'
                +data_row("Helmet coordinates",coords)+data_row("Distance from centre",number(v["distance"],0," m"),tone))
        status = "GPS FIX"
    else:
        tone = "warn" if v["authorized"] and v["live"] else "neutral"
        status = "NO FIX" if v["live"] else "LOCKED" if not v["authorized"] else "WAITING"
        message = "Waiting for fresh satellite coordinates." if v["live"] else "Map unlocks after authentication and fresh telemetry."
        area = (f'<div class="map map-empty"><div><div class="target">⌖</div><strong>{esc(status)}</strong><small>{esc(message)}</small></div></div>'
                +data_row("Helmet coordinates","—")+data_row("Distance from centre","—"))
    return ('<section class="panel">'+panel_head("GPS & geofencing","Location from helmet GPS",status,tone)
            +area+data_row("Safe-zone radius",number(ZONE_RADIUS_METERS,0," m"))
            +data_row("Safe-zone centre",f"{ZONE_LATITUDE:.6f}, {ZONE_LONGITUDE:.6f}")+"</section>")


def health_panel(v):
    label = v["mission"] if v["live"] else "WAITING FOR TELEMETRY"
    if v["sos"]: label = "SOS ACTIVE"
    tone = mission_tone(v)
    return ('<section class="panel">'+panel_head("Health monitoring","Live readings from ESP32",label,tone)
            +data_row("Heart rate",number(v["hr"],0," BPM"))
            +data_row("Air temperature",number(v["temp"],1," °C"))
            +data_row("Humidity",number(v["hum"],1," %"))
            +data_row("Firmware status",v["firmware_status"] if v["live"] else "—",tone)
            +data_row("Buzzer",v["buzzer"],"warn" if v["buzzer"]=="ALERT ACTIVE" else "")
            +'<div class="ai-card"><strong>AI health prediction</strong><p>Not connected. The displayed alerts use the existing ESP32 logic, not an AI diagnosis.</p></div>'
            +'</section>')


def security_panel(v):
    if v["auth_error"]:
        status, tone, name, msg = "LINK OFFLINE","neutral","AUTHENTICATION UNKNOWN","Cannot confirm the current RFID session."
    elif v["pending"]:
        status,tone,name,msg = "RESET PENDING","warn","WAITING FOR ESP32","Monitoring is locked until the reset handshake completes."
    elif v["authorized"]:
        status,tone,name,msg = "AUTHORIZED","good",SOLDIER_NAMES[v["soldier"]],"Registered RFID session. " + ("Live sensor upload confirmed." if v["live"] else "Waiting for matching fresh sensor data.")
    elif v["denied"]:
        status,tone,name,msg = "REJECTED","bad","ACCESS DENIED","Sensor monitoring is locked."
    else:
        status,tone,name,msg = "SCAN REQUIRED","warn","WAITING FOR SCAN","Present an authorized RFID card."
    sos_state = "EMERGENCY ACTIVE" if v["sos"] else "LAST KNOWN ALERT" if v["stale_sos"] else "STANDBY" if v["sos_reported"] else "NOT CONFIRMED"
    helmet = "LIVE" if v["live"] else "NOT CONFIRMED"
    return ('<section class="panel">'+panel_head("RFID & security","Authentication and alert state",status,tone)
            +f'<div class="hero-state {tone}"><div class="big">{esc(name)}</div><div class="note">{esc(msg)}</div></div>'
            +data_row("Soldier ID",v["soldier"] if v["authorized"] and not v["auth_error"] and not v["pending"] else "—")
            +data_row("Helmet telemetry",helmet,"good" if v["live"] else "warn")
            +data_row("SOS button",sos_state,"bad" if v["sos"] or v["stale_sos"] else "good" if v["sos_reported"] else "")
            +data_row("RFID status",status,tone)
            +'</section>')


def axis_bar(axis, value, full_scale, digits, color):
    # Display signed magnitude relative to the actual configured sensor range.
    if value is None:
        fill = ""
    else:
        w = min(50, 50*abs(value)/full_scale)
        left = 50 if value >= 0 else 50-w
        fill = f'<div class="axis-fill" style="left:{left:.3f}%;width:{w:.3f}%;background:{color}"></div>'
    return (f'<div class="axis"><span class="axis-label">{axis}</span><div class="axis-track">{fill}</div>'
            f'<span class="axis-value">{esc(number(value,digits))}</span></div>')


def motion_panel(v):
    vals = v["axes"]
    accel_norm = math.hypot(*vals[:3]) if v["motion"] else None
    gyro_norm = math.hypot(*vals[3:]) if v["motion"] else None
    ac = "".join(axis_bar(a,val,2,3,c) for a,val,c in zip("XYZ",vals[:3],("#aacd83","#79b9a7","#8dbae2")))
    gy = "".join(axis_bar(a,val,250,2,c) for a,val,c in zip("XYZ",vals[3:],("#aacd83","#79b9a7","#8dbae2")))
    return ('<section class="panel" style="margin-top:12px">'
            +panel_head("Motion telemetry · MPU6500","6-axis inertial sensor","LIVE DATA" if v["motion"] else "AWAITING DATA","good" if v["motion"] else "neutral")
            +'<div class="motion-grid"><section class="motion-panel"><h3>Acceleration (g)</h3>'+ac
            +f'<div class="motion-meta"><span>Range: ±2 g</span><b>Magnitude: {esc(number(accel_norm,3," g"))}</b></div></section>'
            +'<section class="motion-panel"><h3>Angular velocity (°/s)</h3>'+gy
            +f'<div class="motion-meta"><span>Range: ±250°/s</span><b>Magnitude: {esc(number(gyro_norm,2," °/s"))}</b></div></section></div>'
            +'<p class="motion-bottom">Measured motion only. Automatic fall or impact detection has not been enabled.</p></section>')


def render_content(v, events):
    if v["authorized"] and not v["auth_error"] and not v["pending"]:
        name = SOLDIER_NAMES[v["soldier"]]
        name_note = v["soldier"]+" · RFID authorized"
    else:
        name = "NOT ASSIGNED"
        name_note = v["headline"]
    age = "—" if v["age"] is None or not v["matched"] else f'{v["age"]:.0f} s'
    summary = (
        metric("Soldier name",name,name_note,word=True,tone="good" if v["authorized"] and not v["auth_error"] and not v["pending"] else "neutral")
        +metric("Heart rate",number(v["hr"],0),"Live pulse sensor" if v["hr"] is not None else "Waiting for reading","BPM")
        +metric("Air temperature",number(v["temp"],1),"DHT11 ambient air","°C")
        +metric("Humidity",number(v["hum"],1),"DHT11 relative humidity","%")
        +metric("Mission status",v["mission"],"Manual SOS" if v["sos"] else "Firmware status" if v["live"] else "No confirmed live status",tone=mission_tone(v),word=True)
    )
    event_rows = "".join(
        f'<div class="event"><span class="event-dot {esc(e["tone"])}"></span><time class="event-time">{esc(e["time"])}</time><div class="event-text">{esc(e["text"])}</div></div>'
        for e in events[:6]
    ) or '<div class="panel-sub">No events recorded in this dashboard session.</div>'
    connection = 'Unavailable' if v["auth_error"] else 'Connected'
    return ('<div class="helmet-ui"><h2 class="section">System overview</h2><div class="summary">'+summary+'</div>'
            '<div class="main-grid">'+map_panel(v)+health_panel(v)+security_panel(v)+'</div>'
            +motion_panel(v)
            +'<div class="footer-grid"><section class="panel">'+panel_head("System event log","Recent state changes","THIS SESSION","neutral")+event_rows+'</section>'
            +'<section class="panel">'+panel_head("Data link","Firebase & device availability","LIVE" if v["live"] else "NOT LIVE","good" if v["live"] else "warn")
            +data_row("Firebase read",connection,"good" if not v["auth_error"] else "bad")
            +data_row("Telemetry age",age,"good" if v["live"] else "warn")
            +data_row("Polling interval",f"{REFRESH_SECONDS} seconds")
            +data_row("Heartbeat","FRESH" if v["live"] else "NOT CONFIRMED","good" if v["live"] else "warn")
            +data_row("Motion sensor","AVAILABLE" if v["motion"] else "NOT AVAILABLE")
            +'</section></div><footer class="footer"><span>Smart Soldier Helmet · Academic engineering prototype</span>'
            '<span>Live Firebase telemetry · No simulated readings</span></footer></div>')


def record_events(v, memory, now):
    events = memory.setdefault("events", [])
    soldier = v["soldier"] if v["authorized"] and not v["auth_error"] else ""
    def add(msg, tone="neutral"):
        events.insert(0, {"time":local_time(now),"text":msg,"tone":tone})
    old = memory.get("last_view", {})
    if v["state"] != old.get("state") or soldier != old.get("soldier") or v["session"] != old.get("session"):
        label = SOLDIER_NAMES.get(soldier,"")
        add(f'{v["headline"]}' + (f" · {label}" if label else ""), "bad" if v["state"] in {"denied","offline"} else "warn" if not v["live"] else "good")
    if v["sos"] and not old.get("sos"):
        add("SOS emergency activated · "+v["sos_name"],"bad")
    elif v["stale_sos"] and not old.get("stale_sos"):
        add("Last known SOS is not confirmed by live telemetry","warn")
    elif not v["sos"] and not v["stale_sos"] and (old.get("sos") or old.get("stale_sos")):
        if v["live"] and v["sos_reported"]:
            add("SOS no longer active in the current confirmed session","good")
        else:
            add("Previous SOS session ended; current emergency state not confirmed","warn")
    if v["live"]:
        for key,msg in (("gps","GPS fix"),("motion","Motion telemetry")):
            if old.get(key) != v[key]:
                add(msg+(" available" if v[key] else " unavailable"),"good" if v[key] else "warn")
        if v["mission"] != old.get("mission") and not v["sos"]:
            add("Mission status · "+v["mission"],mission_tone(v))
    memory["last_view"] = {k:v[k] for k in ("state","session","sos","stale_sos","gps","motion","mission")}
    memory["last_view"]["soldier"] = soldier
    del events[25:]


def reset_payload(request_id):
    return {"command":"RESET_TO_WAITING","request_id":request_id,"updated_at":{".sv":"timestamp"}}


def reset_finished(pending, ack, auth):
    if not isinstance(ack, dict) or not pending:
        return False
    a = auth_info(auth)
    if not isinstance(auth, dict):
        return False
    return (ack.get("request_id") == pending["id"] and ack.get("status") == "RESET_DONE"
            and (not a["authorized"] or a["session"] != pending.get("session")))


def fresh_scan_gate(memory, auth, auth_error):
    """Require a new RFID session after opening/reloading this dashboard.

    Capture the first successful RFID read as a baseline. The backend may
    retain an old authorization, denied state or latched SOS; never show
    that existing session as a new session. Do not reset the helmet here:
    opening a browser must not clear an active emergency or another viewer's
    session. The operator-confirmed reset handshake remains available.
    """
    if memory.get("fresh_scan_unlocked", False):
        return auth, False
    waiting = {"status": "WAITING_FOR_SCAN", "soldier_id": "", "session_id": ""}
    if auth_error:
        return waiting, True
    current = auth_info(auth)
    if "fresh_scan_baseline" not in memory:
        memory["fresh_scan_baseline"] = current["session"]
        return waiting, True
    # The ESP32 creates a distinct session_id on every scan and reset.
    # Without a nonempty new ID, do not guess from a persisted status.
    if current["session"] and current["session"] != memory["fresh_scan_baseline"]:
        memory["fresh_scan_unlocked"] = True
        return auth, False
    return waiting, True


def sync_denied_overlay(v, memory, now):
    """Stage a one-shot visual notification using session state only.

    A fragment must not write into a placeholder owned by the full app
    on Streamlit versions that enforce layout-context ownership. Return
    True only on an animation transition; the caller requests a supported
    full-app rerun to render or dismiss the overlay at the root level.
    """
    if v["state"] == "denied":
        key = v["session"] or "denied"
        if memory.get("denied_key") != key:
            memory["denied_key"] = key
            memory["denied_overlay_pending"] = True
            memory["denied_until"] = 0.0
            return True
    elif not v["auth_error"] and memory.get("denied_key") is not None:
        visible = bool(memory.get("denied_overlay_pending")) or now < memory.get("denied_until", 0)
        memory["denied_key"] = None
        memory["denied_overlay_pending"] = False
        memory["denied_until"] = 0.0
        # If the animation has faded already, no full-app redraw is needed.
        return visible
    return False


def take_denied_overlay(memory, now):
    """Called only at the root of the full app, never inside its fragment."""
    if not memory.pop("denied_overlay_pending", False):
        return ""
    memory["denied_until"] = now + 3.0
    return (
        '<div class="denied-overlay" aria-hidden="true">'
        '<div class="denied-overlay-inner"><strong>ACCESS DENIED</strong>'
        '<span>UNAUTHORIZED RFID CARD</span></div></div>'
    )


def run_dashboard():
    st.set_page_config(page_title="Smart Soldier Helmet", page_icon="🪖", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)
    if "helmet_memory" not in st.session_state:
        st.session_state.helmet_memory = {"events": [], "pending": None, "last_sos": None, "confirm": False, "reset_error": None}
    memory = st.session_state.helmet_memory
    # Render the one-shot overlay only during a full-app execution.
    # The polling fragment never writes to this layout context.
    overlay_html = take_denied_overlay(memory, time.time())
    if overlay_html:
        st.markdown(overlay_html, unsafe_allow_html=True)

    @st.fragment(run_every=REFRESH_SECONDS)
    def live_dashboard():
        now = time.time()
        auth, auth_error = firebase_request("/RFID_Status/current")
        a = auth_info(auth)
        # If RFID is read successfully, never retain an older soldier's SOS.
        if not auth_error:
            previous = memory.get("last_sos")
            if previous and (not a["authorized"] or a["session"] != previous["session"] or a["soldier"] != previous["soldier"]):
                memory["last_sos"] = None
        pending = memory.get("pending")
        if pending:
            ack, ack_error = firebase_request(RESET_ACK_PATH)
            if not auth_error and not ack_error and reset_finished(pending, ack, auth):
                memory["pending"] = pending = None
                memory["last_sos"] = None
                memory["reset_error"] = None
                memory["events"].insert(0,{"time":local_time(now),"text":"ESP32 acknowledged session reset","tone":"good"})

        # New browser session: mask the persisted RFID state until a new
        # physical scan or a reset creates a different firmware session ID.
        # Run this on fragment refreshes without resetting the captured baseline.
        view_auth, startup_locked = fresh_scan_gate(memory, auth, auth_error)
        view_a = auth_info(view_auth)
        data, data_error = None, None
        # Do not even fetch an old soldier record when the fresh-scan gate is locked.
        if not auth_error and view_a["authorized"] and not pending and not startup_locked:
            data, data_error = firebase_request("/"+view_a["soldier"])
        now = time.time()
        v = derive_view(view_auth,data,auth_error,data_error,pending,memory.get("last_sos"),now)
        if v["live"] and v["sos_reported"]:
            memory["last_sos"] = {"session":v["session"],"soldier":v["soldier"]} if v["sos"] else None
        # Normal telemetry refreshes remain fragment-only. A new denial
        # event schedules exactly one full-app rerun to render the overlay.
        overlay_changed = sync_denied_overlay(v, memory, now)
        record_events(v,memory,now)
        if overlay_changed:
            st.rerun()  # Supported full-app rerun, not a cross-layout write.

        st.markdown(render_header(v,now),unsafe_allow_html=True)
        # Two-step reset avoids accidental acknowledgement of an SOS.
        detail, controls = st.columns([3,2], gap="small")
        with detail:
            if pending:
                elapsed = time.time()-pending["sent_at"]
                st.caption("Reset pending · "+("No acknowledgement yet. Retry if the helmet is online." if elapsed>RESET_TIMEOUT else "Waiting for ESP32 acknowledgement."))
            else:
                st.caption("Live refresh every 2 seconds · " + (
                    "Scan your RFID card to start a new session." if startup_locked
                    else "Session matched" if v["live"] else "Waiting for confirmed telemetry"))
            if memory.get("reset_error"): st.warning(memory["reset_error"])
        with controls:
            if pending:
                if time.time()-pending["sent_at"] > RESET_TIMEOUT:
                    if st.button("Retry reset request",key="helmet_retry",use_container_width=True,disabled=bool(auth_error)):
                        _, error = firebase_request(RESET_REQUEST_PATH,"PUT",reset_payload(pending["id"]))
                        pending["sent_at"] = time.time()
                        memory["reset_error"] = error
                        st.rerun(scope="fragment")
                else:
                    st.button("Awaiting reset acknowledgement…",key="helmet_pending",disabled=True,use_container_width=True)
            elif memory.get("confirm"):
                st.caption("Reset ends the current RFID session and clears its latched SOS.")
                yes,no = st.columns(2)
                if yes.button("Confirm reset",key="helmet_confirm",use_container_width=True,disabled=bool(auth_error)):
                    rid = uuid.uuid4().hex
                    # Treat timeouts as uncertain: wait for ACK instead of assuming failure.
                    _, error = firebase_request(RESET_REQUEST_PATH,"PUT",reset_payload(rid))
                    memory["pending"] = {"id":rid,"session":a["session"],"sent_at":time.time()}
                    memory["reset_error"] = ("Reset delivery not confirmed: "+error) if error else None
                    memory["confirm"] = False
                    st.rerun(scope="fragment")
                if no.button("Cancel",key="helmet_cancel",use_container_width=True):
                    memory["confirm"] = False
                    st.rerun(scope="fragment")
            elif st.button("Reset / scan again",key="helmet_reset",disabled=bool(auth_error),use_container_width=True):
                memory["confirm"] = True
                st.rerun(scope="fragment")
        st.markdown(render_content(v,memory["events"]),unsafe_allow_html=True)

    live_dashboard()


if __name__ == "__main__":
    run_dashboard()
