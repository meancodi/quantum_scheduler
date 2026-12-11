from dataclasses import dataclass
import numpy as np
from pyscf import ao2mo, fci, gto, scf
from .molecules import MoleculeSpec

@dataclass
class MolecularData:
    spec: MoleculeSpec
    h1: np.ndarray
    h2: np.ndarray
    nuclear_repulsion: float
    reference_energy: float
    n_orbitals: int
    n_alpha: int
    n_beta: int

def prepare_molecule(spec: MoleculeSpec) -> MolecularData:
    mol = gto.M(atom=list(spec.geometry), basis=spec.basis, verbose=0)
    mf = scf.RHF(mol).run(verbose=0)
    mo = mf.mo_coeff
    h1 = mo.T @ mf.get_hcore() @ mo
    h2 = ao2mo.restore(1, ao2mo.kernel(mol, mo), mo.shape[1])
    na = mol.nelectron // 2
    nb = mol.nelectron - na
    ref, _ = fci.direct_spin1.kernel(h1, h2, mo.shape[1], (na, nb), ecore=mol.energy_nuc(), verbose=0)
    return MolecularData(spec, h1, h2, float(mol.energy_nuc()), float(ref), mo.shape[1], na, nb)
