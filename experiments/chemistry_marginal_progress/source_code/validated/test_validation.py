import json
import unittest
from .metrics import best_update, thresholds, pareto
from .supervisor import OUT

class ValidationTests(unittest.TestCase):
    def test_deterioration_not_rewarded(self):
        self.assertEqual(best_update(-10.,-9.),(-10.,0.))
        self.assertAlmostEqual(best_update(-10.,-10.2)[1],.2)

    def test_censoring(self):
        result=thresholds([dict(best_energy=-1.,shots=100)],-1.1)
        self.assertTrue(result['0.0016']['censored'])
        self.assertIsNone(result['0.0016']['first'])

    def test_pareto(self):
        self.assertEqual(len(pareto([dict(error=1,cost=1),dict(error=2,cost=2)])),1)

    def test_actual_small_energy_validation(self):
        from .models import load_solves
        rows=load_solves()
        for name in ['h2_sto','h2_631']:
            record=next(r for r in rows if r['status']=='completed' and r['task']['operation']=='solve' and r['task']['name']==name and r['task']['shots']==100000)
            ref=json.loads((OUT/'checkpoints'/name/'evaluation.json').read_text())
            self.assertLess(abs(record['measurement']['energy']-ref['energy']),1e-8)
            self.assertEqual(record['measurement']['invalid'],0)
            self.assertGreater(record['measurement']['determinant_dimension'],record['measurement']['unique'])

    def test_bit_order_and_large_integer(self):
        import numpy as np
        from qiskit_addon_sqd.fermion import batch_to_ci_strings
        bits=np.zeros((1,80),dtype=bool); bits[0,0]=True; bits[0,79]=True
        alpha,beta=batch_to_ci_strings(bits,40)
        self.assertEqual(int(alpha[0]),1)
        self.assertEqual(int(beta[0]),1<<39)

    def test_nonfinite_energy(self):
        with self.assertRaises(ValueError): best_update(-1.,float('nan'))

    def test_checkpoint_resume_does_not_execute(self):
        import tempfile,hashlib
        from pathlib import Path
        from unittest.mock import patch
        from . import supervisor
        task=dict(operation='solve',name='cached',threads=1)
        key=hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()[:16]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); directory=root/'raw'/key; directory.mkdir(parents=True)
            saved=dict(status='completed',wall_seconds=12.5)
            (directory/'status.json').write_text(json.dumps(saved))
            with patch.object(supervisor,'OUT',root),patch.object(supervisor.subprocess,'Popen',side_effect=AssertionError('must resume')):
                self.assertEqual(supervisor.execute(task),saved)

if __name__=='__main__': unittest.main()
