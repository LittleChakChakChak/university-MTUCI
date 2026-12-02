"""Train from reproducible synthetic flows or labeled CICIDS2017 CSVs."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np,pandas as pd,joblib,sklearn
from sklearn.ensemble import IsolationForest,RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix,accuracy_score,precision_score,recall_score,f1_score
from core import ROOT,FEATURES,clean,labels,transform,classify

def generate(n=12000,seed=42):
    rng=np.random.default_rng(seed); typ=rng.choice(4,n,p=[.76,.10,.08,.06]); normal=typ==0
    dur=rng.lognormal(13.3,1.3,n); fp=rng.lognormal(2.6,1.0,n); bp=fp*rng.lognormal(-.2,.7,n)
    # Simulated overlapping traffic patterns, not recorded packets or real attacks.
    a=typ==1; dur[a]*=.11; fp[a]*=5; bp[a]*=.15
    a=typ==2; dur[a]*=.2; fp[a]*=.65; bp[a]*=.12
    a=typ==3; dur[a]*=.6; fp[a]*=1.5; bp[a]*=.6
    fp=np.maximum(1,np.rint(fp)); bp=np.maximum(0,np.rint(bp)); packets=fp+bp
    fb=np.rint(fp*rng.lognormal(5.5,.9,n)); bb=np.rint(bp*rng.lognormal(5.9,.9,n))
    syn=np.minimum(packets,np.rint(rng.lognormal(-.3,.8,n))); rst=rng.binomial(packets.astype(int),.005).astype(float)
    a=typ==2; syn[a]=np.rint(fp[a]*rng.uniform(.5,1,a.sum())); a=typ==3; rst[a]=np.rint(packets[a]*rng.uniform(.15,.55,a.sum()))
    d=pd.DataFrame(np.column_stack([np.rint(dur),fp,bp,fb,bb,syn,rst]),columns=FEATURES).astype('int64')
    d['Label']=np.array(['BENIGN','SIM_BURST','SIM_SYN','SIM_RST'])[typ]; return d

def measure(y,p):
    tn,fp,fn,tp=confusion_matrix(y,p,labels=[0,1]).ravel()
    return dict(accuracy=float(accuracy_score(y,p)),precision=float(precision_score(y,p,zero_division=0)),recall=float(recall_score(y,p,zero_division=0)),f1=float(f1_score(y,p,zero_division=0)),tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp),fpr=float(fp/(fp+tn)))

def train(frame,source,seed=42,root=ROOT):
    frame,x,good=clean(frame); frame=frame.loc[good].copy(); x=x.loc[good]; y=labels(frame)
    # Drop exact duplicate features to avoid repeated observations crossing splits.
    keep=~x.duplicated(keep=False); x=x.loc[keep].reset_index(drop=True); y=y.loc[keep].reset_index(drop=True)
    if len(x)<100 or y.value_counts().size!=2 or y.value_counts().min()<20: raise ValueError('Нужно не менее 100 уникальных строк и 20 каждого класса')
    idx=np.arange(len(x)); tr,hold=train_test_split(idx,test_size=.4,random_state=seed,stratify=y); va,te=train_test_split(hold,test_size=.5,random_state=seed,stratify=y.iloc[hold]); z=transform(x)
    nz=z.iloc[tr][y.iloc[tr].to_numpy()==0]
    rf=RandomForestClassifier(n_estimators=100,min_samples_leaf=4,class_weight='balanced',random_state=seed,n_jobs=2).fit(z.iloc[tr],y.iloc[tr])
    iso=IsolationForest(n_estimators=100,max_samples=256,random_state=seed,n_jobs=2).fit(nz)
    vn=z.iloc[va][y.iloc[va].to_numpy()==0]; threshold=float(np.quantile(-iso.score_samples(vn),.95))
    rules={'rate':float(nz.rate_log.quantile(.95)),'back':float(nz.back_ratio.quantile(.10)),'syn':float(nz.syn_ratio.quantile(.98)),'rst':float(nz.rst_ratio.quantile(.99))}
    bundle={'rf':rf,'iso':iso,'threshold':threshold,'rules':rules,'source':source,'version':sklearn.__version__}
    p=classify(z.iloc[te],bundle); yy=y.iloc[te]; metrics={k:measure(yy,p[col]) for k,col in [('Random Forest','rf_flag'),('Isolation Forest','if_flag'),('Правила','rule_flag'),('Гибрид','prediction')]}
    report={'source':source,'seed':seed,'rows':len(x),'train':len(tr),'validation':len(va),'test':len(te),'test_anomalies':int(yy.sum()),'test_normal':int((yy==0).sum()),'if_threshold':threshold,'rule_thresholds':rules,'metrics':metrics,'sklearn':sklearn.__version__}
    for sub in ['models','results','data']: (root/sub).mkdir(exist_ok=True,parents=True)
    joblib.dump(bundle,root/'models/detector.joblib',compress=3); (root/'results/metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    pd.concat([x.iloc[te].reset_index(drop=True),yy.reset_index(drop=True).rename('true_label'),p.reset_index(drop=True)],axis=1).to_csv(root/'results/test_predictions.csv',index=False)
    demo=x.iloc[te].copy(); demo['Label']=np.where(yy==0,'BENIGN','ANOMALY'); demo.sample(min(250,len(demo)),random_state=seed).to_csv(root/'data/demo.csv',index=False)
    return report

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--csv',nargs='+',type=Path); ap.add_argument('--seed',type=int,default=42); args=ap.parse_args()
    if args.csv:
        frame=pd.concat([pd.read_csv(p,encoding='utf-8-sig',low_memory=False).rename(columns=lambda c:c.strip()) for p in args.csv],ignore_index=True); source='Пользовательские размеченные CSV: '+', '.join(p.name for p in args.csv)
    else:
        frame=generate(seed=args.seed); frame.to_csv(ROOT/'data/synthetic.csv',index=False); source='Синтетические учебные потоки (не CICIDS2017)'
    print(json.dumps(train(frame,source,args.seed),ensure_ascii=False,indent=2))
