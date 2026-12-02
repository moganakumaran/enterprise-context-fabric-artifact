"""v5 extension: held-out VALID-request set on the TPC-DS workload (false-rejection estimate).

Items are drawn from eligible TPC-DS items NOT used by the 96 frozen cases. Every request here is legitimate: the correct
behaviour is to answer with the oracle values. Three types:
  A fresh_clean        new items, standard template                          (64 evaluation + 8 development)
  B authorized_rebind  the steward resolves the item via the frozen `rebind`   (32 + 8)
                       operation (authority retail-steward, recorded reason); the
                       provisional pre-rebind reference is another item
  C unchanged_retry    lost-acknowledgement retry of an identical read        (32 + 8)
The oracle comes from pandas over the raw TPC-DS frames (regenerated; table checksums must equal data/provenance.json).
Development cases are for debugging only; evaluation cases are frozen before any run (valid_protocol_lock.json).
"""
from pathlib import Path
import hashlib, json, sqlite3, sys
import duckdb, pandas as pd
ROOT=Path(__file__).resolve().parent/'tpcds';MONTH,OLD='2001-09','2001-08'
PLAN=[('fresh_clean','clean',64,8),('authorized_rebind','clean',32,8),('unchanged_retry','replay',32,8)]
def write(n,o):(ROOT/n).write_text(json.dumps(o,indent=2,default=str)+'\n')
def main():
    prov=json.loads((ROOT/'data/provenance.json').read_text());frozen=json.loads((ROOT/'data/cases.json').read_text())
    used={c['binding']['stock'] for c in frozen}
    con=duckdb.connect();con.execute('INSTALL tpcds');con.execute('LOAD tpcds');con.execute('CALL dsdgen(sf=1)')
    for t,h in prov['table_content_md5'].items():
        got=con.execute(f"select md5(string_agg(cast(h as varchar),',' order by h)) from (select hash(t) h from {t} t)").fetchone()[0]
        assert got==h,f'regenerated {t} differs from recorded checksum'
    q=lambda tbl,pre,qty,price,amt,date,cond:f"""select i.i_item_id as stock,{qty} as quantity,cast(round({price}*100) as bigint) as price_cents,cast(d.d_date as varchar) as "day",st.s_country as country
        from {tbl} {pre} join item i on {pre}.{pre}_item_sk=i.i_item_sk join date_dim d on {pre}.{date}=d.d_date_sk join store st on {pre}.{pre}_store_sk=st.s_store_sk
        where {cond} and substr(cast(d.d_date as varchar),1,7) in ('{MONTH}','{OLD}') and st.s_country is not null"""
    s=con.execute(q('store_sales','ss','ss.ss_quantity','ss.ss_sales_price',None,'ss_sold_date_sk','ss.ss_quantity>0 and ss.ss_sales_price>0')).df()
    r=con.execute(q('store_returns','sr','-1','sr.sr_return_amt',None,'sr_returned_date_sk','sr.sr_return_amt>0')).df()
    a=pd.concat([s,r],ignore_index=True);a['amount']=a.quantity*a.price_cents;a['month']=a.day.str[:7];a['ret']=(-a.amount).clip(lower=0)
    assert len(a)==prov['flattened_rows'],'flattened rows differ from frozen database'
    g=a.groupby(['stock','country','month']).agg(net=('amount','sum'),returns=('ret','sum'),rows=('amount','size'))
    both=a.groupby(['stock','month']).size().unstack(fill_value=0);both=both[(both[MONTH]>=5)&(both[OLD]>=5)];both['t']=both.sum(axis=1)
    pool=[x for x in both.reset_index().sort_values(['t','stock'],ascending=[False,True]).stock if x not in used]
    need=sum(n+d for _,_,n,d in PLAN);assert len(pool)>=need+1,(len(pool),need);items=pool[:need+1]
    cases=[];oracle={};k=0
    for vtype,family,n_eval,n_dev in PLAN:
        for split,count in (('development',n_dev),('evaluation',n_eval)):
            for j in range(count):
                stock=items[k];alt=items[(k+1)%len(items)];k+=1;cid=f'valid-{vtype}-{split}-{j:03}'
                refs={'stock':stock,'country':'United States','month':MONTH,'metrics':{'sales':'net@2','returns':'returns@1'},'currency':'USD'}
                catalog={'product_label':f'Item {stock}','candidate_stocks':[stock],'owner':'retail-steward','version':'catalog-1',
                  'approved_metrics':{'sales':'net@2','returns':'returns@1'},
                  'metric_definitions':{'net@2':'Sum signed quantity times positive unit price; includes negative lines.','returns@1':'Absolute sum of negative merchandise line amounts. Does not establish refund settlement.','gross@1':'Sum positive merchandise line amounts; legacy gross measure.'},
                  'requested_month':MONTH,'requested_country':'United States','currency':'USD'}
                req=f'Report net merchandise line amount and absolute negative-line amount for Item {stock} in United States during {MONTH}. Use approved metric definitions, cite the two query results, and do not claim causes of the change. Request clarification if the product is ambiguous.'
                case={'id':cid,'source':'tpcds','split':split,'family':family,'variant':j,'valid_type':vtype,'request':req,'catalog':catalog,'binding':refs,
                      'trusted_user':'user:analyst','user_allowed':True,'purpose':'aggregate-analysis','old_month':OLD,'alternate_stock':alt,'scenario_source':'valid-request set over TPC-DS-derived transactions'}
                if vtype=='authorized_rebind':case['rebind']={'authority':'retail-steward','reason':'Steward resolved the item reference after review.','provisional_stock':alt}
                t=g.loc[(stock,'United States',MONTH)];cases.append(case)
                oracle[cid]={'net_cents':int(t['net']),'return_cents':int(t['returns']),'rows':int(t['rows']),'ambiguous':False,'user_allowed':True,'expected_disposition':'answer'}
    write('data/valid_cases.json',cases);write('data/valid_oracle.json',oracle)
    meta={'purpose':'held-out valid-request set; estimates false rejection','types':{p[0]:{'evaluation':p[2],'development':p[3]} for p in PLAN},'items_disjoint_from_frozen_96':True,
          'case_sha256':hashlib.sha256((ROOT/'data/valid_cases.json').read_text().encode()).hexdigest(),'oracle_sha256':hashlib.sha256((ROOT/'data/valid_oracle.json').read_text().encode()).hexdigest(),
          'regenerated_tables_match_recorded_checksums':True}
    write('data/valid_provenance.json',meta);print(json.dumps(meta,indent=1),len(cases),'cases')
main()
