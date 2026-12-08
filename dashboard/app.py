"""Smart Soldier Helmet — classroom prototype, not a medical or safety-certified device."""
import html
import math
import os
import random
import uuid
from datetime import datetime, timezone
from collections import deque

import requests

FIREBASE_URL = os.getenv('HELMET_FIREBASE_URL', 'https://smart-soldier-helmet-default-rtdb.firebaseio.com').rstrip('/')
SOLDIERS = {'Soldier_001': 'SOLDIER 1', 'Soldier_002': 'SOLDIER 2'}
REFRESH_SECONDS = 1
STALE_SECONDS = 15
RESET_TIMEOUT = 20
# Provisional demo centre. Verify and change the same values in the ESP32 sketch.
ZONE_LATITUDE = 11.289656
ZONE_LONGITUDE = 78.235959
ZONE_RADIUS_METERS = 300
HR_WARNING, HR_CRITICAL = 100, 120
TEMP_WARNING, TEMP_CRITICAL = 35, 40
CONFIRM_READINGS = 2
RESET_REQUEST = '/System_Control/reset_request'
RESET_ACK = '/System_Control/reset_ack'


def number(x):
    if isinstance(x, bool):
        return None
    try:
        x = float(x)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError, OverflowError):
        return None


def ranged(x, low, high):
    x = number(x)
    return x if x is not None and low <= x <= high else None


def timestamp(x):
    if x is None or isinstance(x, bool):
        return None
    try:
        numeric = number(x)
        if numeric is not None:
            return datetime.fromtimestamp(numeric / 1000 if numeric > 10**10 else numeric, timezone.utc)
        dt = datetime.fromisoformat(str(x).replace('Z', '+00:00'))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def age_seconds(x, now=None):
    dt = timestamp(x)
    if dt is None:
        return None
    delta = ((now or datetime.now(timezone.utc)) - dt).total_seconds()
    return delta if delta >= -5 else None


def distance_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(math.sqrt(max(0, min(1, a))))


def gps_data(data):
    lat, lon = ranged(data.get('latitude'), -90, 90), ranged(data.get('longitude'), -180, 180)
    if str(data.get('gps_available', False)).lower() not in ('true', '1', 'yes') or lat is None or lon is None or (lat, lon) == (0, 0):
        return None
    return lat, lon, distance_m(ZONE_LATITUDE, ZONE_LONGITUDE, lat, lon)


def auth_state(data):
    data = data if isinstance(data, dict) else {}
    status = str(data.get('status', '')).strip().upper()
    sid = str(data.get('soldier_id', '')).strip()
    if status in ('DENIED', 'UNAUTHORIZED', 'ACCESS DENIED'):
        return 'DENIED', None, None
    if status in ('AUTHORIZED', 'ACCESS GRANTED'):
        if sid not in SOLDIERS:
            return 'DENIED', None, None
        return 'AUTHORIZED', sid, data.get('session_id')
    return 'WAITING', None, None


def telemetry_state(auth, data, now=None):
    state, sid, session = auth_state(auth)
    if state != 'AUTHORIZED' or not isinstance(data, dict) or not data:
        return 'WAITING', None
    if data.get('soldier_id') not in (None, sid):
        return 'MISMATCH', None
    if str(data.get('rfid_status', 'AUTHORIZED')).upper() not in ('AUTHORIZED', 'ACCESS GRANTED'):
        return 'MISMATCH', None
    if session is not None and data.get('session_id') != session:
        return 'MISMATCH', None
    stamp = data.get('updated_at', data.get('timestamp'))
    age = age_seconds(stamp, now)
    if stamp is not None and age is None:
        return 'STALE', None
    if age is not None and age > STALE_SECONDS:
        return 'STALE', age
    if not session or age is None:
        return 'UNVERIFIED', age
    return 'FRESH', age


def raw_health(hr, temp):
    def level(v, warning, critical, inclusive=False):
        if v is None: return 0
        if v > critical or (inclusive and v == critical): return 2
        return 1 if v >= warning else 0
    return level(hr, HR_WARNING, HR_CRITICAL), level(temp, TEMP_WARNING, TEMP_CRITICAL, True)


