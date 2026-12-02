import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd,numpy as np,pytest
from fastapi.testclient import TestClient
import app as service
from core import ROOT,FEATURES,analyze,clean,transform,load_bundle
from train import generate,measure

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(service,'DB',tmp_path/'test.sqlite3'); return TestClient(service.app)

def test_health(client): assert client.get('/api/health').json()['status']=='ok'
def test_ui(client): assert 'NetAnomaly AI' in client.get('/').text
def test_demo(client):
    r=client.post('/api/analyze-demo'); assert r.status_code==200
    j=r.json(); s=j['summary']; assert s['total']==250 and s['normal']+s['anomalies']==s['valid']; assert len(j['preview'])==100
    assert client.get('/api/history').json()[0]['id']==j['id']; assert len(pd.read_csv(__import__('io').BytesIO(client.get('/api/results/'+str(j['id'])).content)))==250

def test_upload(client): assert client.post('/api/analyze',content=(ROOT/'data/demo.csv').read_bytes()).status_code==200
def test_missing(client): assert client.post('/api/analyze',content=b'x,y\n1,2').status_code==422
def test_empty(client): assert client.post('/api/analyze',content=b'').status_code==422
def test_missing_result(client): assert client.get('/api/results/123').status_code==404
def test_limit(client,monkeypatch):
    monkeypatch.setattr(service,'MAX_BYTES',10); assert client.post('/api/analyze',content=b'x'*11).status_code==413

def test_invalid_rows():
    f=generate(10); f[FEATURES[0]]=f[FEATURES[0]].astype(float); f.loc[0,FEATURES[0]]=-1; f.loc[1,FEATURES[0]]=np.inf
    p,s=analyze(f,load_bundle()); assert s['rejected']==2 and p.row.iloc[0]==3

def test_label_no_leakage():
    f=generate(30); b=load_bundle(); a,_=analyze(f,b); f['Label']='BENIGN'; c,_=analyze(f,b); assert a.prediction.equals(c.prediction) and np.allclose(a.rf_score,c.rf_score,rtol=0,atol=1e-12)

def test_zero_duration():
    f=generate(5); f[FEATURES[0]]=0; _,x,good=clean(f); assert good.all() and np.isfinite(transform(x)).all().all()

def test_metrics():
    p=measure([0,0,1,1],[0,1,1,0]); assert p['tp']==p['tn']==p['fp']==p['fn']==1 and p['f1']==.5
