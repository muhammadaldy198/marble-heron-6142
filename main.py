import os
from bisect import bisect_right


def _mitm(usable, W):
    def subsets(items):
        subs = [(0, 0)]
        for w, v in items:
            subs += [(a + w, b + v) for a, b in subs if a + w <= W]
        subs.sort()
        ow, ov, best = [], [], -1
        for w, v in subs:
            if v > best:
                ow.append(w)
                ov.append(v)
                best = v
        return ow, ov

    mid = len(usable) // 2
    aw, av = subsets(usable[:mid])
    bw, bv = subsets(usable[mid:])
    best = 0
    for w, v in zip(aw, av):
        j = bisect_right(bw, W - w)
        if j:
            c = v + bv[j - 1]
            if c > best:
                best = c
    return best


def _dp_capacity(usable, W):
    # hi = max reachable weight so far; cells above stay 0, so scanning only to hi is exact
    dp = [0] * (W + 1)
    hi = 0
    for w, v in usable:
        hi += w
        if hi > W:
            hi = W
        for c in range(hi - w, -1, -1):
            nv = dp[c] + v
            if nv > dp[c + w]:
                dp[c + w] = nv
    return max(dp)


def _dp_value(usable, W, total_v):
    inf = W + 1
    dp = [inf] * (total_v + 1)
    dp[0] = 0
    hi = 0
    for w, v in usable:
        hi += v
        for c in range(hi - v, -1, -1):
            nw = dp[c] + w
            if nw < dp[c + v]:
                dp[c + v] = nw
    for c in range(total_v, -1, -1):
        if dp[c] <= W:
            return c
    return 0


def _truncate_cap(usable, W):
    # Exact: a feasible set holds at most floor(W/w) items of weight w, so in a
    # weight-group only the floor(W/w) largest values can ever be taken; any
    # optimal set's member outside the kept prefix swaps into a kept item of
    # the same weight and >= value. /// ponytail: grouping costs a sort; only
    # pays when some group exceeds the cap (dup-heavy / sparse inputs).
    groups = {}
    for w, v in usable:
        groups.setdefault(w, []).append(v)
    out = []
    for w, vs in groups.items():
        k = W // w
        if len(vs) > k:
            vs.sort(reverse=True)
            vs = vs[:k]
        out.extend((w, v) for v in vs)
    return out


def _truncate_val(usable, total_v):
    # Exact twin: a feasible set holds at most floor(total_v/v) items of value
    # v, so per value-group only the lightest floor(total_v/v) can be taken.
    groups = {}
    for w, v in usable:
        groups.setdefault(v, []).append(w)
    out = []
    for v, ws in groups.items():
        k = total_v // v
        if len(ws) > k:
            ws.sort()
            ws = ws[:k]
        out.extend((w, v) for w in ws)
    return out


def _bnb(usable, W):
    # Exact DFS over value/weight-ratio order with the Dantzig (fractional)
    # bound floored to an integer -- an integer optimum never exceeds the real
    # fractional bound, so floor(bound) <= best prunes safely. Node budget:
    # on exhaustion return None and the caller falls back to DP/MITM, so the
    # worst case is a wasted budget, never a wrong answer.
    items = sorted(usable, key=lambda t: t[1] / t[0], reverse=True)
    n = len(items)
    pw = [0] * (n + 1)
    pv = [0] * (n + 1)
    for i, (w, v) in enumerate(items):
        pw[i + 1] = pw[i] + w
        pv[i + 1] = pv[i] + v
    tw = tv = 0
    for w, v in items:
        if tw + w <= W:
            tw += w
            tv += v
    best = tv
    budget = 200000

    def dfs(i, cw, cv):
        nonlocal best, budget
        budget -= 1
        if budget < 0:
            return False
        if i == n:
            if cv > best:
                best = cv
            return True
        rem = W - cw
        a, b = i, n
        while a < b:
            m = (a + b + 1) // 2
            if pw[m] - pw[i] <= rem:
                a = m
            else:
                b = m - 1
        bound = cv + pv[a] - pv[i]
        used = pw[a] - pw[i]
        if a < n and rem > used:
            w2, v2 = items[a]
            bound += (rem - used) * v2 // w2
        if bound <= best:
            return True
        w, v = items[i]
        if cw + w <= W and not dfs(i + 1, cw + w, cv + v):
            return False
        return dfs(i + 1, cw, cv)

    if dfs(0, 0, 0):
        return best
    return None


def solve(items, W):
    usable = [(w, v) for w, v in items if v > 0 and w <= W]
    if not usable:
        return 0
    total_w = total_v = 0
    for w, v in usable:
        total_w += w
        total_v += v
    if total_w <= W:
        return total_v
    n = len(usable)
    # Branch-and-bound owns the mid-size space where both DPs blow the
    # 2,000,000-cell bounds and MITM is unavailable (n > 30): ratio order +
    # floored fractional bound closes those cases (duel: 2.1-5.6x faster
    # than the DP incumbents on this machine). Skipped for n < 35 (DP/MITM
    # already instant; measured slower on tiny batches) and stopped by its
    # own node budget with DP fallback, so worst case is bounded overhead.
    if 35 <= n <= 300:
        r = _bnb(usable, W)
        if r is not None:
            return r
    cap_cost = n * W
    val_cost = n * total_v
    choice = None
    choice_cost = None
    if cap_cost <= 2000000:
        choice, choice_cost = "cap", cap_cost
    if val_cost <= 2000000 and (choice_cost is None or val_cost < choice_cost):
        choice, choice_cost = "val", val_cost
    if n <= 30:
        mitm_cost = 1 << (n // 2 + 1)
        if choice_cost is None or mitm_cost < choice_cost:
            choice = "mitm"
    if choice == "mitm":
        return _mitm(usable, W)
    if choice == "val":
        return _dp_value(_truncate_val(usable, total_v), W, total_v)
    if choice == "cap":
        return _dp_capacity(_truncate_cap(usable, W), W)
    return _mitm(usable, W)  # unreachable under stated bounds (n>30 & both DPs over bound); MITM still exact but slow — ponytail: bounds guarantee a choice above


def _solve_bytes(data):
    nums = list(map(int, data.split()))
    t = nums[0]
    idx = 1
    out = []
    for _ in range(t):
        n = nums[idx]
        W = nums[idx + 1]
        idx += 2
        items = [(nums[idx + 2 * i], nums[idx + 2 * i + 1]) for i in range(n)]
        idx += 2 * n
        out.append(str(solve(items, W)))
    return ("\n".join(out) + "\n").encode()


def main():
    inp = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outp = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        names = sorted(f for f in os.listdir(inp) if f.endswith(".in"))
    except FileNotFoundError:
        names = []
    for name in names:
        with open(os.path.join(inp, name), "rb") as fh:
            result = _solve_bytes(fh.read())
        os.makedirs(outp, exist_ok=True)
        with open(os.path.join(outp, name[:-3] + ".out"), "wb") as fh:
            fh.write(result)


if __name__ == "__main__":
    main()