def health_update(tracker, sample, hr, temp, verified):
    """Two distinct uploaded samples; polling the same timestamp never confirms an alert."""
    levels = raw_health(hr, temp)
    if not verified or sample is None:
        tracker.clear()
        return max(levels), False, levels
    if tracker.get('sample') != sample:
        if tracker.get('sample') is not None and sample <= tracker['sample']:
            tracker.clear()
        prev = tracker.get('counts', ((0,0),(0,0)))
        tracker['counts'] = tuple((prev[i][0]+1 if v >= 1 else 0, prev[i][1]+1 if v >= 2 else 0) for i,v in enumerate(levels))
        tracker['sample'] = sample
    confirmed = max((2 if c[1] >= CONFIRM_READINGS else 1 if c[0] >= CONFIRM_READINGS else 0) for c in tracker['counts'])
    return max(confirmed, max(levels)), confirmed >= max(levels) and max(levels) > 0, levels


class PrototypeAnomalyModel:
    """Fitted diagonal Gaussian model. Synthetic baseline only; no clinical interpretation."""
    def __init__(self):
        rng = random.Random(42)
        rows = [(rng.gauss(82, 10), rng.gauss(29, 3), rng.gauss(55, 12)) for _ in range(500)]
        self.mean = tuple(sum(row[i] for row in rows)/len(rows) for i in range(3))
        self.sd = tuple(math.sqrt(sum((row[i]-self.mean[i])**2 for row in rows)/(len(rows)-1)) for i in range(3))
    def score(self, hr, temp, humidity):
        if any(v is None for v in (hr, temp, humidity)): return None
        d = math.sqrt(sum(((v-m)/s)**2 for v,m,s in zip((hr,temp,humidity), self.mean, self.sd)))
        return min(100, round(d/6*100))


MODEL = PrototypeAnomalyModel()


class Firebase:
    def __init__(self, token=''):
        self.session = requests.Session()
        self.token = token
    def request(self, method, path, payload=None):
        try:
            response = self.session.request(method, FIREBASE_URL + path + '.json', json=payload,
                                            params={'auth': self.token} if self.token else None,
                                            timeout=(1.5, 2.5))
            if not response.ok:
                return None, f'Firebase HTTP {response.status_code}'
            return response.json(), None
        except (requests.RequestException, ValueError):
            return None, 'Firebase network or response error'
    def get(self, path): return self.request('GET', path)
    def put(self, path, payload): return self.request('PUT', path, payload)


def reset_matches(ack, request_id):
    return isinstance(ack, dict) and ack.get('request_id') == request_id and str(ack.get('status','')).upper() in ('RESET_DONE','COMPLETED','SUCCESS')


CSS = '''
<style>
.stApp,[data-testid="stAppViewContainer"] {background: #0b120d; color:#e7ede0;}
.block-container {max-width:1550px;padding:1.2rem 1.4rem 1rem;}
[data-testid="stHeader"] {background:#0b120d;}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stVerticalBlock"] > [data-testid="stVerticalBlockBorderWrapper"] {border-color:#415338;border-radius:12px;}
[data-testid="stMarkdownContainer"] p, [data-testid="stCaptionContainer"] p {overflow-wrap:anywhere;}
.helmet-head{padding:18px 20px;background:linear-gradient(110deg,#263a23,#131f17);border:1px solid #536746;border-left:5px solid #b9d379;border-radius:12px;margin-bottom:9px;}
.helmet-head h1{font-size:clamp(22px,3vw,36px);margin:0;color:#e9f5d6;letter-spacing:.025em;line-height:1.2;}
.helmet-head p{margin:5px 0 0;color:#bbcbaa;font-size:13px;letter-spacing:.07em;}
.h-card{min-height:100px;box-sizing:border-box;padding:12px 14px;background:#17251b;border:1px solid #41583b;border-radius:10px;}
.h-label{font-size:12px;font-weight:700;color:#b8cba9;letter-spacing:.06em;}
.h-value{font-size:clamp(20px,2.1vw,32px);font-weight:800;color:#f1f6e9;line-height:1.18;margin:5px 0;overflow-wrap:anywhere;}
.h-note{font-size:12px;color:#aebba8;}
.h-banner{border-radius:9px;padding:13px 15px;border:1px solid var(--c);border-left:5px solid var(--c);background:var(--b);margin:4px 0 10px;overflow-wrap:anywhere;}
.h-banner strong{font-size:clamp(18px,2vw,26px);color:var(--c);display:block;line-height:1.2;}
.h-banner span{display:block;margin-top:5px;color:#eef1e8;font-size:13px;}
.h-row{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-bottom:1px solid #435141;align-items:baseline;}
.h-row span{font-size:12px;color:#b7c7b0;}.h-row b{font-size:15px;color:#eef4e7;text-align:right;overflow-wrap:anywhere;}
.h-title{font-size:16px;color:#d2e4ae;font-weight:800;letter-spacing:.04em;margin:0 0 10px;}
.h-footer{font-size:11px;color:#a4b59c;text-align:center;padding:8px;}
iframe{border-radius:8px;}
</style>'''


