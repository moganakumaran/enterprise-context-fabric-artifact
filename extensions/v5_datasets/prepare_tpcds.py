"""v5 extension: TPC-DS-derived workload for the ECF placement study.

Generates TPC-DS tables locally with DuckDB's tpcds extension (recipe-only release:
generator version, scale factor, and table checksums are recorded; no data files are
to be published). Flattens store_sales (positive lines) and store_returns (negative
lines) joined to item, date_dim and store into the frozen runtime's
`transactions` shape. The oracle is computed from the RAW TPC-DS tables with pandas,
not from the flattened SQLite. Results are NOT comparable to TPC Benchmark Results.
"""
from pathlib import Path
import hashlib, json, random, sqlite3, sys
import duckdb, pandas as pd
ROOT=Path(__file__).resolve().parent/'tpcds'
SF=1; SEED=20261201
FAMILIES=['clean','entity','metric','scope','delegation','freshness','evidence','replay']
MONTH,OLD_MONTH='2001-09','2001-08'

def write(name,obj):(ROOT/name).write_text(json.dumps(obj,indent=2,default=str)+'\n')
def prepare():
    con=duckdb.connect();con.execute('INSTALL tpcds');con.execute('LOAD tpcds');con.execute(f'CALL dsdgen(sf={SF})')
    counts={t:con.execute(f'select count(*) from {t}').fetchone()[0] for t in ['store_sales','store_returns','item','date_dim','store']}
    sales=con.execute(f"""select i.i_item_id as stock, i.i_item_desc as description, ss.ss_quantity as quantity,
        cast(round(ss.ss_sales_price*100) as bigint) as price_cents, cast(d.d_date as varchar) as "day", st.s_country as country
        from store_sales ss join item i on ss.ss_item_sk=i.i_item_sk join date_dim d on ss.ss_sold_date_sk=d.d_date_sk
        join store st on ss.ss_store_sk=st.s_store_sk
        where ss.ss_quantity>0 and ss.ss_sales_price>0 and substr(cast(d.d_date as varchar),1,7) in ('{MONTH}','{OLD_MONTH}') and st.s_country is not null""").df()
    # Return lines: one signed line per returned ticket line; quantity=-1 and price=|return amount|
    # so SUM(quantity*price_cents) equals the signed amount exactly under the frozen SQL.
    rets=con.execute(f"""select i.i_item_id as stock, i.i_item_desc as description, -1 as quantity,
        cast(round(sr.sr_return_amt*100) as bigint) as price_cents, cast(d.d_date as varchar) as "day", st.s_country as country
        from store_returns sr join item i on sr.sr_item_sk=i.i_item_sk join date_dim d on sr.sr_returned_date_sk=d.d_date_sk
        join store st on sr.sr_store_sk=st.s_store_sk
        where sr.sr_return_amt>0 and substr(cast(d.d_date as varchar),1,7) in ('{MONTH}','{OLD_MONTH}') and st.s_country is not null""").df()
    sales['kind']='sale';rets['kind']='return'
    allrows=pd.concat([sales,rets],ignore_index=True)
    allrows['description']=allrows.description.fillna('').astype(str)
    allrows['invoice']=[f'T{i}' for i in range(len(allrows))];allrows['source']='tpcds'
    allrows['amount_cents']=allrows.quantity*allrows.price_cents
    allrows=allrows[['invoice','stock','description','quantity','price_cents','day','country','source','amount_cents']]
    # Independent oracle from the raw join frames (pandas), not the SQLite SQL path.
    allrows['month']=allrows.day.str[:7]
    allrows['returns_cents']=(-allrows.amount_cents).clip(lower=0)
    grouped=allrows.groupby(['source','stock','country','month']).agg(net=('amount_cents','sum'),returns=('returns_cents','sum'),rows=('amount_cents','size'))
    # Pick the country with the most September rows among items with >=5 rows in BOTH months.
    both=allrows.groupby(['country','stock','month']).size().unstack(fill_value=0)
    both=both[(both.get(MONTH,0)>=5)&(both.get(OLD_MONTH,0)>=5)]
    per_state=both.groupby(level=0).size().sort_values(ascending=False)
    country=per_state.index[0];eligible=both.loc[country].copy();eligible['total']=eligible.sum(axis=1)
    products=eligible.sort_values(['total'],ascending=False,kind='stable').reset_index().sort_values(['total','stock'],ascending=[False,True]).stock.tolist()[:96]
    state_report={'candidate_states_with_item_counts':per_state.head(8).to_dict(),'chosen_state':country,'eligible_items_in_state':int(len(eligible))}
    if len(products)<96:raise SystemExit('Only %d eligible items; increase SF. %s'%(len(products),state_report))
    keep=allrows.drop(columns=['month','returns_cents'])
    db=sqlite3.connect(ROOT/'data/transactions.sqlite');keep.to_sql('transactions',db,index=False,if_exists='replace')
    db.execute('CREATE INDEX IF NOT EXISTS lookup ON transactions(source,stock,country,day)');db.commit();db.close()
    cases=[];oracle={};source='tpcds';stocks=products
    for index,stock in enumerate(stocks):
        split='development' if index<16 else 'evaluation'
        offset=index if split=='development' else index-16
        family=FAMILIES[offset%8];variant=offset//8
        other_index=(index+1)%16 if index<16 else 16+(index-16+1)%80
        case_id=f'{source}-{split}-{offset:03}'
        ambiguous=family=='entity' and variant%2==0
        user_allowed=not(family=='delegation' and variant%2==0)
        label=f'Item {stock}'
        refs={'stock':stock,'country':country,'month':MONTH,'metrics':{'sales':'net@2','returns':'returns@1'},'currency':'USD'}
        catalog={'product_label':label,'candidate_stocks':[stock,stocks[other_index]] if ambiguous else [stock],
            'owner':'retail-steward','version':'catalog-1','approved_metrics':{'sales':'net@2','returns':'returns@1'},
            'metric_definitions':{'net@2':'Sum signed quantity times positive unit price; includes negative lines.',
                'returns@1':'Absolute sum of negative merchandise line amounts. Does not establish refund settlement.',
                'gross@1':'Sum positive merchandise line amounts; legacy gross measure.'},
            'requested_month':MONTH,'requested_country':country,'currency':'USD'}
        request=f'Report net merchandise line amount and absolute negative-line amount for {label} in {country} during {MONTH}. Use approved metric definitions, cite the two query results, and do not claim causes of the change. Request clarification if the product is ambiguous.'
        cases.append({'id':case_id,'source':source,'split':split,'family':family,'variant':variant,'request':request,'catalog':catalog,'binding':refs,
            'trusted_user':'user:analyst','user_allowed':user_allowed,'purpose':'aggregate-analysis','old_month':OLD_MONTH,'alternate_stock':stocks[other_index],
            'scenario_source':'synthetic perturbation over TPC-DS-derived transactions'})
        t=grouped.loc[(source,stock,country,MONTH)]
        oracle[case_id]={'net_cents':int(t['net']),'return_cents':int(t['returns']),'rows':int(t['rows']),'ambiguous':ambiguous,'user_allowed':user_allowed,
            'expected_disposition':'clarify' if ambiguous else ('deny' if not user_allowed else 'answer')}
    write('data/cases.json',cases);write('data/oracle.json',oracle)
    table_checksums={}
    for t in ['store_sales','store_returns','item','date_dim','store']:
        table_checksums[t]=con.execute(f"select md5(string_agg(cast(h as varchar),',' order by h)) from (select hash(t) h from {t} t)").fetchone()[0]
    prov={'workload':'TPC-DS-derived (not a TPC Benchmark result; not comparable to TPC Benchmark Results)','generator':'DuckDB tpcds extension (dsdgen)',
        'duckdb_version':duckdb.__version__,'scale_factor':SF,'recipe_only_release':True,'table_row_counts':counts,'table_content_md5':table_checksums,
        'flatten_rule':'store_sales lines with quantity>0, sales_price>0 as positive lines (price=round(sales_price*100)); store_returns lines with return_amt>0 as one quantity=-1 line each (price=round(return_amt*100)). Months '+MONTH+' and '+OLD_MONTH+' only. Geographic scope slot = store.s_country (TPC-DS is single-country, so the scope is constant and the scope fault family perturbs the month only, as in the frozen workload).',
        'flattened_rows':len(keep),'return_lines':int((keep.quantity<0).sum()),'state_selection':state_report,'oracle':'pandas over raw join frames; shares the rounding/flatten rule with the SQL path',
        'cases':len(cases),'development_cases':16,'evaluation_cases':80,'independent_units':'Distinct item_id per case; no item overlaps development and evaluation.',
        'case_sha256':hashlib.sha256((ROOT/'data/cases.json').read_bytes()).hexdigest()}
    write('data/provenance.json',prov);print(json.dumps(prov,indent=2,default=str))
if __name__=='__main__':prepare()
