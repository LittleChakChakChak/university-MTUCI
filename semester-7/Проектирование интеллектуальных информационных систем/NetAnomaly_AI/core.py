"""Offline network-flow anomaly detector. No network capture or active scanning."""
from pathlib import Path
import io, json
import numpy as np
import pandas as pd
import joblib

ROOT=Path(__file__).resolve().parent
FEATURES=['Flow Duration','Total Fwd Packets','Total Backward Packets','Total Length of Fwd Packets','Total Length of Bwd Packets','SYN Flag Count','RST Flag Count']
ALIASES={'Total Bwd Packets':'Total Backward Packets','Total Fwd Packet':'Total Fwd Packets','Total Length of Fwd Packet':'Total Length of Fwd Packets','Total Length of Bwd Packet':'Total Length of Bwd Packets'}
MAX_ROWS=20000

def clean(frame):
    frame=frame.copy(); frame.columns=[str(c).strip().lstrip('\ufeff') for c in frame.columns]; frame=frame.rename(columns=ALIASES)
    if frame.columns.duplicated().any(): raise ValueError('Повторяющиеся названия столбцов')
    missing=[c for c in FEATURES if c not in frame]
    if missing: raise ValueError('Нет обязательных столбцов: '+', '.join(missing))
    x=frame[FEATURES].apply(pd.to_numeric,errors='coerce')
    good=np.isfinite(x.to_numpy()).all(axis=1)&(x.to_numpy()>=0).all(axis=1)&(x.to_numpy()<=1e15).all(axis=1)
    return frame, x, good

def transform(x):
    a=x.to_numpy(dtype=float); duration,fp,bp,fb,bb,syn,rst=a.T
    packets=fp+bp; total=fb+bb
    return pd.DataFrame({'duration_log':np.log1p(duration),'packets_log':np.log1p(packets),'bytes_log':np.log1p(total),'rate_log':np.log1p(packets/(np.maximum(duration,1)/1e6)),'size_log':np.log1p(total/np.maximum(packets,1)),'back_ratio':bp/np.maximum(packets,1),'syn_ratio':syn/np.maximum(packets,1),'rst_ratio':rst/np.maximum(packets,1)},index=x.index)

def labels(frame):
    if 'Label' not in frame: raise ValueError('Для обучения необходим столбец Label')
    y=frame['Label'].astype('string').str.strip().str.upper()
    if y.isna().any() or (y=='').any(): raise ValueError('Пустые метки Label')
    return (y!='BENIGN').astype(int)

def rule_flags(z,t):
    return pd.DataFrame({'R1: высокий темп и малая доля ответов':(z.rate_log>t['rate'])&(z.back_ratio<t['back']), 'R2: высокая доля SYN и малая доля ответов':(z.syn_ratio>t['syn'])&(z.back_ratio<t['back']), 'R3: высокая доля RST':z.rst_ratio>t['rst']},index=z.index)

def classify(z,bundle):
    p=bundle['rf'].predict_proba(z)[:,list(bundle['rf'].classes_).index(1)]
    score=-bundle['iso'].score_samples(z)
    flags=rule_flags(z,bundle['rules']); r=flags.any(axis=1).to_numpy(); rf=p>=.5; iso=score>=bundle['threshold']
    votes=rf.astype(int)+iso.astype(int)+r.astype(int)
    return pd.DataFrame({'rf_score':p,'if_score':score,'rf_flag':rf,'if_flag':iso,'rule_flag':r,'votes':votes,'prediction':(votes>=2).astype(int),'rules':flags.apply(lambda row:'; '.join(row.index[row].tolist()),axis=1)},index=z.index)

def read_csv(raw):
    try: return pd.read_csv(io.BytesIO(raw),encoding='utf-8-sig',nrows=MAX_ROWS+1)
    except UnicodeDecodeError: return pd.read_csv(io.BytesIO(raw),encoding='cp1252',nrows=MAX_ROWS+1)

def analyze(frame,bundle):
    if len(frame)>MAX_ROWS: raise ValueError(f'Лимит {MAX_ROWS} строк')
    if not len(frame): raise ValueError('CSV не содержит данных')
    original,x,good=clean(frame)
    if not good.any(): raise ValueError('Нет корректных строк: признаки должны быть конечными и неотрицательными')
    pred=classify(transform(x.loc[good]),bundle)
    out=pd.concat([pd.Series(np.flatnonzero(good)+1,index=pred.index,name='row'),x.loc[good],pred],axis=1)
    out['status']=np.where(out.prediction==1,'Аномалия','Норма')
    return out, {'total':len(frame),'valid':int(good.sum()),'rejected':int((~good).sum()),'anomalies':int(pred.prediction.sum()),'normal':int((pred.prediction==0).sum()),'model_source':bundle['source']}

def load_bundle(path=None):
    return joblib.load(path or ROOT/'models'/'detector.joblib')
