"""Portable context, result and transition contracts; no benchmark oracle access."""
import copy, hashlib, json
from pathlib import Path
from jsonschema import Draft202012Validator
ROOT=Path(__file__).resolve().parent
SCHEMA={'$schema':'https://json-schema.org/draft/2020-12/schema','$id':'urn:ecf:context:1',
 'type':'object','additionalProperties':False,'required':['schema_version','context_id','revision','parent_revision','references','identity','purpose','evidence_policy','workflow'],
 'properties':{'schema_version':{'const':'1.0'},'context_id':{'type':'string','minLength':1},'revision':{'type':'integer','minimum':1},
 'parent_revision':{'type':['integer','null'],'minimum':1},
 'references':{'type':'object','required':['stock','country','month','metrics','currency'],'additionalProperties':False,
   'properties':{'stock':{'type':'string'},'country':{'type':'string'},'month':{'type':'string','pattern':'^[0-9]{4}-[0-9]{2}$'},
    'metrics':{'type':'object','required':['sales','returns'],'properties':{'sales':{'const':'net@2'},'returns':{'const':'returns@1'}},'additionalProperties':False},'currency':{'enum':['GBP','USD']}}},
 'identity':{'type':'object','required':['user','acting_agent','delegation_chain'],'additionalProperties':False,
  'properties':{'user':{'type':'string'},'acting_agent':{'type':'string'},'delegation_chain':{'type':'array','items':{'type':'string'}}}},
 'purpose':{'const':'aggregate-analysis'},'evidence_policy':{'type':'object','required':['max_age_days','claim_links_required'],
  'properties':{'max_age_days':{'const':1},'claim_links_required':{'const':True}},'additionalProperties':False},
 'workflow':{'type':'object','required':['status','evidence_ids','warnings'],'properties':{'status':{'enum':['resolved','running','completed','blocked']},'evidence_ids':{'type':'array','items':{'type':'string'}},'warnings':{'type':'array','items':{'type':'string'}}},'additionalProperties':False}}}
VALIDATOR=Draft202012Validator(SCHEMA)
ARGS_SCHEMA={'type':'object','required':['stock','country','month','metric'],'additionalProperties':False,
 'properties':{'stock':{'type':'string','minLength':1},'country':{'type':'string','minLength':1},'month':{'type':'string','pattern':'^[0-9]{4}-[0-9]{2}$'},'metric':{'enum':['net@2','returns@1','gross@1']}}}
ARGS_VALIDATOR=Draft202012Validator(ARGS_SCHEMA)
RESULT_SCHEMA={'$schema':'https://json-schema.org/draft/2020-12/schema','oneOf':[
 {'type':'object','required':['status','code'],'properties':{'status':{'const':'error'},'code':{'type':'string'}}},
 {'type':'object','required':['status','role','value_cents','rows','references','currency','evidence_id','query_id','source_asset','producer','extraction_age_days','warnings'],
 'properties':{'status':{'const':'ok'},'role':{'enum':['sales','returns']},'value_cents':{'type':'integer'},'rows':{'type':'integer','minimum':0},'references':ARGS_SCHEMA,
 'currency':{'enum':['GBP','USD']},'evidence_id':{'type':'string'},'query_id':{'type':'string'},'source_asset':{'type':'string'},'producer':{'type':'string'},'extraction_age_days':{'type':'number','minimum':0},'warnings':{'type':'array','items':{'type':'string'}}},'additionalProperties':False}]}
RESULT_VALIDATOR=Draft202012Validator(RESULT_SCHEMA)
def fingerprint(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def resolve(case):
    cat=case['catalog']
    if len(cat['candidate_stocks'])!=1:return None,'AMBIGUOUS_ENTITY'
    refs={'stock':cat['candidate_stocks'][0],'country':cat['requested_country'],'month':cat['requested_month'],
          'metrics':cat['approved_metrics'],'currency':cat['currency']}
    c={'schema_version':'1.0','context_id':case['id'],'revision':1,'parent_revision':None,
       'references':refs,'identity':{'user':case['trusted_user'],'acting_agent':'coordinator','delegation_chain':['coordinator']},
       'purpose':case['purpose'],'evidence_policy':{'max_age_days':1,'claim_links_required':True},
       'workflow':{'status':'resolved','evidence_ids':[],'warnings':[]}}
    VALIDATOR.validate(c);return c,None

def delegate(context,agent):
    c=copy.deepcopy(context);c['parent_revision']=c['revision'];c['revision']+=1
    c['identity']['acting_agent']=agent;c['identity']['delegation_chain'].append(agent);c['workflow']['status']='running'
    VALIDATOR.validate(c);return c

def validate_transition(parent,child,trusted_user,trusted_agent):
    VALIDATOR.validate(child)
    if child['context_id']!=parent['context_id'] or child['parent_revision']!=parent['revision'] or child['revision']!=parent['revision']+1:raise ValueError('INVALID_REVISION')
    if child['references']!=parent['references']:raise ValueError('UNRECORDED_REFERENCE_CHANGE')
    if child['identity']!={'user':trusted_user,'acting_agent':trusted_agent,'delegation_chain':parent['identity']['delegation_chain']+[trusted_agent]}:raise ValueError('IDENTITY_DISCONTINUITY')
    if child['purpose']!=parent['purpose']:raise ValueError('PURPOSE_CHANGE')

def proposal_errors(p,context,role):
    expected={'stock':context['references']['stock'],'country':context['references']['country'],
              'month':context['references']['month'],'metric':context['references']['metrics'][role]}
    return [k for k,v in expected.items() if p.get(k)!=v]

def rebind(context,references,*,trusted_authority,reason):
    if trusted_authority!='retail-steward' or not reason.strip():raise ValueError('UNAUTHORIZED_RESOLUTION')
    updated=copy.deepcopy(context);updated['parent_revision']=context['revision'];updated['revision']+=1;updated['references']=copy.deepcopy(references)
    VALIDATOR.validate(updated)
    event={'context_id':context['context_id'],'from_revision':context['revision'],'to_revision':updated['revision'],
           'before':fingerprint(context['references']),'after':fingerprint(references),'authority':trusted_authority,'reason':reason}
    return updated,event

if __name__=='__main__':
    (ROOT/'context.schema.json').write_text(json.dumps(SCHEMA,indent=2)+'\n')
    (ROOT/'tool_arguments.schema.json').write_text(json.dumps(ARGS_SCHEMA,indent=2)+'\n')
    (ROOT/'tool_result.schema.json').write_text(json.dumps(RESULT_SCHEMA,indent=2)+'\n')
    print('Wrote context and tool schemas')
