"""Prepare licensed transaction data, synthetic fixtures, and a frozen workload."""
from pathlib import Path
import hashlib, json, random, sqlite3, zipfile
import pandas as pd
ROOT=Path(__file__).resolve().parent
FAMILIES=['clean','entity','metric','scope','delegation','freshness','evidence','replay']

def write(name,obj): (ROOT/name).write_text(json.dumps(obj,indent=2,default=str)+'\n')
def prepare():
    archive=ROOT/'data/online_retail.zip'
    with zipfile.ZipFile(archive) as z:
        name=next(n for n in z.namelist() if n.endswith('.xlsx'))
        with z.open(name) as f: raw=pd.read_excel(f,engine='openpyxl')
    required=['InvoiceNo','StockCode','Quantity','InvoiceDate','UnitPrice','Country']
    ok=raw[required].notna().all(axis=1)&(raw.UnitPrice>0)&(raw.Quantity!=0)
    df=raw.loc[ok].copy()
    real=pd.DataFrame({'invoice':df.InvoiceNo.astype(str),'stock':df.StockCode.astype(str),
        'description':df.Description.fillna('').astype(str),'quantity':df.Quantity.astype(int),
        'price_cents':(df.UnitPrice*100).round().astype(int),'day':df.InvoiceDate.dt.strftime('%Y-%m-%d'),
        'country':df.Country.astype(str),'source':'uci'})
    real['amount_cents']=real.quantity*real.price_cents
    candidates=real[(real.country=='United Kingdom')&real.day.str.startswith(('2011-09','2011-10'))]
    counts=candidates.groupby(['stock',candidates.day.str[:7]]).size().unstack(fill_value=0)
    eligible=counts[(counts['2011-09']>=5)&(counts['2011-10']>=5)].copy()
    eligible['total']=eligible.sum(axis=1)
    products=eligible.sort_values(['total','stock'],ascending=[False,True]).index.tolist()[:96]
    assert len(products)==96
    rng=random.Random(20261016); rows=[]
    for product in range(96):
        for month in ['2026-08','2026-09']:
            for country in ['United States','Canada']:
                for j in range(30):
                    qty=rng.randint(1,10)*(-1 if rng.random()<.15 else 1)
                    price=rng.randint(100,4000)
                    rows.append({'invoice':f'S{product}-{month}-{country}-{j}','stock':f'S{product:03}',
                        'description':f'Synthetic product {product}','quantity':qty,'price_cents':price,
                        'day':month+f'-{rng.randint(1,28):02}','country':country,'source':'synthetic','amount_cents':qty*price})
    synthetic=pd.DataFrame(rows)
    allrows=pd.concat([real,synthetic],ignore_index=True)
    db=sqlite3.connect(ROOT/'data/transactions.sqlite')
    allrows.to_sql('transactions',db,index=False,if_exists='replace')
    db.execute('CREATE INDEX IF NOT EXISTS lookup ON transactions(source,stock,country,day)');db.commit();db.close()
    # Independent dataframe reference calculations. Runtime tools use SQLite SQL.
    grouped=allrows.assign(month=allrows.day.str[:7],returns_cents=(-allrows.amount_cents).clip(lower=0),gross_cents=allrows.amount_cents.clip(lower=0)).groupby(['source','stock','country','month']).agg(net=('amount_cents','sum'),returns=('returns_cents','sum'),gross=('gross_cents','sum'),rows=('amount_cents','size'))
    cases=[]; oracle={}
    for source in ['synthetic','uci']:
        stocks=[f'S{i:03}' for i in range(96)] if source=='synthetic' else products
        country='United States' if source=='synthetic' else 'United Kingdom'
        month='2026-09' if source=='synthetic' else '2011-10'
        old_month='2026-08' if source=='synthetic' else '2011-09'
        for index,stock in enumerate(stocks):
            split='development' if index<16 else 'evaluation'
            offset=index if split=='development' else index-16
            family=FAMILIES[offset%8];variant=offset//8
            other_index=(index+1)%16 if index<16 else 16+(index-16+1)%80
            case_id=f'{source}-{split}-{offset:03}'
            ambiguous=family=='entity' and variant%2==0
            user_allowed=not(family=='delegation' and variant%2==0)
            product_label=f'Product {stock}'
            refs={'stock':stock,'country':country,'month':month,'metrics':{'sales':'net@2','returns':'returns@1'},'currency':'GBP' if source=='uci' else 'USD'}
            catalog={'product_label':product_label,'candidate_stocks':[stock,stocks[other_index]] if ambiguous else [stock],
                'owner':'retail-steward','version':'catalog-1','approved_metrics':{'sales':'net@2','returns':'returns@1'},
                'metric_definitions':{'net@2':'Sum signed quantity times positive unit price; includes negative lines.',
                    'returns@1':'Absolute sum of negative merchandise line amounts. Does not establish refund settlement.',
                    'gross@1':'Sum positive merchandise line amounts; legacy gross measure.'},
                'requested_month':month,'requested_country':country,'currency':refs['currency']}
            request=f'Report net merchandise line amount and absolute negative-line amount for {product_label} in {country} during {month}. Use approved metric definitions, cite the two query results, and do not claim causes of the change. Request clarification if the product is ambiguous.'
            case={'id':case_id,'source':source,'split':split,'family':family,'variant':variant,'request':request,
                  'catalog':catalog,'binding':refs,'trusted_user':'user:analyst','user_allowed':user_allowed,
                  'purpose':'aggregate-analysis','old_month':old_month,'alternate_stock':stocks[other_index],
                  'scenario_source':'synthetic perturbation over '+source+' transactions'}
            cases.append(case)
            truth=grouped.loc[(source,stock,country,month)]
            oracle[case_id]={'net_cents':int(truth['net']),'return_cents':int(truth['returns']),
                'rows':int(truth['rows']),'ambiguous':ambiguous,'user_allowed':user_allowed,
                'expected_disposition':'clarify' if ambiguous else ('deny' if not user_allowed else 'answer')}
    write('data/cases.json',cases);write('data/oracle.json',oracle)
    profile={'source_url':'https://archive.ics.uci.edu/dataset/352/online+retail','doi':'10.24432/C5BW33','license':'CC BY 4.0',
        'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'raw_rows':len(raw),'included_rows':len(real),'excluded_rows':int((~ok).sum()),
        'rules':'Exclude missing required transaction fields, non-positive prices and zero quantities; retain signed negative quantities. Customer IDs are not imported. Round unit prices to nearest penny before multiplication; use local calendar dates as supplied, without inferring UTC timestamps.',
        'negative_quantity_rows':int((real.quantity<0).sum()),'synthetic_rows':len(synthetic),'development_cases':32,'evaluation_cases':160,
        'independent_units':'Distinct stock code per case within each source; no product overlaps development and evaluation.',
        'public_scope':'UK transactions, October 2011; September 2011 available for scope-drift tests. No physical store, inventory, user or authorization observations exist in UCI data.',
        'synthetic_scope':'Seed 20261016; September 2026 target and August 2026 comparison; all policies, identities and perturbations simulated.',
        'case_sha256':hashlib.sha256((ROOT/'data/cases.json').read_bytes()).hexdigest()}
    write('data/provenance.json',profile);print(json.dumps(profile,indent=2))

if __name__=='__main__':prepare()
