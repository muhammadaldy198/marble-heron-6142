# SPDX-License-Identifier: MIT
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
    br = bisect_right
    for w, v in zip(aw, av):
        j = br(bw, W - w)
        if j:
            c = v + bv[j - 1]
            if c > best:
                best = c
    return best


def _dp_capacity(usable, W):
    # hi = max reachable weight so far; cells above stay 0, so scanning only to hi is exact.
    # Descending-loop kernel (duelled vs slice/map form: slice measured slower
    # on cap inputs here, this loop kept).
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
    # Descending-loop kernel (slice/map value form measured a wash here).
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
    # the same weight and >= value.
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


def _bnb(usable, W, budget):
    # Exact DFS over value/weight-ratio order with the Dantzig (fractional)
    # bound floored to an integer -- an integer optimum never exceeds the real
    # fractional bound, so floor(bound) <= best prunes safely. On budget
    # exhaustion return None and the caller falls back to DP/MITM, so the
    # worst case is wasted budget, never a wrong answer.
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
    cap_cost = n * W
    val_cost = n * total_v
    cap_ok = cap_cost <= 2000000
    val_ok = val_cost <= 2000000
    # Branch-and-bound owns the space where both DPs blow their bounds:
    # mid-size n (MAX7 gate, duelled 2.1-5.6x wins) and the MITM range
    # n<=30 when the case is MITM-forced (neither DP fits). Both fall back
    # to the exact DP/MITM on budget exhaustion, so worst case is bounded.
    if n <= 30:
        if not cap_ok and not val_ok:
            r = _bnb(usable, W, 80000)
            if r is not None:
                return r
    elif n <= 300:
        r = _bnb(usable, W, 200000)
        if r is not None:
            return r
    choice = None
    choice_cost = None
    if cap_ok:
        choice, choice_cost = "cap", cap_cost
    if val_ok and (choice_cost is None or val_cost < choice_cost):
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
    return _mitm(usable, W)  # unreachable under stated bounds


def _solve_bytes(data):
    nums = list(map(int, data.split()))
    if not nums:
        return b""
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
