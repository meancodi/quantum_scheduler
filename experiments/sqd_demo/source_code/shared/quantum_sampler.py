import time
import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

def prepare_circuit(qubits: int, seed: int) -> QuantumCircuit:
    qc = QuantumCircuit(qubits); qc.h(range(qubits))
    rng = np.random.default_rng(seed)
    for q in range(qubits - 1): qc.cx(q, q + 1)
    for q in range(qubits): qc.ry(float(rng.uniform(-.2, .2)), q)
    return qc

def sample(circuit: QuantumCircuit, shots: int, seed: int):
    start = time.perf_counter(); probs = Statevector.from_instruction(circuit).probabilities()
    values = np.random.default_rng(seed).choice(len(probs), size=shots, p=probs)
    n = circuit.num_qubits
    bits = np.array([[(v >> q) & 1 for q in range(n)] for v in values], dtype=np.uint8)
    return bits, time.perf_counter() - start
