import unittest
from .events import simulate

MODEL={'cost_beta':[0,0,0,0],'gain_beta':[1,1]}
def measurement(name,action):
    return dict(energy=-1-action[1]*.01,classical_seconds=2.,unseen_mass=.1,convergence=True)

class EventTests(unittest.TestCase):
    def run_case(self, **kwargs):
        return simulate([('a',0,((100,25,2),(1000,50,2))),('b',0,((100,25,2),(1000,50,2)))],measurement,MODEL,**kwargs)

    def test_conservation_and_dependencies(self):
        r=self.run_case(cpus=2,memory=1024**3)
        for kind in ['quantum','classical']:
            intervals=sorted((x['start'],x['end']) for x in r['timeline'] if x['kind']==kind)
            self.assertTrue(all(b<=c for (_,b),(c,_) in zip(intervals,intervals[1:])))
        for job in r['jobs']:
            for h in job['history']:
                quantum=[x for x in r['timeline'] if x['kind']=='quantum' and x['job']==job['name'] and x['end']<=h['start']]
                self.assertTrue(quantum)
            self.assertTrue(job['history'])
            self.assertNotEqual(job['reason'],'converged')

    def test_known_makespan(self):
        r=simulate([('a',0,((100,25,1),)),('b',0,((100,25,1),))],measurement,MODEL,cpus=2,shot_cost=.01,overhead=0)
        self.assertEqual(r['makespan'],4.)

    def test_staggered_arrivals(self):
        r=simulate([('a',5,((100,25,1),))],measurement,MODEL)
        self.assertGreaterEqual(min(x['start'] for x in r['timeline']),5)

    def test_reference_isolation_and_reproducibility(self):
        import inspect
        from . import events, models
        self.assertNotIn('evaluation.json',inspect.getsource(events)+inspect.getsource(models))
        a,b=self.run_case(),self.run_case()
        self.assertEqual(a['jobs'],b['jobs'])

    def test_nonconverged_not_rewarded(self):
        def bad(*args): return dict(energy=-100,classical_seconds=1,convergence=False)
        r=simulate([('a',0,((100,25,1),))],bad,MODEL)
        self.assertEqual(r['jobs'][0]['history'],[])
        self.assertEqual(r['jobs'][0]['reason'],'solver_unconverged')

    def test_global_priority(self):
        r=simulate([('a',0,((100,25,1),)),('b',0,((10000,500,1),))],measurement,MODEL)
        self.assertEqual(r['timeline'][0]['job'],'b')

    def test_memory_block(self):
        r=self.run_case(memory=1)
        self.assertTrue(all(j['reason']=='insufficient_resources' for j in r['jobs']))

    def test_exhausted_subspace_not_repeated(self):
        def full(*args): return dict(energy=-1.,classical_seconds=1,unseen_mass=0,selected=2,unique=2)
        r=simulate([('a',0,((100,25,1),(100,50,1)))],full,MODEL,policy='fifo')
        self.assertEqual(len(r['jobs'][0]['history']),1)

    def test_policy_scores(self):
        from .strategies import SCORERS
        self.assertEqual(len(SCORERS),7)
        for name,score in SCORERS.items():
            self.assertTrue(__import__('math').isfinite(score((100,25,2),100,.001,1.,2.,1.,.00001)))

if __name__=='__main__': unittest.main()
