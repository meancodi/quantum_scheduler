"""cpu_adaptive: policy score only; numerical execution stays shared."""
def score(a, additional, gain, cost, denominator, weight, shot_cost):
    return -a[0]-a[1]*.001-cost*.0001
