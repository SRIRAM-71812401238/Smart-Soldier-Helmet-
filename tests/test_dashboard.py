import importlib.util
import pathlib
from datetime import datetime, timezone, timedelta

spec=importlib.util.spec_from_file_location('helmet',pathlib.Path(__file__).resolve().parents[1]/'dashboard'/'app.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)

def test_rfid():
    assert a.auth_state({'status':'AUTHORIZED','soldier_id':'Soldier_002','session_id':'b'})==('AUTHORIZED','Soldier_002','b')
    assert a.auth_state({'status':'AUTHORIZED','soldier_id':'Unknown'})[0]=='DENIED'
    assert a.auth_state({'status':'DENIED','soldier_id':'Soldier_001'})[1] is None

def test_gps():
    assert a.gps_data({'gps_available':False,'latitude':11,'longitude':78}) is None
    assert a.gps_data({'gps_available':True,'latitude':0,'longitude':0}) is None
    assert a.gps_data({'gps_available':True,'latitude':a.ZONE_LATITUDE,'longitude':a.ZONE_LONGITUDE})[2]==0
    assert a.distance_m(a.ZONE_LATITUDE,a.ZONE_LONGITUDE,a.ZONE_LATITUDE+.01,a.ZONE_LONGITUDE)>a.ZONE_RADIUS_METERS

def test_thresholds():
    assert a.raw_health(99,34.9)==(0,0)
    assert a.raw_health(100,35)==(1,1)
    assert a.raw_health(120,39.9)==(1,1)
    assert a.raw_health(121,40)==(2,2)
    assert a.raw_health(None,None)==(0,0)

def test_distinct_samples():
    t={}; now=datetime.now(timezone.utc)
    assert a.health_update(t,now,125,30,True)[:2]==(2,False)
    assert a.health_update(t,now,125,30,True)[:2]==(2,False)
    assert a.health_update(t,now+timedelta(seconds=2),125,30,True)[:2]==(2,True)
    assert a.health_update(t,now+timedelta(seconds=4),80,30,True)[:2]==(0,False)
    assert a.health_update(t,None,125,30,False)[:2]==(2,False)

def test_telemetry_freshness_and_mismatch():
    now=datetime.now(timezone.utc)
    auth={'status':'AUTHORIZED','soldier_id':'Soldier_001','session_id':'new'}
    data={'soldier_id':'Soldier_001','session_id':'new','updated_at':int(now.timestamp()*1000)}
    assert a.telemetry_state(auth,data,now)[0]=='FRESH'
    assert a.telemetry_state(auth,{**data,'session_id':'old'},now)[0]=='MISMATCH'
    assert a.telemetry_state(auth,{**data,'updated_at':(now-timedelta(seconds=30)).isoformat()},now)[0]=='STALE'
    assert a.telemetry_state(auth,{**data,'updated_at':'invalid'},now)[0]=='STALE'
    assert a.telemetry_state({'status':'AUTHORIZED','soldier_id':'Soldier_001'},{'heart_rate':80},now)[0]=='UNVERIFIED'

def test_model():
    assert a.MODEL.score(82,29,55)<a.MODEL.score(130,42,85)
    assert a.MODEL.score(None,29,55) is None
    assert 0<=a.MODEL.score(200,50,95)<=100

def test_reset_and_bad_inputs():
    assert a.reset_matches({'request_id':'x','status':'RESET_DONE'},'x')
    assert not a.reset_matches({'request_id':'y','status':'RESET_DONE'},'x')
    assert a.ranged(True,0,100) is None
    assert a.number(float('nan')) is None
    assert a.timestamp('bad') is None
