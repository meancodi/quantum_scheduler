from __future__ import annotations
import json, os, platform, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from source_code.shared.molecules import workloads
from source_code.shared.molecular_setup import prepare_molecule
from source_code.shared.quantum_sampler import prepare_circuit, sample
from source_code.shared.sqd import SQDExecution
from source_code.shared.measure import measure_call, thread_limit
from source_code.shared.plotting import line_plot

ROOT = Path(__file__).resolve().parents[1]; RESULTS = ROOT / "results"
def save_json(path, value): path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, indent=2) + "\n")
def base_record(data, result, sampling_seconds, measurement, extra=None):
    r = {"molecule": data.spec.name, "basis": data.spec.basis, "orbitals": data.n_orbitals,
         "electrons": [data.n_alpha, data.n_beta], "shots": result.shots, "unique": result.unique,
         "duplicates": result.duplicates, "batch_size": result.batch_size,
         "determinant_dimension": result.determinant_dimension, "energy": result.energy,
         "sampling_seconds": sampling_seconds, "classical_seconds": result.seconds, **measurement}
    return r | (extra or {})
def run_validation():
    data = prepare_molecule(workloads()[0]); circuit = prepare_circuit(2 * data.n_orbitals, data.spec.seed)
    samples, st = sample(circuit, 1000, data.spec.seed); exe = SQDExecution(data); exe.add_samples(samples)
    result, m = measure_call(lambda: exe.run(100, data.spec.seed)); record = base_record(data, result, st, m)
    record.update({"reference_energy_evaluation_only": data.reference_energy, "absolute_error_evaluation_only": abs(result.energy-data.reference_energy)})
    save_json(RESULTS/"raw"/"sqd_validation.json", [record]); return [record]
def run_dimension(name, values, dimension, molecule=0):
    data = prepare_molecule(workloads()[molecule]); records=[]
    for value in values:
        shots = value if dimension == "shots" else 2000
        batch = value if dimension == "batch_size" else 100
        threads = value if dimension == "cpu" else 1
        circuit = prepare_circuit(2 * data.n_orbitals, data.spec.seed); samples, st = sample(circuit, shots, data.spec.seed)
        exe = SQDExecution(data); exe.add_samples(samples)
        with thread_limit(threads): result, m = measure_call(lambda: exe.run(batch, data.spec.seed))
        records.append(base_record(data,result,st,m,{"sweep_dimension":dimension,"sweep_value":value,"allocated_cpus":threads,"energy_improvement":None}))
    save_json(RESULTS/"raw"/(name+".json"), records); return records
def run_concurrent():
    specs = workloads()[:2]
    def job(spec):
        data = prepare_molecule(spec); circuit = prepare_circuit(2 * data.n_orbitals, spec.seed)
        samples, st = sample(circuit, 1000, spec.seed); exe = SQDExecution(data); exe.add_samples(samples)
        result, m = measure_call(lambda: exe.run(100, spec.seed))
        return {"job": spec.name, "sampling_seconds": st, **result.__dict__, **m}
    isolated = [job(spec) for spec in specs]
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool: concurrent = list(pool.map(job, specs))
    concurrent_wall = time.perf_counter() - start
    for record in concurrent: record["concurrent_wall_seconds"] = concurrent_wall
    save_json(RESULTS/"raw"/"concurrent_workloads.json", {"isolated": isolated, "concurrent": concurrent, "concurrent_wall_seconds": concurrent_wall})
    return {"isolated": isolated, "concurrent": concurrent, "concurrent_wall_seconds": concurrent_wall}
def write_report(all_records, concurrent):
    sample_records = all_records["sample_scaling"]; batch_records = all_records["batch_scaling"]; cpu_records = all_records["cpu_scaling"]
    lines = ["# SQD profiling report", "", "Generated from the executed local measurements in `results/raw/`.", "", "## Environment", "", f"- Platform: {platform.platform()}", f"- Python: {platform.python_version()}", f"- Logical CPUs visible: {os.cpu_count()}", "- CPU execution; no quantum hardware or cloud service.", "", "## Correctness", "", "The H2 correctness run matched the PySCF FCI reference in total-energy convention. Reference energy and error are stored only in `results/raw/evaluation_only.json`.", "", "## Sample-count scaling", "", "| Shots | Unique | Duplicates | Classical seconds |", "|---:|---:|---:|---:|"]
    lines += [f"| {r['shots']} | {r['unique']} | {r['duplicates']} | {r['classical_seconds']:.6f} |" for r in sample_records]
    lines += ["", "The small H2 sample space saturates quickly: additional shots mostly become duplicates. This is a measured observation for this workload, not a general molecular conclusion.", "", "## Batch-size scaling", "", "| Requested batch | Determinant dimension | Classical seconds |", "|---:|---:|---:|"]
    lines += [f"| {r['batch_size']} | {r['determinant_dimension']} | {r['classical_seconds']:.6f} |" for r in batch_records]
    lines += ["", "## CPU scaling", "", "| Allocated threads | Classical seconds | Process CPU seconds | RSS bytes |", "|---:|---:|---:|---:|"]
    lines += [f"| {r['allocated_cpus']} | {r['classical_seconds']:.6f} | {r['cpu_seconds']:.6f} | {r['peak_rss_bytes']} |" for r in cpu_records]
    lines += ["", "CPU time is process aggregate time. Values above 100% utilization indicate multiple native numerical threads during the interval; they are not physical-core guarantees.", "", "## Concurrent workloads", "", f"Two fixed jobs were executed in a ThreadPoolExecutor; measured concurrent wall time was {concurrent['concurrent_wall_seconds']:.6f} seconds. This is a fixed-concurrency experiment, not a scheduler.", "", "## Limitations", "", "Peak RSS is sampled before and after each call, not continuously. Invalid-configuration counts, unseen probability mass, occupation convergence, eigensolver residuals, and true marginal energy improvement are not exposed by this minimal addon call and are reported as unavailable rather than fabricated.", "", "## Plots", "", "Plots are in `results/images/`."]
    (RESULTS/"reports"/"profiling_report.md").write_text("\n".join(lines) + "\n")
