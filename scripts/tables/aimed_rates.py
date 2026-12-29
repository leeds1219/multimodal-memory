import sys,json,glob,collections,gzip,bisect
from pathlib import Path
sys.path.insert(0,'/home/rag/scratch/mm_work/run_main'); sys.path.insert(0,'/home/rag/scratch/mm_work/run_main/experiments')
import paths, domains
dom=domains.load(None)
ORE={'iron_ore':('iron_ore','iron'),'gold_ore':('gold_ore','gold'),'redstone_ore':('redstone','redstone'),'diamond_ore':('diamond','diamond')}
LIM={'wooden_pickaxe':17,'stone_pickaxe':39,'iron_pickaxe':75,'diamond_pickaxe':468}
def inv_at(ep):
    inv={}; ts=[]; snaps=[]
    try:
        for l in gzip.open(ep/'trajectory.jsonl.gz','rt'):
            r=json.loads(l)
            if 'inv' in r: ts.append(r['t']); snaps.append(r['inv'])
    except Exception: pass
    ever=[]; cur=set()
    for sn in snaps:
        cur=cur|{k for k,v in sn.items() if v}; ever.append(cur)
    f=lambda t: snaps[max(0,bisect.bisect_right(ts,t)-1)] if snaps else {}
    f.ever=lambda t: ever[max(0,bisect.bisect_right(ts,t)-1)] if ever else set()
    return f
def run(name,pat):
    C={k:collections.Counter() for k in 'ABCE'}; agree=collections.Counter()
    for ep in sorted(glob.glob(pat)):
        if 'crash' in ep: continue
        ep=Path(ep)
        if not (ep/'vlm/turns.jsonl').exists() or not (ep/'vlm/plan.json').exists(): continue
        plan=json.load(open(ep/'vlm/plan.json'))['plan']
        for p_ in plan: p_['item']={'raw_iron':'iron_ore','raw_gold':'gold_ore'}.get(p_['item'],p_['item'])
        ts=dom.turns(ep); bk=dom.broke_kinds(ep) or {}; rv=dom.row_values(ep); G=[dom.turn_gains(t) for t in ts]; inv=inv_at(ep)
        rawt={}
        for l in open(ep/'vlm/turns.jsonl'):
            try: r=json.loads(l); rawt[str(r.get('turn'))]=r
            except: pass
        for i,t in enumerate(ts):
            for k in (bk.get(t['turn']) or {}):
                if k not in ORE: continue
                it,w=ORE[k]
                ok=any(it in G[x] for x in range(max(0,i-1),min(len(ts),i+2)))
                r=rawt.get(str(t['turn']),{}); txt=(str(r.get('thought'))).lower().replace('_',' ')
                A=(w+' ore' in txt) or (w in('redstone','diamond') and w in txt)
                try: sg=plan[int(r.get('subgoal'))]['item']
                except Exception: sg=None
                B= sg==it
                want=sum(p['count'] for p in plan if p['item']==it)
                have=(inv(int(r.get('t0',0))) or {}).get(it,0)
                Cc= want>0 and have<want and (plan.index(next(p for p in plan if p['item']==it)) >= (int(r.get('subgoal')) if str(r.get('subgoal')).isdigit() else 0))
                names=[p['item'] for p in plan]
                later=set(names[names.index(it)+1:]) if it in names else set()
                Ee= it in names and have<want and not (later & inv.ever(int(r.get('t0',0))))
                v=rv.get(t['turn']) or {}; li=v.get('light'); dm=v.get('hand_damage'); held=v.get('held')
                bad=(li is not None and li<10) or (dm is not None and held in LIM and dm>LIM[held])
                res='got' if ok else 'rule' if bad else 'other'
                for key,val in (('A',A),('B',B),('C',Cc),('E',Ee)): C[key][('aim' if val else 'inc')+':'+res]+=1
                agree[(A,Ee)]+=1
    print('==',name)
    for key,lab in (('A','thought names the ore'),('B','current subgoal of own plan is the item'),('C','item is a subgoal not yet passed and held < planned count'),('E','in own plan, held < planned count, nothing later in the plan ever held')):
        c=C[key]; g,rl,o=c['aim:got'],c['aim:rule'],c['aim:other']
        print(f"  {key} {lab}: aimed got/rule/other {g}/{rl}/{o} -> {g}/{g+rl+o} ({100*g/max(g+rl+o,1):.0f}%), rule only {g}/{g+rl}; incidental got/rule/other {c['inc:got']}/{c['inc:rule']}/{c['inc:other']}")
    print('  agreement (A,E):',dict(agree))
run('no memory','results/baseline_plan/*/t_nomem_z2_*/*/[0-9]*/')
run('hand-written','results/ours_handwritten*/*/t_hand_z2_*/*/[0-9]*/')
run('ours','/home/rag/scratch/mm_work/batches/1229-w2/results/ours_t_ours_x2_plan/*/*-o1_[grd]*/*/[0-9]*/')
