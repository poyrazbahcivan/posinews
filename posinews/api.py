"""Same-origin reader. Never resolves URLs supplied by a user or an RSS item."""
from contextlib import closing
from functools import lru_cache
from typing import Literal
import json,re
from fastapi import FastAPI,HTTPException,Query
from fastapi.responses import FileResponse,PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field
from . import db
from .pipeline import side_of,LEAN_BAND,STORY_SIM
from .ml.analyze import Analyzer
from .ml.calm import Calm
from .ingest import article_id

app=FastAPI(title='PosiNews',docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])
root=db.ROOT
assets=root/'web/out'
@app.middleware('http')
async def secure(req,call_next):
    resp=await call_next(req)
    resp.headers.update({'Content-Security-Policy':"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; worker-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'})
    return resp

def rows(sql,args=()):
    with closing(db.connect(readonly=True)) as con:
        return [dict(x) for x in con.execute(sql,args)]

def read(p):return json.loads(p.read_text())

def select(*,mode='balanced',topic='',tone='',lean='',q='',source='',offset=0,limit=12,ids='',sort='edition',days=7):
    where=['1']
    args=[]
    if ids:
        keys=ids.split(',')[:100]
        where.append('s.id IN ('+','.join('?'*len(keys))+')')
        args+=keys
    else:
        where.append("julianday(s.last_seen)>=julianday('now')-?")
        args.append(days)
    for col,val in [('s.topic',topic),('s.tone',tone)]:
        if val:where.append(col+'=?');args.append(val)
    if source:
        where.append('s.id IN (SELECT story_id FROM articles WHERE source_id=?)')
        args.append(source)
    if lean in ('left','center','right'):where.append(f's.{lean}_n>0')
    if mode=='uplifting':where.append("s.tone='uplifting' AND a.loaded<.55 AND a.clickbait<.65")
    if mode=='balanced':where.append('s.impact>-.65 AND s.polarizing<.85 AND a.loaded<.60 AND a.clickbait<.70')
    if mode=='solutions':where.append('s.constructive>=.5')
    if mode=='gaps':where.append('s.blindspot IS NOT NULL')
    if mode=='compare':where.append('s.n_sources>=2')
    words=re.findall(r'\w+',q)[:12]
    if words:
        where.append('s.id IN (SELECT story_id FROM articles WHERE rowid IN (SELECT rowid FROM articles_fts WHERE articles_fts MATCH ?))')
        args.append(' AND '.join('"'+w+'"' for w in words))
    order={'latest':'s.last_seen','coverage':'s.n_sources','edition':"julianday(s.last_seen)+min(s.n_sources-1,5)*.08+s.impact*.27+s.constructive*.32-a.loaded*.38-a.clickbait*.35"}.get(sort,'s.last_seen')
    return rows(f"""SELECT s.*,a.title original,a.summary,a.calm_title,a.url,a.source_id,o.name publisher,
      a.loaded,a.clickbait,a.intensity FROM stories s JOIN articles a ON s.lead_article=a.id
      JOIN sources o ON o.id=a.source_id WHERE {' AND '.join(where)}
      ORDER BY {order} DESC,s.last_seen DESC,s.id LIMIT ? OFFSET ?""",[*args,limit,offset])

@app.get('/feed')
@app.get('/stories')
def feed(mode:Literal['balanced','uplifting','everything','solutions','gaps','compare']='balanced',
         q:str=Query('',max_length=150),topic:str='',tone:str='',lean:str='',source:str='',ids:str=Query('',max_length=1800),
         sort:Literal['latest','coverage','edition']='edition',offset:int=Query(0,ge=0),limit:int=Query(12,ge=1,le=100),days:int=Query(7,ge=1,le=3650)):
    return select(**locals())

@app.get('/story/{sid}')
def story(sid:str):
    found=select(ids=sid,mode='everything') if re.fullmatch('s_[a-f0-9]{12}',sid) else []
    if not found:raise HTTPException(404,'Story unavailable')
    arts=rows("""SELECT a.id,a.title,a.summary,a.url,a.source_id,a.published_at,a.tone,a.tone_p,a.lean_p,
        a.clickbait,a.loaded,a.loaded_terms,a.constructive,a.intensity,a.polarizing,a.calm_title,o.name,o.lean_score,o.lean_n
        FROM articles a JOIN sources o ON a.source_id=o.id WHERE story_id=? ORDER BY published_at DESC""",(sid,))
    for a in arts:
        a['side']=side_of(a['lean_score'])
        for k in ('tone_p','lean_p','loaded_terms'):a[k]=json.loads(a[k])
    return dict(found[0],articles=arts)

@app.get('/lookup')
def lookup(url:str=Query(max_length=2048)):
    found=rows('SELECT story_id FROM articles WHERE id=?',(article_id(url),))
    if not found:raise HTTPException(404,'No matching report')
    return story(found[0]['story_id'])

@app.get('/sources')
def sources():
    owners=read(root/'posinews/publishers.json')
    return [dict(r,side=side_of(r['lean_score']),owner=owners.get(r['id'])) for r in rows(
      'SELECT s.*,max(a.published_at) latest FROM sources s LEFT JOIN articles a ON s.id=a.source_id GROUP BY s.id ORDER BY s.name')]

@app.get('/stats')
def stats():
    results={}
    for path in sorted((root/'reports').glob('eval_*.json')):
        r=read(path)
        if 'head' in r:results[r['head']]=r['test']
        else:results.update({k:v['vs_opus'] for k,v in r.items() if isinstance(v,dict) and 'vs_opus' in v})
    return dict(runs=rows('SELECT * FROM runs ORDER BY id DESC LIMIT 5'),models=results,band=LEAN_BAND,threshold=STORY_SIM,
            totals=rows('SELECT count(*) articles,count(distinct story_id) stories,count(distinct source_id) sources FROM articles')[0],
            topics=read(root/'models/heads/topic.json')['labels'])

@lru_cache
def model():return Analyzer()

class Request(BaseModel):
    text:str=Field(min_length=1,max_length=2000)

@app.post('/analyze')
def analyze(body:Request):
    t=body.text.strip()
    if not t:raise HTTPException(422,'Enter a headline')
    a=model()
    return dict(a.analyze([t])[1][0].to_dict(),calm_title=Calm(a).rewrite(t),version=a.version)

@app.get('/digest')
def digest(mode:Literal['balanced','uplifting','everything','solutions']='uplifting'):
    seen=set()
    out=[]
    pool=select(mode=mode,limit=100)
    if mode=='uplifting':pool.sort(key=lambda s:s['constructive']+s['impact']*.4-s['loaded']*.3,reverse=True)
    for s in pool:
        if s['source_id'] in seen:continue
        seen.add(s['source_id'])
        out.append(s)
        if len(out)==5:break
    return out

@app.get('/digest.txt',response_class=PlainTextResponse)
def letter(mode:Literal['balanced','uplifting','everything','solutions']='uplifting'):
    return 'PosiNews | '+mode.title()+'\n\n'+'\n\n'.join(f"{s['original']}\n{s['publisher']} · {s['last_seen'][:10]}\n{s['url']}" for s in digest(mode))

@app.get('/')
def home():return FileResponse(assets/'index.html')
app.mount('/assets',StaticFiles(directory=assets,check_dir=False))
