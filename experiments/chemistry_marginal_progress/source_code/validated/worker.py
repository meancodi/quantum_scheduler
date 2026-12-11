"""Isolated numerical worker. Thread environment is set by the supervisor."""
import argparse
import json
import math
import time
from pathlib import Path
import numpy as np
import ffsim
from pyscf import gto, scf, cc, ao2mo, fci, lib
from qiskit_addon_sqd.fermion import solve_sci, batch_to_ci_strings


def prepare(task):
    start = time.perf_counter()
    folder = Path(task['cache']); folder.mkdir(parents=True, exist_ok=True)
    mol = gto.M(atom=task['geometry'], basis=task['basis'], verbose=0)
    mf = scf.RHF(mol).run()
    if not mf.converged: raise RuntimeError('SCF not converged')
    n = mf.mo_coeff.shape[1]; ne = mol.nelec
    dim = math.comb(n, ne[0]) * math.comb(n, ne[1])
    estimate = 16 * dim * 8 + 512 * 1024**2
    if estimate > task['memory_bytes']: raise MemoryError(f'sector simulation preflight: {estimate} bytes for {dim} determinants')
    coupled = cc.CCSD(mf).run()
    if not coupled.converged: raise RuntimeError('CCSD amplitude preparation failed')
    h1 = mf.mo_coeff.T @ mf.get_hcore() @ mf.mo_coeff
    h2 = ao2mo.restore(1, ao2mo.kernel(mol, mf.mo_coeff), n)
    # Full factorization: do not truncate to two UCJ factors as in the pilot.
    op = ffsim.UCJOpSpinBalanced.from_t_amplitudes(coupled.t2, t1=coupled.t1)
    vector = ffsim.apply_unitary(ffsim.hartree_fock_state(n, ne), op, n, ne)
    np.savez(folder/'runtime.npz', h1=h1, h2=h2, offset=mol.energy_nuc(), norb=n, nelec=ne)
    sampling = []
    for seed in task.get('seeds', [7, 11, 19, 23, 31]):
        tick = time.perf_counter()
        strings = ffsim.sample_state_vector(vector, norb=n, nelec=ne, shots=task.get('shots',100000), seed=seed)
        bits = np.array([[c == '1' for c in s] for s in strings], dtype=bool)
        assert np.all(bits[:, :n].sum(1) == ne[1]) and np.all(bits[:, n:].sum(1) == ne[0])
        np.save(folder/f'samples_{seed}.npy', bits)
        sampling.append(dict(seed=seed, seconds=time.perf_counter()-tick, shots=len(bits)))
    prep_seconds = time.perf_counter()-start
    # References are saved in a separate evaluation-only artifact.
    if dim <= 1000000:
        solver = fci.direct_spin1.FCI(); solver.conv_tol = 1e-10
        energy, _ = solver.kernel(h1, h2, n, ne, ecore=mol.energy_nuc())
        if not solver.converged: raise RuntimeError('FCI reference unconverged')
        reference = dict(energy=float(energy), method='FCI', exact_within_basis=True)
    else:
        reference = dict(energy=float(coupled.e_tot + coupled.ccsd_t()), method='CCSD(T)', exact_within_basis=False)
    (folder/'evaluation.json').write_text(json.dumps(reference))
    return dict(norb=n, nelec=list(ne), qubits=2*n, valid_space=dim, statevector_bytes=16*dim,
                estimated_working_bytes=estimate, preparation_seconds=prep_seconds, sampling=sampling,
                basis=task['basis'], geometry=task['geometry'])


def solve(task):
    post_start=time.perf_counter()
    folder = Path(task['cache'])
    data = np.load(folder/'runtime.npz')
    n = int(data['norb']); ne = tuple(map(int, data['nelec']))
    if n>63: raise ValueError('Signed integer CI representation supports at most 63 orbitals')
    bits = np.load(folder/f"samples_{task['seed']}.npy")[:task['shots']]
    if len(bits)!=task['shots']: raise ValueError('Requested shots exceed the stored pool')
    if not (np.all(bits[:,:n].sum(1)==ne[1]) and np.all(bits[:,n:].sum(1)==ne[0])):
        raise ValueError('Invalid particle-number samples; noisy recovery is not enabled')
    unique, counts = np.unique(bits, axis=0, return_counts=True)
    order = np.argsort(-counts, kind='stable')
    selected = unique[order[:task['batch']]]
    a, b = batch_to_ci_strings(selected, n)
    # PySCF fixed-space solver requires integer-sorted CI strings.
    a, b = np.sort(np.unique(a)), np.sort(np.unique(b))
    post_seconds=time.perf_counter()-post_start
    before = time.process_time(); start = time.perf_counter()
    # Capture the public PySCF convergence state discarded by the addon wrapper.
    original = fci.selected_ci.kernel_fixed_space
    convergence = []
    def observed_kernel(solver, *args, **kwargs):
        answer = original(solver, *args, **kwargs)
        convergence.append(bool(solver.converged))
        return answer
    fci.selected_ci.kernel_fixed_space = observed_kernel
    try:
        result = solve_sci((a, b), data['h1'], data['h2'], n, ne, max_cycle=100, tol=1e-9)
    finally:
        fci.selected_ci.kernel_fixed_space = original
    seconds = time.perf_counter()-start; cpu = time.process_time()-before
    probabilities = counts / len(bits)
    return dict(energy=float(result.energy + data['offset']), classical_seconds=seconds,postprocessing_seconds=post_seconds,
                cpu_seconds=cpu, processor_seconds=seconds*task['threads'],
                utilization_percent=100*cpu/seconds, shots=len(bits), unique=len(unique), invalid=0,
                duplicate_ratio=1-len(unique)/len(bits), selected=len(selected),
                determinant_dimension=len(a)*len(b), coverage=len(unique)/(math.comb(n, ne[0])*math.comb(n, ne[1])),
                unseen_mass=float(np.sum(counts==1)/len(bits)), entropy=float(-np.sum(probabilities*np.log(probabilities))),
                represented_mass=float(counts[order[:task['batch']]].sum()/len(bits)),
                occupations=[o.tolist() for o in result.orbital_occupancies],
                convergence=convergence[0], residual=None, recovered=0,
                convergence_note='Captured PySCF kernel convergence; earlier measurements may have null')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('task'); args=parser.parse_args()
    task = json.loads(Path(args.task).read_text()); lib.num_threads(task['threads'])
    result = prepare(task) if task['operation']=='prepare' else solve(task)
    Path(task['output']).write_text(json.dumps(result, indent=2))
