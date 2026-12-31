import copy,json,random,unittest
from itertools import product
from unittest.mock import patch
from pathlib import Path
from rhoweave.engine import Model,ModelError,LimitError,Session,graph,synthesize,verify,export_policy
BASE=Path(__file__).resolve().parents[1]/'examples'
def model(n): return Model.parse(json.loads((BASE/(n+'.json')).read_text()))
class Tests(unittest.TestCase):
    def test_gov(self):
        m=model('rhogov'); c=synthesize(m); s=Session(m,c,'start'); self.assertEqual(s.allowed(),['pin-finalized']); s.step('pin-finalized','pinned'); s.step('read-at-pin','coherent'); self.assertTrue(s.done)
    def test_qos(self):
        m=model('quantum-os'); c=synthesize(m); s=Session(m,c,'unknown'); self.assertEqual(s.allowed(),['refresh']); s.step('refresh','committed'); self.assertEqual(s.allowed(),['commit-local']); s.step('commit-local','decision'); self.assertTrue(s.done)
    def test_timeout(self):
        m=model('quantum-os'); s=Session(m,synthesize(m),'unknown'); s.step('refresh','retry-exhausted'); s.step('defer','deferred'); self.assertTrue(s.done)
    def test_council_consent_recovery_and_exit(self):
        council = model("rhogov-council-consent")
        certificate = synthesize(council)
        self.assertEqual(certificate["status"], "WIN")
        verify(council, certificate)
        for observations in (
            ("withdrawal-observed", "dissent-forked"),
            ("consent-observed", "withdrawal-observed", "dissent-forked"),
            ("consent-observed", "voluntary-vote-recorded"),
        ):
            with self.subTest(observations=observations):
                session = Session(council, certificate, "recovery-pending")
                actions = ["refresh-consent"]
                if observations[0] == "consent-observed":
                    actions.append("record-if-still-consenting")
                if observations[-1] == "dissent-forked":
                    actions.append("fork-dissent")
                for action, observation in zip(actions, observations):
                    self.assertEqual(session.allowed(), [action])
                    session.step(action, observation)
                self.assertTrue(session.done)
    def test_partition(self):
        m=model('partition'); c=synthesize(m); self.assertEqual(c['status'],'NO_POLICY'); verify(m,c)
    def test_denied(self):
        m=model('rhogov'); s=Session(m,synthesize(m),'start'); self.assertRaises(ModelError,s.step,'read-latest','mixed')
    def test_unexpected(self):
        m=model('rhogov'); s=Session(m,synthesize(m),'start'); self.assertRaises(ModelError,s.step,'pin-finalized','bogus'); self.assertEqual(s.allowed(),[]); self.assertFalse(s.done)
    def test_tamper(self):
        m=model('rhogov'); c=synthesize(m); c['nodes'][0]['rank']=999; self.assertRaises(ModelError,verify,m,c)
    def test_binding(self):
        self.assertRaises(ModelError,verify,model('quantum-os'),synthesize(model('rhogov')))
    def test_coverage(self):
        m=model('rhogov'); c=synthesize(m); c['nodes'].pop(); self.assertRaises(ModelError,verify,m,c)
    def test_limit(self): self.assertRaises(LimitError,synthesize,model('rhogov'),1)
    def test_random_against_synchronous_reference(self):
        rng=random.Random(72)
        for trial in range(300):
            states={str(i):{'observation':str(rng.randrange(3)),'safe':True,'goal':False} for i in range(5)}
            states['4'].update(observation='goal',goal=True); states['3'].update(safe=False)
            edges=[[str(i),a,str(j)] for i in range(4) for a in ('a','b','c') for j in range(5) if rng.random()<.18]
            m=Model.parse({'name':str(trial),'states':states,'initial':['0','1'],'transitions':edges}); _,g=graph(m)
            ref={b:0 for b in g if m.goal(b)}
            while True:
                new={b:1+min(max(ref[d] for d in o.values()) for o in acts.values() if all(d in ref for d in o.values())) for b,acts in g.items() if b not in ref and any(all(d in ref for d in o.values()) for o in acts.values())}
                if not new: break
                ref.update(new)
            c=synthesize(m); verify(m,c); self.assertEqual({tuple(n['belief']):n['rank'] for n in c['nodes'] if n['rank'] is not None},ref)
    def test_all_policy_paths_terminate(self):
        for name in ('rhogov','quantum-os','rhogov-council-consent'):
            m=model(name); c=synthesize(m); entries=verify(m,c)
            for b,n in entries.items():
                for a in n['actions']:
                    for d in m.outcomes(b)[a].values(): self.assertLess(entries[d]['rank'],n['rank']); self.assertTrue(m.safe(d))
    def test_missing_action_in_hidden_state(self):
        m=Model.parse({'name':'partial','states':{'a':{'observation':'x','safe':True,'goal':False},'b':{'observation':'x','safe':True,'goal':False},'g':{'observation':'g','safe':True,'goal':True}},'initial':['a','b'],'transitions':[['a','go','g']]}); self.assertEqual(synthesize(m)['status'],'NO_POLICY')
    def test_model_input_is_copied(self):
        raw=json.loads((BASE/'rhogov.json').read_text()); m=Model.parse(raw); raw['states'].clear(); self.assertEqual(synthesize(m)['status'],'WIN')
    def test_session_copies_certificate_and_model(self):
        m=model('rhogov'); c=synthesize(m); s=Session(m,c,'start'); c['nodes'].clear(); self.assertEqual(s.allowed(),['pin-finalized']); s.step('pin-finalized','pinned'); self.assertEqual(s.allowed(),['read-at-pin'])
    def test_model_digest_cannot_be_reused_after_nested_edits(self):
        raw={'name':'binding','states':{
            's':{'observation':'start','safe':True,'goal':False},
            'g':{'observation':'done','safe':True,'goal':True}},
            'initial':['s'],'transitions':[['s','go','g']]}
        m=Model.parse(raw); cert=synthesize(m); original=export_policy(m,cert)
        # Before freezing the nested graph, changing only this label passed
        # certificate verification and changed exported policy with the old hash.
        with self.assertRaises(TypeError): m.states['s']['observation']='mutated'
        with self.assertRaises(TypeError): m.edges['s']['go']=('s',)
        with self.assertRaises(TypeError): m.states['s']={}
        self.assertEqual(export_policy(m,cert),original)
        raw['states']['s']['observation']='mutated'
        changed=Model.parse(raw)
        self.assertNotEqual(m.digest,changed.digest)
        with self.assertRaises(ModelError):verify(changed,cert)
    def test_concrete_expansion_budget_counts_collapsed_observations(self):
        # Four concrete destination visits collapse to one observation arc.
        raw={'name':'work','states':{
            's0':{'observation':'s','safe':True,'goal':False},
            's1':{'observation':'s','safe':True,'goal':False},
            'g0':{'observation':'g','safe':True,'goal':True},
            'g1':{'observation':'g','safe':True,'goal':True}},
            'initial':['s0','s1'],'transitions':[[s,'go',g] for s in ('s0','s1') for g in ('g0','g1')]}
        m=Model.parse(raw)
        with patch('rhoweave.engine.MAX_EXPANSIONS',3):
            with self.assertRaisesRegex(LimitError,'concrete transition'):synthesize(m)
        with patch('rhoweave.engine.MAX_EXPANSIONS',4):
            self.assertEqual(synthesize(m)['status'],'WIN')
    def test_invalid_python_belief_limit(self):
        for limit in (True,0,10001):
            with self.subTest(limit=limit),self.assertRaises(ModelError):graph(model('rhogov'),limit)
    def test_exhaustive_three_state_against_independent_bellman_oracle(self):
        # Two nonterminal states, two actions; every subset of 3 targets per
        # source/action (8^4 = 4,096 transition relations), under both fully
        # observed and indistinguishable initial states. Oracle explores raw
        # relation independently; no Model.outcomes or solver graph reused.
        concrete=('s0','s1','g')
        actions=('a','b')
        subsets=[tuple(s for i,s in enumerate(concrete) if mask & (1<<i)) for mask in range(8)]
        cases=0
        for choices in product(subsets, repeat=4):
            relation=dict(zip(product(concrete[:2],actions),choices))
            transitions=[[s,a,d] for (s,a),ds in relation.items() for d in ds]
            for hidden in (False,True):
                obs={'s0':'s','s1':'s' if hidden else 't','g':'g'}
                def partition(values):
                    groups={}
                    for value in set(values): groups.setdefault(obs[value],set()).add(value)
                    return [tuple(sorted(group)) for group in groups.values()]
                roots=partition(concrete[:2]); pending=list(roots); graph_ref={}
                while pending:
                    b=pending.pop()
                    if b in graph_ref: continue
                    graph_ref[b]={}
                    if b==('g',):continue
                    for action in actions:
                        buckets=[relation.get((state,action),()) for state in b]
                        if not all(buckets): continue
                        outcomes=partition(x for bucket in buckets for x in bucket)
                        graph_ref[b][action]=outcomes;pending.extend(outcomes)
                rank={b:0 for b in graph_ref if b==('g',)}
                while True:
                    additions={}
                    for b,opts in graph_ref.items():
                        winning=[1+max(rank[d] for d in ds) for ds in opts.values() if all(d in rank for d in ds)]
                        if b not in rank and winning:additions[b]=min(winning)
                    if not additions:break
                    rank.update(additions)
                raw={'name':'exhaustive','states':{x:{'observation':obs[x],'safe':True,'goal':x=='g'} for x in concrete},
                     'initial':['s0','s1'],'transitions':transitions}
                m=Model.parse(raw);cert=synthesize(m);verify(m,cert)
                actual={tuple(n['belief']):(n['rank'],n['actions']) for n in cert['nodes']}
                expected={b:(rank.get(b),sorted(a for a,ds in opts.items() if b in rank and all(d in rank and rank[d]<rank[b] for d in ds))) for b,opts in graph_ref.items()}
                self.assertEqual(actual,expected)
                self.assertEqual(cert['status'],'WIN' if all(b in rank for b in roots) else 'NO_POLICY')
                cases+=1
        self.assertEqual(cases,8192)
if __name__=='__main__': unittest.main()
