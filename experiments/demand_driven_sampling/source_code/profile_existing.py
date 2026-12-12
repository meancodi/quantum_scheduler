"""Export an actual measured CPU profile from the validated campaign."""
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "experiments" / "chemistry_marginal_progress" / "results" / "validated_v2" / "raw"
OUT = Path(__file__).resolve().parents[1] / "results" / "raw" / "cpu_profile.json"


def main():
    rows = []
    for path in SOURCE.glob("*/status.json"):
        try: row = json.loads(path.read_text())
        except Exception: continue
        task, measurement = row.get("task", {}), row.get("measurement", {})
        if row.get("status") == "completed" and task.get("operation") == "solve" and task.get("name") in {"h2_sto", "h8_sto", "h12_sto"} and task.get("batch") in {500, 2000, 10000}:
            rows.append({"name": task["name"], "dimension": measurement.get("determinant_dimension"), "processors": task.get("threads"), "seconds": measurement.get("classical_seconds"), "source": str(path)})
    grouped = {}
    for row in rows:
        if row["dimension"] is None or row["processors"] is None: continue
        grouped.setdefault((row["name"], row["dimension"], row["processors"]), []).append(row["seconds"])
    medians = [{"name": name, "dimension": dimension, "processors": processors, "median_solver_seconds": statistics.median(values), "repetitions": len(values)} for (name, dimension, processors), values in sorted(grouped.items())]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": "validated_v2 actual measured solves", "rows": medians}, indent=2))
    print(json.dumps({"rows": len(medians), "output": str(OUT)}))


if __name__ == "__main__": main()
