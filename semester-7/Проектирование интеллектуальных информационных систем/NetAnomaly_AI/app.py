import json,sqlite3,os,io
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import FileResponse,JSONResponse,Response
from fastapi.concurrency import run_in_threadpool
from core import ROOT,load_bundle,read_csv,analyze

app=FastAPI(title='NetAnomaly AI',version='1.0',description='Учебный офлайн-анализ CSV сетевых потоков')
DB=Path(os.environ.get('NETANOMALY_DB',str(ROOT/'results/history.sqlite3')))
MAX_BYTES=16*1024*1024
bundle=load_bundle()

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(DB,timeout=10); con.row_factory=sqlite3.Row
    con.execute('CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, created TEXT NOT NULL, summary TEXT NOT NULL, csv TEXT NOT NULL)'); con.commit(); return con

def run(raw):
    try: result,summary=analyze(read_csv(raw),bundle)
    except (ValueError,UnicodeError,OverflowError) as e: raise HTTPException(422,str(e)) from e
    csv=result.to_csv(index=False); created=datetime.now(timezone.utc).isoformat(timespec='seconds')
    with closing(connect()) as con:
        cur=con.execute('INSERT INTO runs (created,summary,csv) VALUES (?,?,?)',(created,json.dumps(summary,ensure_ascii=False),csv)); con.commit(); rid=cur.lastrowid
    return {'id':rid,'created':created,'summary':summary,'preview':json.loads(result.head(100).to_json(orient='records',force_ascii=False))}

@app.get('/',include_in_schema=False)
def home(): return FileResponse(ROOT/'static/index.html')
@app.get('/api/health')
def health(): return {'status':'ok','source':bundle['source'],'version':bundle['version']}
@app.get('/api/demo')
def demo(): return FileResponse(ROOT/'data/demo.csv',media_type='text/csv',filename='demo.csv')
@app.get('/api/metrics')
def metrics(): return json.loads((ROOT/'results/metrics.json').read_text(encoding='utf-8'))
@app.post('/api/analyze')
async def upload(request:Request):
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>MAX_BYTES: raise HTTPException(413,'Файл больше 16 МБ')
        raw.extend(chunk)
    if not raw: raise HTTPException(422,'Пустой файл')
    return await run_in_threadpool(run,bytes(raw))
@app.post('/api/analyze-demo')
def run_demo(): return run((ROOT/'data/demo.csv').read_bytes())
@app.get('/api/history')
def history():
    with closing(connect()) as con: return [{'id':r['id'],'created':r['created'],'summary':json.loads(r['summary'])} for r in con.execute('SELECT id,created,summary FROM runs ORDER BY id DESC LIMIT 50')]
@app.get('/api/results/{rid}')
def download(rid:int):
    with closing(connect()) as con: row=con.execute('SELECT csv FROM runs WHERE id=?',(rid,)).fetchone()
    if row is None: raise HTTPException(404,'Анализ не найден')
    return Response('\ufeff'+row['csv'],media_type='text/csv',headers={'Content-Disposition':f'attachment; filename=result_{rid}.csv'})
