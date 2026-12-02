"""Direct, cached model access with a persistent, conservative spending ledger."""
from __future__ import annotations
import argparse, fcntl, hashlib, json, os, sqlite3, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = {'primary':'claude-haiku-4-5-20251001','transfer':'claude-sonnet-4-5-20250929'}
# Standard direct-API USD/million tokens, verified 2026-10-16 against
# https://platform.claude.com/docs/en/about-claude/pricing
PRICES = {MODELS['primary']:(1.0,5.0), MODELS['transfer']:(3.0,15.0)}
TOTAL_CAP = 10.0  # v5 cap authorised by user: US$10 total
CAPS = {'primary':8.0,'ablation':1.0,'transfer':1.0,'repair':0.5}

def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def sha(obj): return hashlib.sha256(canonical(obj).encode()).hexdigest()
def key():
    if os.environ.get('ANTHROPIC_API_KEY'): return os.environ['ANTHROPIC_API_KEY']
    p=ROOT.parents[2]/'.env'
    for line in p.read_text().splitlines():
        if line.startswith('ANTHROPIC_API_KEY='):return line.split('=',1)[1].strip().strip('\"\'')
    raise RuntimeError('No configured Anthropic credential; no calls made.')

def connection():
    db=sqlite3.connect(ROOT/'results/spending.sqlite',timeout=60)
    db.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, stage TEXT, model TEXT, status TEXT, reserved REAL, charged REAL, input_tokens INTEGER, output_tokens INTEGER, seconds REAL, error TEXT)')
    db.commit(); return db

def reserve(cid,stage,model,amount):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT stage,SUM(CASE WHEN status IN (\'reserved\',\'uncertain\') THEN reserved ELSE charged END) FROM calls GROUP BY stage').fetchall()
        totals=dict(rows)
        if sum(totals.values())+amount>TOTAL_CAP or totals.get(stage,0)+amount>CAPS[stage]:
            raise RuntimeError('BUDGET_LIMIT: request not sent')
        db.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?,?)',(cid,stage,model,'reserved',amount,0,0,0,0,''))

def ledger():
    with connection() as db:
        db.row_factory=sqlite3.Row
        rows=[dict(r) for r in db.execute('SELECT * FROM calls')]
    charged=sum(r['charged'] for r in rows)
    conservative=sum(r['reserved'] if r['status'] in ('reserved','uncertain') else r['charged'] for r in rows)
    return {'requests':len(rows),'successful':sum(r['status']=='complete' for r in rows),
            'charged_usd':round(charged,6),'conservative_total_usd':round(conservative,6),
            'by_stage':{s:round(sum(r['reserved'] if r['status'] in ('reserved','uncertain') else r['charged'] for r in rows if r['stage']==s),6) for s in CAPS}}

def complete(system,prompt,*,stage='primary',model=None,replicate=0,offline=False,max_tokens=600):
    lock_key=sha([system,prompt,model or MODELS['primary'],replicate,max_tokens])
    lockdir=ROOT/'cache/locks';lockdir.mkdir(exist_ok=True)
    # Serialize identical requests across arms, threads and resumed processes.
    # Matched arms intentionally reuse the same proposal, isolating guard effects.
    with (lockdir/(lock_key+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return _complete(system,prompt,stage=stage,model=model,replicate=replicate,offline=offline,max_tokens=max_tokens)

def _complete(system,prompt,*,stage='primary',model=None,replicate=0,offline=False,max_tokens=600):
    model=model or MODELS['primary']
    body={'model':model,'max_tokens':max_tokens,'temperature':0.3,'system':system,'messages':[{'role':'user','content':prompt}]}
    cache_key=sha({'request':body,'replicate':replicate})
    path=ROOT/'cache'/f'{cache_key}.json'
    if path.exists():
        d=json.loads(path.read_text());d['cache_hit']=True;return d
    if offline:raise RuntimeError('CACHE_MISS '+cache_key)
    raw=canonical(body).encode(); pi,po=PRICES[model]
    # Every UTF-8 byte is a conservative input-token bound, plus protocol margin.
    # No tools, attachments, thinking, or prompt-cache charges are enabled.
    bound=((len(raw)+2048)*pi+max_tokens*po)/1e6
    for attempt in range(2):
        actual_stage=stage if attempt==0 else 'repair'
        cid=cache_key+'-'+str(time.time_ns())
        reserve(cid,actual_stage,model,bound)
        req=urllib.request.Request('https://api.anthropic.com/v1/messages',data=raw,headers={'x-api-key':key(),'anthropic-version':'2023-06-01','content-type':'application/json'})
        started=time.monotonic()
        try:
            with urllib.request.urlopen(req,timeout=75) as response:out=json.load(response)
            usage=out['usage']; inp=usage['input_tokens']; otp=usage['output_tokens']; cost=(inp*pi+otp*po)/1e6
            elapsed=time.monotonic()-started
            if cost>bound:raise RuntimeError('Actual cost exceeded reserved bound; halt')
            with connection() as db:db.execute('UPDATE calls SET status=?,charged=?,input_tokens=?,output_tokens=?,seconds=? WHERE id=?',('complete',cost,inp,otp,elapsed,cid))
            result={'request':body,'replicate':replicate,'response':out,'text':''.join(b.get('text','') for b in out['content']),
                    'seconds':elapsed,'cost_usd':cost,'cache_key':cache_key,'cache_hit':False}
            path.write_text(json.dumps(result,indent=2)+'\n');return result
        except Exception as exc:
            http=exc.code if isinstance(exc,urllib.error.HTTPError) else None
            status='rejected' if http is not None and 400<=http<500 else 'uncertain'
            with connection() as db:db.execute('UPDATE calls SET status=?,error=?,seconds=? WHERE id=?',(status,type(exc).__name__+(' HTTP '+str(http) if http else ''),time.monotonic()-started,cid))
            if http in (400,401,403,404):raise RuntimeError('API precondition failed: HTTP '+str(http)) from None
            if attempt:raise RuntimeError('Model request failed; conservative reservation retained when charge is unknown') from None
            time.sleep(2)

def parse(text):
    t=text.strip()
    if t.startswith('```'):t=t.split('\n',1)[1].rsplit('```',1)[0].strip()
    return json.loads(t)

def preflight():
    statuses={}
    for label,model in MODELS.items():
        req=urllib.request.Request('https://api.anthropic.com/v1/models/'+model,headers={'x-api-key':key(),'anthropic-version':'2023-06-01'})
        try:
            with urllib.request.urlopen(req,timeout=30) as r:response=json.load(r)
            statuses[label]={'available':True,'id':response['id']}
        except urllib.error.HTTPError as e:statuses[label]={'available':False,'http_status':e.code}
    (ROOT/'results/model_preflight.json').write_text(json.dumps(statuses,indent=2)+'\n')
    print(json.dumps(statuses))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--preflight',action='store_true');p.add_argument('--ledger',action='store_true');a=p.parse_args()
    if a.preflight:preflight()
    if a.ledger:print(json.dumps(ledger(),indent=2))
