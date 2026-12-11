"""Reference-free runtime progress and explicitly post-execution evaluation."""
import math

def best_update(best, energy):
    if not math.isfinite(energy): raise ValueError('nonfinite solver energy')
    return min(best, energy), 0.0 if not math.isfinite(best) else max(0.,best-energy)

def thresholds(trace, reference):
    result={}
    for tolerance in [.0016,.005,.01,.025,.05]:
        hits=[o for o in trace if abs(o['best_energy']-reference)<=tolerance]
        result[str(tolerance)] = dict(success=bool(hits), first=hits[0] if hits else None,
                                     censored=not bool(hits))
    return result

def pareto(rows):
    return [r for r in rows if not any(s['error']<=r['error'] and s['cost']<=r['cost'] and
            (s['error']<r['error'] or s['cost']<r['cost']) for s in rows)]
