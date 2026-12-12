"""Isolated numerical worker. Thread environment is set by the supervisor."""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path
import numpy as np
import ffsim
from pyscf import gto, scf, cc, ao2mo, fci, lib, mcscf
from qiskit_addon_sqd.fermion import solve_sci, batch_to_ci_strings


def explicit_signature(alpha_strings, beta_strings):
    payload = json.dumps([list(alpha_strings), list(beta_strings)], separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def prepare(task):
    start = time.perf_counter()
    folder = Path(task['cache']); folder.mkdir(parents=True, exist_ok=True)
    mol = gto.M(atom=task['geometry'], basis=task['basis'], verbose=0)
    mf = scf.RHF(mol).run()
    if not mf.converged: raise RuntimeError('SCF not converged')
    full_n = mf.mo_coeff.shape[1]; full_ne = tuple(map(int, mol.nelec))
    active_requested = task.get('active_orbitals')
    if active_requested is None or int(active_requested) >= full_n:
        n = full_n; ne = full_ne
        active_indices = list(range(full_n)); frozen = []
        h1 = mf.mo_coeff.T @ mf.get_hcore() @ mf.mo_coeff
        h2 = ao2mo.restore(1, ao2mo.kernel(mol, mf.mo_coeff), n)
        offset = mol.energy_nuc()
        active_mode = 'full_space'
    else:
        nocc = full_ne[0]
        n = int(active_requested)
        if n < 2 or n % 2:
            raise ValueError('active_orbitals must be an even number >= 2')
        active_occ = min(nocc, n // 2)
        start_orb = max(0, nocc - active_occ)
        if start_orb + n > full_n:
            start_orb = full_n - n
        active_indices = list(range(start_orb, start_orb + n))
        active_occ = sum(index < nocc for index in active_indices)
        if active_occ <= 0:
            raise ValueError('active space contains no occupied frontier orbitals')
        ne = (active_occ, active_occ)
        frozen = list(range(start_orb)) + list(range(start_orb + n, full_n))
        mc = mcscf.CASCI(mf, n, ne)
        h1, offset = mc.get_h1eff()
        h2 = ao2mo.restore(1, mc.get_h2eff(), n)
        active_mode = 'frozen_core_frontier'
    dim = math.comb(n, ne[0]) * math.comb(n, ne[1])
    estimate = 16 * dim * 8 + 512 * 1024**2
    if estimate > task['memory_bytes']: raise MemoryError(f'sector simulation preflight: {estimate} bytes for {dim} determinants')
    coupled = cc.CCSD(mf).run()
    if not coupled.converged: raise RuntimeError('CCSD amplitude preparation failed')
    # Full factorization: do not truncate to two UCJ factors as in the pilot.
    if active_mode == 'full_space':
        t1, t2 = coupled.t1, coupled.t2
    else:
        occupied = [i for i in active_indices if i < full_ne[0]]
        virtual = [i for i in active_indices if i >= full_ne[0]]
        occupied_global = [i for i in occupied]
        virtual_global = [i - full_ne[0] for i in virtual]
        t1 = coupled.t1[np.ix_(occupied_global, virtual_global)]
        t2 = coupled.t2[np.ix_(occupied_global, occupied_global, virtual_global, virtual_global)]
    op = ffsim.UCJOpSpinBalanced.from_t_amplitudes(t2, t1=t1)
    vector = ffsim.apply_unitary(ffsim.hartree_fock_state(n, ne), op, n, ne)
    np.savez(folder/'runtime.npz', h1=h1, h2=h2, offset=offset, norb=n, nelec=ne)
    sampling = []
    progress_path = folder / 'sampling_progress.json'
    progress = {}
    if progress_path.exists():
        try:
            progress = json.loads(progress_path.read_text())
        except json.JSONDecodeError:
            progress = {}
    for seed in task.get('seeds', [7, 11, 19, 23, 31]):
        sample_path = folder / f'samples_{seed}.npy'
        prior = progress.get(str(seed))
        if prior and sample_path.exists():
            existing = np.load(sample_path, mmap_mode='r')
            if existing.shape == (int(task.get('shots', 100000)), 2 * n):
                sampling.append(prior)
                continue
        tick = time.perf_counter()
        strings = ffsim.sample_state_vector(vector, norb=n, nelec=ne, shots=task.get('shots',100000), seed=seed)
        bits = np.array([[c == '1' for c in s] for s in strings], dtype=bool)
        assert np.all(bits[:, :n].sum(1) == ne[1]) and np.all(bits[:, n:].sum(1) == ne[0])
        np.save(sample_path, bits)
        row = dict(seed=seed, seconds=time.perf_counter()-tick, shots=len(bits))
        sampling.append(row)
        progress[str(seed)] = row
        progress_path.write_text(json.dumps(progress, indent=2))
    prep_seconds = time.perf_counter()-start
    # References are saved in a separate evaluation-only artifact.
    if dim <= 1000000:
        solver = fci.direct_spin1.FCI(); solver.conv_tol = 1e-10
        energy, _ = solver.kernel(h1, h2, n, ne, ecore=offset)
        if not solver.converged: raise RuntimeError('FCI reference unconverged')
        reference = dict(energy=float(energy), method='FCI', exact_within_basis=True,
                         space=active_mode)
    else:
        reference = dict(energy=float(coupled.e_tot + coupled.ccsd_t()),
                         method='CCSD(T)', exact_within_basis=False,
                         approximate=True, space='full_molecule_reference_for_active_space')
    (folder/'evaluation.json').write_text(json.dumps(reference))
    occupied_orbitals = [i for i in range(full_n) if i < full_ne[0]]
    gap = float(mf.mo_energy[full_ne[0]] - mf.mo_energy[full_ne[0] - 1]) if full_ne[0] < full_n else None
    return dict(norb=n, nelec=list(ne), qubits=2*n, valid_space=dim, statevector_bytes=16*dim,
                estimated_working_bytes=estimate, preparation_seconds=prep_seconds, sampling=sampling,
                basis=task['basis'], geometry=task['geometry'], active_mode=active_mode,
                total_electrons=list(full_ne), total_orbitals=full_n,
                active_electrons=list(ne), active_orbitals=n,
                active_indices=active_indices, frozen_orbitals=frozen,
                hartree_fock_orbital_gap=gap, memory_limit_bytes=task['memory_bytes'])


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


def solve_explicit_subspace(task):
    post_start = time.perf_counter()
    data = np.load(task['cache'] + '/runtime.npz')
    n = int(data['norb']); ne = tuple(map(int, data['nelec']))
    alpha = tuple(sorted(set(map(int, task['alpha_strings']))))
    beta = tuple(sorted(set(map(int, task['beta_strings']))))
    dimension = len(alpha) * len(beta)
    signature = explicit_signature(alpha, beta)
    if dimension != int(task['expected_dimension']):
        raise ValueError('explicit determinant dimension mismatch')
    if signature != task['expected_signature']:
        raise ValueError('explicit subspace signature mismatch')
    if n > 63:
        raise ValueError('Signed integer CI representation supports at most 63 orbitals')
    if any(value.bit_count() != ne[1] for value in alpha):
        raise ValueError('alpha CI strings violate the validated first-spin particle number')
    if any(value.bit_count() != ne[0] for value in beta):
        raise ValueError('beta CI strings violate the validated second-spin particle number')
    a = np.asarray(alpha, dtype=np.int64)
    b = np.asarray(beta, dtype=np.int64)
    post_seconds = time.perf_counter() - post_start
    before = time.process_time(); start = time.perf_counter()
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
    seconds = time.perf_counter() - start; cpu = time.process_time() - before
    actual_threads = int(lib.num_threads())
    return {
        'energy': float(result.energy + data['offset']),
        'classical_seconds': seconds, 'postprocessing_seconds': post_seconds,
        'cpu_seconds': cpu, 'processor_seconds': seconds * task['threads'],
        'utilization_percent': 100 * cpu / seconds if seconds else 0.0,
        'determinant_dimension': dimension, 'subspace_signature': signature,
        'actual_pyscf_threads': actual_threads, 'convergence': convergence[0],
        'occupations': [o.tolist() for o in result.orbital_occupancies],
        'residual': None, 'convergence_note': 'Explicit determinant strings',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('task'); args=parser.parse_args()
    task = json.loads(Path(args.task).read_text()); lib.num_threads(task['threads'])
    if task['operation'] == 'prepare':
        result = prepare(task)
    elif task['operation'] == 'solve':
        result = solve(task)
    elif task['operation'] == 'solve_explicit_subspace':
        result = solve_explicit_subspace(task)
    else:
        raise ValueError(f"unsupported worker operation: {task['operation']}")
    Path(task['output']).write_text(json.dumps(result, indent=2))
