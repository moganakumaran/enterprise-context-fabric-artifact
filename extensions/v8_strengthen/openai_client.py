"""v8 extension: OpenAI chat client with the same complete() call shape, cache scheme and conservative spending ledger as tpcds/client.py.

Frozen request shape carried over: temperature 0.3, 600 output tokens, system + user message, no tools, no thinking parameter.
Only the provider and model id differ. Key: environment variable OPENAI_API_KEY only; never read from a file here, never printed or logged.
Ledger: results_openai/spending_openai.sqlite (its own file; the Anthropic ledger is not touched). Cache: cache_openai/.
Prices (standard tier, USD per 1M tokens, input / output) are set by the lock at freeze; a model without a price raises.
"""
from __future__ import annotations
import fcntl, hashlib, json, os, sqlite3, time, urllib.request, urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PRICES={}                       # filled by the run script from the verified table in the lock
TOTAL_CAP=0.0                   # set by arm(); 0 means no request can be reserved
URL='https://api.openai.com/v1/chat/completions'
def canonical(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def sha(o):return hashlib.sha256(canonical(o).encode()).hexdigest()
def key():
    k=os.environ.get('OPENAI_API_KEY')
    if not k:raise RuntimeError('OPENAI_API_KEY is not set in the environment; no call made.')
    return k
def connection():
    (ROOT/'results_openai').mkdir(exist_ok=True)
    db=sqlite3.connect(ROOT/'results_openai/spending_openai.sqlite',timeout=60)
    db.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, stage TEXT, model TEXT, status TEXT, reserved REAL, charged REAL, input_tokens INTEGER, output_tokens INTEGER, seconds REAL, error TEXT)')
    db.commit();return db
def conservative():
    with connection() as db:
        return db.execute("SELECT COALESCE(SUM(CASE WHEN status IN ('reserved','uncertain') THEN reserved ELSE charged END),0) FROM calls").fetchone()[0]
def reserve(cid,stage,model,amount):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        tot=db.execute("SELECT COALESCE(SUM(CASE WHEN status IN ('reserved','uncertain') THEN reserved ELSE charged END),0) FROM calls").fetchone()[0]
        if tot+amount>TOTAL_CAP:raise RuntimeError('BUDGET_LIMIT: request not sent')
        db.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?,?)',(cid,stage,model,'reserved',amount,0,0,0,0,''))
def ledger():
    with connection() as db:
        db.row_factory=sqlite3.Row;rows=[dict(r) for r in db.execute('SELECT * FROM calls')]
    return {'requests':len(rows),'successful':sum(r['status']=='complete' for r in rows),'charged_usd':round(sum(r['charged'] for r in rows),6),'conservative_total_usd':round(conservative(),6),
            'input_tokens':sum(r['input_tokens'] for r in rows),'output_tokens':sum(r['output_tokens'] for r in rows)}
def complete(system,prompt,*,stage='primary',model=None,replicate=0,offline=False,max_tokens=600):
    lk=sha([system,prompt,model,replicate,max_tokens]);d=ROOT/'cache_openai/locks';d.mkdir(parents=True,exist_ok=True)
    with (d/(lk+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);return _complete(system,prompt,stage=stage,model=model,replicate=replicate,offline=offline,max_tokens=max_tokens)
def _complete(system,prompt,*,stage,model,replicate,offline,max_tokens):
    body={'model':model,'max_completion_tokens':max_tokens,'temperature':0.3,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}]}
    ck=sha({'request':body,'replicate':replicate});path=ROOT/'cache_openai'/f'{ck}.json'
    if path.exists():
        r=json.loads(path.read_text());r['cache_hit']=True;return r
    if offline:raise RuntimeError('CACHE_MISS '+ck)
    if model not in PRICES:raise RuntimeError('No verified price for '+str(model)+'; no call made.')
    pi,po=PRICES[model];raw=canonical(body).encode();bound=((len(raw)+2048)*pi+max_tokens*po)/1e6
    k=key()                                   # checked before reserving, so a missing key never leaves a reservation in the ledger
    cid=ck+'-'+str(time.time_ns());reserve(cid,stage,model,bound)
    req=urllib.request.Request(URL,data=raw,headers={'Authorization':'Bearer '+k,'content-type':'application/json'})
    t0=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=75) as resp:out=json.load(resp)
        u=out['usage'];inp=u['prompt_tokens'];otp=u['completion_tokens'];cost=(inp*pi+otp*po)/1e6;el=time.monotonic()-t0
        if cost>bound:raise RuntimeError('Actual cost exceeded reserved bound; halt')
        with connection() as db:db.execute('UPDATE calls SET status=?,charged=?,input_tokens=?,output_tokens=?,seconds=? WHERE id=?',('complete',cost,inp,otp,el,cid))
        text=out['choices'][0]['message'].get('content') or ''
        res={'request':body,'replicate':replicate,'response':{'id':out.get('id'),'model':out.get('model'),'finish_reason':out['choices'][0].get('finish_reason'),'usage':u},'text':text,'seconds':el,'cost_usd':cost,'cache_key':ck,'cache_hit':False}
        path.write_text(json.dumps(res,indent=2)+'\n');return res
    except Exception as exc:
        http=exc.code if isinstance(exc,urllib.error.HTTPError) else None
        status='rejected' if http is not None and 400<=http<500 else 'uncertain'
        with connection() as db:db.execute('UPDATE calls SET status=?,error=?,seconds=? WHERE id=?',(status,type(exc).__name__+(' HTTP '+str(http) if http else ''),time.monotonic()-t0,cid))
        raise RuntimeError('OpenAI request failed'+(' HTTP '+str(http) if http else '')) from None
def parse(text):
    t=text.strip()
    if t.startswith('```'):t=t.split('\n',1)[1].rsplit('```',1)[0].strip()
    return json.loads(t)
