from dataclasses import dataclass

@dataclass(frozen=True)
class MoleculeSpec:
    name: str
    geometry: tuple[tuple[str, tuple[float, float, float]], ...]
    basis: str = "sto-3g"
    seed: int = 7

def workloads():
    return [
        MoleculeSpec("H2_0.74A", (("H", (0,0,0)), ("H", (0,0,0.74))), seed=7),
        MoleculeSpec("H2_1.40A", (("H", (0,0,0)), ("H", (0,0,1.40))), seed=11),
        MoleculeSpec("LiH", (("Li", (0,0,0)), ("H", (0,0,1.60))), seed=13),
        MoleculeSpec("BeH2", (("Be", (0,0,0)), ("H", (0,0,1.30)), ("H", (0,0,-1.30))), seed=17),
        MoleculeSpec("H2O", (("O", (0,0,0)), ("H", (0.76,0,0.59)), ("H", (-0.76,0,0.59))), seed=19),
        MoleculeSpec("N2", (("N", (0,0,0)), ("N", (0,0,1.10))), seed=23),
    ]
