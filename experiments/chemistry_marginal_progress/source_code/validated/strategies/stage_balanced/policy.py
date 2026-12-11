"""stage_balanced: policy score only; numerical execution stays shared."""
def score(a, additional, gain, cost, denominator, weight, shot_cost):
    return -abs(additional*shot_cost-cost)