def main():
    import streamlit as st
    import streamlit.components.v1 as components
    st.set_page_config(page_title='Smart Soldier Helmet', page_icon='🪖', layout='wide', initial_sidebar_state='collapsed')
    st.markdown(CSS, unsafe_allow_html=True)
    ss = st.session_state
    e = lambda value: html.escape(str(value))
    def banner(kind, heading, detail):
        color, bg = {'ok':('#b4df90','#19331e'),'warn':('#f3cd77','#372e17'),'bad':('#ff9696','#3b191c'),'wait':('#b7cbd7','#1c2930')}[kind]
        st.markdown(f'<div class="h-banner" style="--c:{color};--b:{bg}"><strong>{e(heading)}</strong><span>{e(detail)}</span></div>',unsafe_allow_html=True)
    def card(label, value, note):
        st.markdown(f'<div class="h-card"><div class="h-label">{e(label)}</div><div class="h-value">{e(value)}</div><div class="h-note">{e(note)}</div></div>', unsafe_allow_html=True)
    def rows(values):
        st.markdown(''.join(f'<div class="h-row"><span>{e(k)}</span><b>{e(v)}</b></div>' for k,v in values), unsafe_allow_html=True)
    def panel(title):
        st.markdown(f'<div class="h-title">{e(title)}</div>', unsafe_allow_html=True)
    def event(label, detail):
        key = (label, detail)
        if ss.get('last_event') != key:
            ss.events.appendleft((datetime.now().strftime('%H:%M:%S'), label, detail))
            ss.last_event = key
    def reset():
        rid = uuid.uuid4().hex
        ss.reset_id = rid
        ss.reset_started = datetime.now(timezone.utc)
        ss.reset_error = ss.fb.put(RESET_REQUEST, {'command':'RESET_TO_WAITING','request_id':rid,'requested_at':ss.reset_started.isoformat()})[1]
        ss.reset_pending = True
        ss.health_tracker = {}
        ss.auth_key = None
        event('RESET REQUESTED', 'Waiting for ESP32 acknowledgement')
    if 'fb' not in ss:
        token = os.getenv('HELMET_FIREBASE_TOKEN','')
        try: token = st.secrets.get('HELMET_FIREBASE_TOKEN', token)
        except (FileNotFoundError, KeyError): pass
        ss.fb = Firebase(token)
        ss.events = deque(maxlen=40)
        ss.health_tracker = {}
        ss.auth_key = None
        ss.reset_pending = False
        reset()
    st.markdown('<div class="helmet-head"><h1>🪖 SMART SOLDIER HELMET</h1><p>AI-ENABLED FIELD SAFETY · LIVE HELMET MONITORING · PROTOTYPE</p></div>', unsafe_allow_html=True)
    with st.sidebar:
        st.subheader('Helmet settings')
        st.caption('One helmet per active RFID session. Opening a new dashboard session requests a reset.')
        st.code(f'{ZONE_LATITUDE:.6f}, {ZONE_LONGITUDE:.6f}\nRadius: {ZONE_RADIUS_METERS} m')
        st.warning('Provisional demo zone. Verify its centre in both dashboard and ESP32 code.')
        st.button('Reset / request new scan', on_click=reset, use_container_width=True)
        show_map = st.checkbox('Show embedded Google Maps', value=True)
        st.caption('Dashboard polls Firebase every second when responsive. Actual sensor updates depend on ESP32 and network.')
        st.caption('AI model uses synthetic reference readings, not patient data. No medical diagnosis.')

    @st.fragment(run_every=f'{REFRESH_SECONDS}s')
    def live():
        now = datetime.now(timezone.utc)
        auth, data = {}, {}
        auth_status, sid, session = 'WAITING', None, None
        link = 'CONNECTED'
        freshness, age = 'WAITING', None
        detail = 'Scan an authorized RFID card.'
        if ss.reset_pending:
            ack, err = ss.fb.get(RESET_ACK)
            if reset_matches(ack, ss.reset_id):
                ss.reset_pending = False
                ss.reset_error = None
                event('RESET COMPLETE', 'Ready for RFID scan')
            else:
                elapsed = (now-ss.reset_started).total_seconds()
                detail = ss.reset_error or err or ('Reset not acknowledged. Check ESP32, then retry.' if elapsed > RESET_TIMEOUT else 'Waiting for matching ESP32 reset acknowledgement.')
                link = 'ERROR' if err or ss.reset_error else 'CONNECTED'
                banner('bad' if elapsed > RESET_TIMEOUT or ss.reset_error else 'wait','RESET REQUIRED' if elapsed > RESET_TIMEOUT else 'STARTING HELMET',detail)
                if elapsed > RESET_TIMEOUT or ss.reset_error:
                    st.button('Retry reset', on_click=reset, key='retry_reset')
                for c, (name, note) in zip(st.columns(4), [('SOLDIER','RFID locked'),('HEART RATE','Awaiting scan'),('AIR TEMP','Awaiting scan'),('STATUS','Reset pending')]):
                    with c: card(name,'—',note)
                return
        auth, err = ss.fb.get('/RFID_Status/current')
        if err:
            link, auth_status, detail = 'ERROR', 'OFFLINE', err
        else:
            auth_status, sid, session = auth_state(auth)
            if auth_status == 'AUTHORIZED':
                data, err = ss.fb.get('/'+sid)
                if err:
                    link, freshness, detail = 'ERROR','OFFLINE',err
                else:
                    # Recheck authentication after telemetry read to reject a scan/reset race.
                    second, err = ss.fb.get('/RFID_Status/current')
                    if err:
                        link, freshness, detail = 'ERROR','OFFLINE',err
                        auth_status, sid, session = 'OFFLINE',None,None
                    elif auth_state(second) != (auth_status,sid,session):
                        auth_status,sid,session = auth_state(second)
                        data = {}
                        detail = 'RFID session changed; waiting for matching telemetry.'
                    else:
                        freshness, age = telemetry_state(auth,data,now)
        key = (auth_status,sid,session)
        if ss.auth_key != key:
            ss.health_tracker = {}
            ss.auth_key = key
            event('RFID '+auth_status, SOLDIERS.get(sid,'Monitoring locked') if sid else 'Monitoring locked')
        usable = auth_status == 'AUTHORIZED' and freshness in ('FRESH','UNVERIFIED') and link == 'CONNECTED'
        if not usable:
            data = {}
            ss.health_tracker = {}
        hr = ranged(data.get('heart_rate'),30,220)
        temp = ranged(data.get('temperature'),-10,60)
        hum = ranged(data.get('humidity'),0,100)
        gps = gps_data(data)
        stamp = timestamp(data.get('updated_at',data.get('timestamp')))
        level, confirmed, levels = health_update(ss.health_tracker,stamp,hr,temp,freshness=='FRESH') if usable else (0,False,(0,0))
        fence = 'OUTSIDE' if gps and gps[2]>ZONE_RADIUS_METERS else 'INSIDE' if gps else 'NO FIX'
        anomaly = MODEL.score(hr,temp,hum) if usable else None
        if auth_status == 'DENIED': summary, kind, detail = 'ACCESS DENIED','bad','Unknown RFID card. Sensor information is locked.'
        elif link == 'ERROR': summary,kind,detail = 'CONNECTION ISSUE','bad',detail
        elif auth_status != 'AUTHORIZED': summary,kind,detail = 'WAITING FOR RFID','wait','Scan Soldier 1 or Soldier 2 RFID card.'
        elif not usable: summary,kind,detail = 'WAITING FOR FRESH DATA','warn',f'Telemetry state: {freshness}. Old or mismatched values are hidden.'
        elif level == 2: summary,kind,detail = 'CRITICAL READING','bad','Prototype threshold crossed · '+('confirmed' if confirmed else 'confirmation pending / unavailable')
        elif fence == 'OUTSIDE': summary,kind,detail = 'GEO-FENCE ALERT','bad',f'Outside configured demo zone by {gps[2]-ZONE_RADIUS_METERS:.0f} m.'
        elif level == 1: summary,kind,detail = 'HEALTH WARNING','warn','Prototype threshold crossed · '+('confirmed' if confirmed else 'confirmation pending / unavailable')
        elif freshness == 'UNVERIFIED' or any(v is None for v in (hr,temp,hum,gps)): summary,kind,detail = 'MONITORING INCOMPLETE','warn','Waiting for all valid readings or verified sensor timestamps.'
        else: summary,kind,detail = 'NORMAL','ok','All monitored readings available; no configured threshold or zone alert.'
        banner(kind,summary,detail)
        if usable and level and fence == 'OUTSIDE': banner('bad','GEO-FENCE ALERT', 'Location is outside the configured demo zone; health alert also present.')
        event(summary, SOLDIERS.get(sid,'System') + ' · '+freshness)
        for c, item in zip(st.columns(4,gap='small'),[
            ('SOLDIER',SOLDIERS.get(sid,'—'),auth_status),('HEART RATE',f'{hr:.0f} BPM' if hr is not None else '—','Pulse sensor'),('AIR TEMPERATURE',f'{temp:.1f} °C' if temp is not None else '—','DHT11 · ambient'),('HUMIDITY',f'{hum:.1f}%' if hum is not None else '—','DHT11 · environment')]):
            with c: card(*item)
        left, middle, right = st.columns([1.1,1,1],gap='small')
        with left:
            with st.container(border=True):
                panel('📍 GPS & GEO-FENCING')
                if gps:
                    lat,lon,dist = gps
                    banner('bad' if fence=='OUTSIDE' else 'ok','OUTSIDE SAFE ZONE' if fence=='OUTSIDE' else 'INSIDE SAFE ZONE',f'{dist:,.0f} m from configured centre')
                    rows([('Latitude',f'{lat:.6f}'),('Longitude',f'{lon:.6f}'),('Zone radius',f'{ZONE_RADIUS_METERS} m')])
                    if show_map: components.iframe(f'https://maps.google.com/maps?q={lat:.4f},{lon:.4f}&z=16&output=embed',height=215,scrolling=False)
                    st.markdown(f'[Open exact GPS location in Google Maps](https://www.google.com/maps?q={lat:.6f},{lon:.6f})')
                else: banner('wait','GPS NOT AVAILABLE' if auth_status=='AUTHORIZED' else 'LOCATION LOCKED','Waiting for a valid helmet GPS fix.' if auth_status=='AUTHORIZED' else 'Authenticate before viewing location.')
        with middle:
            with st.container(border=True):
                panel('❤️ HEALTH & AI ANALYSIS')
                if usable:
                    if level:
                        reasons = ', '.join(name for name,v in zip(('Heart rate','Ambient heat'),levels) if v)
                        banner('bad' if level==2 else 'warn','CRITICAL' if level==2 else 'WARNING',reasons+' · '+('two distinct samples confirmed' if confirmed else 'not yet confirmed'))
                    elif hr is None or temp is None: banner('wait','SENSOR WAITING','A valid pulse or air-temperature reading is missing.')
                    else: banner('ok','WITHIN CONFIGURED LIMITS','No high-threshold alert in available readings.')
                    if anomaly is not None:
                        rows([('AI demo anomaly index',f'{anomaly}/100'),('Model','Fitted Gaussian baseline')])
                        st.progress(anomaly/100)
                        st.caption('Synthetic baseline only. Anomaly index is not a medical risk probability.')
                    else: st.caption('AI demo requires valid pulse, air temperature and humidity.')
                    rows([('Heart warning / critical','≥100 / >120 BPM'),('Air warning / critical','≥35 / ≥40 °C')])
                    st.caption('DHT11 measures ambient air, not body temperature.')
                else: banner('wait','HEALTH DATA LOCKED','Waiting for authorized, usable sensor readings.')
        with right:
            with st.container(border=True):
                panel('🔐 RFID & SYSTEM STATUS')
                banner('ok' if auth_status=='AUTHORIZED' else 'bad' if auth_status in ('DENIED','OFFLINE') else 'wait',auth_status, SOLDIERS.get(sid,'RFID access control'))
                rows([('Firebase',link),('Telemetry',freshness),('Last sample age',f'{max(0,age):.0f} s' if age is not None else 'Not verified'),('Session match','Verified' if freshness=='FRESH' else 'Not verified'),('Local buzzer',str(data.get('buzzer_status','Not reported')) if usable else 'Not reported')])
                if freshness=='UNVERIFIED': st.warning('Legacy firmware: freshness/session cannot be verified. Replace firmware for verified monitoring.')
                st.caption('Unknown cards never unlock monitoring in this dashboard. Firebase security rules remain necessary.')
        with st.expander('System event log',expanded=False):
            for when,label,msg in ss.events: st.text(f'{when} | {label} | {msg}')
        st.markdown(f'<div class="h-footer">FIREBASE POLLING TARGET: 1 SECOND · LAST DASHBOARD CHECK {e(datetime.now().strftime("%H:%M:%S"))} · CLASSROOM PROTOTYPE</div>',unsafe_allow_html=True)
    live()


if __name__ == '__main__':
    main()