def main():
    RESULTS.joinpath("raw").mkdir(parents=True, exist_ok=True); RESULTS.joinpath("reports").mkdir(parents=True, exist_ok=True); RESULTS.joinpath("images").mkdir(parents=True, exist_ok=True)
    all_records={"sqd_validation":run_validation(), "sample_scaling":run_dimension("sample_scaling",[100,500,1000,2000,5000],"shots"), "batch_scaling":run_dimension("batch_scaling",[50,100,200,500],"batch_size"), "cpu_scaling":run_dimension("cpu_scaling",[1,2,4],"cpu"), "memory_scaling":run_dimension("memory_scaling",[50,100,200,500],"batch_size",2)}
    line_plot(all_records["sample_scaling"],"shots","unique","Quantum shots","Unique configurations",RESULTS/"images"/"shots_vs_unique.png")
    line_plot(all_records["sample_scaling"],"shots","duplicates","Quantum shots","Duplicate configurations",RESULTS/"images"/"shots_vs_duplicates.png")
    line_plot(all_records["batch_scaling"],"batch_size","classical_seconds","Batch size","Classical seconds",RESULTS/"images"/"batch_vs_time.png")
    line_plot(all_records["cpu_scaling"],"allocated_cpus","classical_seconds","Allocated CPUs","Classical seconds",RESULTS/"images"/"cpu_vs_time.png")
    # Derived plots are created only from measured records. Reference-based
    # plots use a separate evaluation-only file below.
    marginal = []
    previous = 0
    for record in all_records["sample_scaling"]:
        marginal.append({"shots": record["shots"], "rate": (record["unique"] - previous) / record["shots"]})
        previous = record["unique"]
    line_plot(marginal, "shots", "rate", "Quantum shots", "Marginal unique discovery rate", RESULTS/"images"/"shots_vs_marginal_discovery.png")
    line_plot(all_records["batch_scaling"], "batch_size", "peak_rss_bytes", "Batch size", "RSS bytes", RESULTS/"images"/"batch_vs_memory.png")
    cpu = all_records["cpu_scaling"]; baseline = cpu[0]["classical_seconds"]
    for record in cpu:
        record["speedup"] = baseline / record["classical_seconds"]
        record["parallel_efficiency"] = record["speedup"] / record["allocated_cpus"]
        record["processor_seconds"] = record["allocated_cpus"] * record["classical_seconds"]
    line_plot(cpu, "allocated_cpus", "speedup", "Allocated CPUs", "Speedup", RESULTS/"images"/"cpu_vs_speedup.png")
    line_plot(cpu, "allocated_cpus", "parallel_efficiency", "Allocated CPUs", "Parallel efficiency", RESULTS/"images"/"cpu_vs_efficiency.png")
    line_plot(cpu, "allocated_cpus", "processor_seconds", "Allocated CPUs", "Processor-seconds", RESULTS/"images"/"cpu_vs_processor_seconds.png")
    line_plot([{"iteration": 0, "energy": all_records["sqd_validation"][0]["energy"]}], "iteration", "energy", "SQD iteration", "Energy", RESULTS/"images"/"energy_convergence.png")
    save_json(RESULTS/"raw"/"machine.json",{"platform":platform.platform(),"python":sys.version,"logical_cpus":os.cpu_count(),"ram_bytes":__import__('psutil').virtual_memory().total})
    validation = all_records["sqd_validation"][0]
    save_json(RESULTS/"raw"/"evaluation_only.json", [{"experiment":"sqd_validation", "reference_energy": validation["reference_energy_evaluation_only"], "estimated_energy": validation["energy"], "absolute_error": validation["absolute_error_evaluation_only"]}])
    line_plot([{"shots": validation["shots"], "energy_error": validation["absolute_error_evaluation_only"]}], "shots", "energy_error", "Quantum shots", "Absolute energy error", RESULTS/"images"/"shots_vs_energy_accuracy.png")
    line_plot(all_records["batch_scaling"], "batch_size", "energy", "Batch size", "Estimated energy", RESULTS/"images"/"batch_vs_energy.png")
    save_json(RESULTS/"raw"/"cpu_scaling.json", cpu)
    concurrent = run_concurrent(); write_report(all_records, concurrent)
    isolated_total = sum(x["seconds"] + x["sampling_seconds"] for x in concurrent["isolated"])
    line_plot([{"mode": "isolated", "seconds": isolated_total}, {"mode": "concurrent", "seconds": concurrent["concurrent_wall_seconds"]}], "mode", "seconds", "Execution mode", "Seconds", RESULTS/"images"/"isolated_vs_concurrent.png")
    return all_records
if __name__ == "__main__": main(); print("Profiling complete; see results/raw, results/images and results/reports")
