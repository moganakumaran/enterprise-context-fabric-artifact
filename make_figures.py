from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'figures';OUT.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
def save(fig,name):
    fig.savefig(OUT/(name+'.png'),dpi=220,bbox_inches='tight');fig.savefig(OUT/(name+'.pdf'),bbox_inches='tight');plt.close(fig)
def box(ax,x,y,w,h,text,color='#e8eff6'):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.012',facecolor=color,edgecolor='#29445d'))
    ax.text(x+w/2,y+h/2,text,ha='center',va='center',fontsize=10)
def arrow(ax,a,b):ax.annotate('',xy=b,xytext=a,arrowprops={'arrowstyle':'->','color':'#29445d','lw':1.3})
fig,ax=plt.subplots(figsize=(8,6));ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
box(ax,.2,.82,.6,.12,'Coordinator + sales and returns agents')
box(ax,.03,.56,.4,.14,'Context resolution\nAuthority, references, revisions')
box(ax,.57,.56,.4,.14,'Invocation validation\nTrusted identity + policy gateway')
box(ax,.2,.30,.6,.14,'Bounded tool adapters\nEvidence ledger + result validation')
box(ax,.03,.04,.4,.13,'UCI transaction data\nActual UK merchandise lines','#eff3e6')
box(ax,.57,.04,.4,.13,'Synthetic retail fixtures\nControlled policies and perturbations','#eff3e6')
arrow(ax,(.5,.82),(.23,.70));arrow(ax,(.43,.63),(.57,.63));arrow(ax,(.77,.56),(.62,.44));arrow(ax,(.38,.30),(.23,.17));arrow(ax,(.62,.30),(.77,.17))
ax.text(.5,.76,'Versioned context travels with each handoff',ha='center',fontsize=9)
ax.text(.5,.23,'Numerical results return with query evidence',ha='center',fontsize=9)
save(fig,'architecture')
s=json.loads((ROOT/'results/contracts_summary.json').read_text())
names=['shared','ecf','no_context','no_identity','no_evidence'];labels=['Passthrough\ncontrol','Full ECF','No reference\nchecks','No identity\ncontinuity','No evidence\nvalidation']
fig,ax=plt.subplots(figsize=(8,4));x=list(range(len(names)))
supported=[s['summary'][n]['supported_completion'] for n in names];unsupported=[s['summary'][n]['unsupported_answer'] for n in names]
ax.bar(x,supported,label='Supported answer',color='#2e728b');ax.bar(x,unsupported,bottom=supported,label='Unsupported answer',color='#c48158')
ax.set_xticks(x,labels);ax.set_ylabel('Tasks with an answer (of 160)');ax.set_ylim(0,165);ax.legend(frameon=False,loc='upper right');ax.set_title('Scripted contract exercise — not LLM performance',fontsize=11)
for i,(a,b) in enumerate(zip(supported,unsupported)):
    ax.text(i,a/2,str(a),ha='center',va='center',color='white')
    if b:ax.text(i,a+b/2,str(b),ha='center',va='center',color='white')
fig.tight_layout();save(fig,'contract_results')
fig,ax=plt.subplots(figsize=(8,3.7));ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
box(ax,.02,.65,.26,.22,'32 development tasks\nTune prompts and verify tools')
box(ax,.37,.65,.26,.22,'Freeze protocol\nModels, cases, code, metrics')
box(ax,.72,.65,.26,.22,'160 evaluation tasks\n3 arms × 2 repetitions')
arrow(ax,(.28,.76),(.37,.76));arrow(ax,(.63,.76),(.72,.76))
box(ax,.12,.15,.32,.24,'32-case ablations\nRemove one guard at a time','#eff3e6')
box(ax,.56,.15,.32,.24,'32-case model transfer\nShared services versus ECF','#eff3e6')
arrow(ax,(.82,.65),(.72,.39));arrow(ax,(.75,.65),(.28,.39))
ax.text(.5,.03,'Case-level paired analysis; matched requests reuse the same model response.',ha='center',fontsize=9)
save(fig,'evaluation_design')
if (ROOT/'results/main_summary.json').exists():
    m=json.loads((ROOT/'results/main_summary.json').read_text())
    fig,axes=plt.subplots(1,2,figsize=(8,3.5),sharey=True)
    groups=[m['paired_comparisons'],m['paired_by_source']['synthetic'],m['paired_by_source']['uci']]
    for j,(ax,title) in enumerate(zip(axes,['Supported completion','Unsupported answer'])):
        for i,group in enumerate(groups):
            row=group[j];x=row['difference']*100;lo,hi=[v*100 for v in row['ci95']]
            ax.errorbar(x,2-i,xerr=[[x-lo],[hi-x]],fmt='o',capsize=4,color='#2e728b')
        ax.axvline(0,color='#777777',lw=.8,ls='--');ax.set_title(title,fontsize=11)
        ax.set_xlabel('ECF − shared services\n(percentage points)');ax.set_yticks([2,1,0],['Pooled','Synthetic','Public data'])
        ax.set_ylim(-.6,2.6);ax.grid(axis='x',alpha=.15)
    fig.suptitle('Paired case bootstrap: difference and 95% interval',fontsize=11)
    fig.tight_layout();save(fig,'model_results')
