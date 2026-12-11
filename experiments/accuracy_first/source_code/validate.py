"""Chemistry-derived UCJ sampling validation; no scheduling or oracle inputs."""
import json
import math
import time
from pathlib import Path
import numpy as np
import psutil
import ffsim
from pyscf import gto, scf, cc, ao2mo, fci, lib
from qiskit_addon_sqd.fermion import diagonalize_fermionic_hamiltonian

def run():
    lib.num_threads(2)
    out = Path(__file__).resolve().parents[1] / 'results' / 'raw'
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for basis in ['sto-3g', '6-31g']:
        mol = gto.M(atom='H 0 0 0; H 0 0 0.74', basis=basis, verbose=0)
        mf = scf.RHF(mol).run()
        coupled = cc.CCSD(mf).run()
        if not mf.converged or not coupled.converged:
            raise RuntimeError('Reference-state preparation did not converge')
        norb = mf.mo_coeff.shape[1]; nelec = mol.nelec
        h1 = mf.mo_coeff.T @ mf.get_hcore() @ mf.mo_coeff
        h2 = ao2mo.restore(1, ao2mo.kernel(mol, mf.mo_coeff), norb)
        op = ffsim.UCJOpSpinBalanced.from_t_amplitudes(coupled.t2, t1=coupled.t1, n_reps=2)
        vec = ffsim.apply_unitary(ffsim.hartree_fock_state(norb, nelec), op, norb, nelec)
        strings = ffsim.sample_state_vector(vec, norb=norb, nelec=nelec, shots=10000, seed=7)
        bits = np.array([[c == '1' for c in s] for s in strings])
        assert np.all(bits[:, :norb].sum(axis=1) == nelec[1])
        assert np.all(bits[:, norb:].sum(axis=1) == nelec[0])
        start = time.perf_counter()
        result = diagonalize_fermionic_hamiltonian(h1, h2, bits, samples_per_batch=500,
            norb=norb, nelec=nelec, max_iterations=5, seed=7)
        elapsed = time.perf_counter() - start
        # Independent post-execution evaluation; never supplied to SQD.
        ref, _ = fci.direct_spin1.kernel(h1, h2, norb, nelec, ecore=mol.energy_nuc())
        energy = float(result.energy + mol.energy_nuc())
        record = dict(molecule='H2', basis=basis, orbitals=norb, electrons=nelec,
            valid_space=math.comb(norb, nelec[0])*math.comb(norb, nelec[1]),
            shots=len(bits), unique=len(np.unique(bits, axis=0)), energy=energy,
            reference_evaluation_only=float(ref), error_hartree=abs(energy-ref),
            classical_seconds=elapsed, rss_endpoint_bytes=psutil.Process().memory_info().rss,
            sampling='CCSD-amplitude UCJ, fixed-particle-sector ffsim simulation')
        records.append(record)
        print(json.dumps(record), flush=True)
    (out / 'validation.json').write_text(json.dumps(records, indent=2))

if __name__ == '__main__':
    run()
