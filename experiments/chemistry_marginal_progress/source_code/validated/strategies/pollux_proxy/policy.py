"""pollux_proxy: policy score only; numerical execution stays shared."""
def score(a, additional, gain, cost, denominator, weight, shot_cost):
    return (gain/.0016)/max(cost*a[2],1e-9)
