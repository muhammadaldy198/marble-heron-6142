import itertools
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def brute(items, W):
    best = 0
    for r in range(len(items) + 1):
        for combo in itertools.combinations(items, r):
            if sum(w for w, v in combo) <= W:
                best = max(best, sum(v for w, v in combo))
    return best


def dict_dp_oracle(items, W):
    # independent value-space oracle: dp[value] = min weight achieving it
    dp = {0: 0}
    for w, v in items:
        if v == 0 or w > W:
            continue
        for val, wt in list(dp.items())[::-1]:
            nv, nw = val + v, wt + w
            if nw <= W and nw < dp.get(nv, 10**30):
                dp[nv] = nw
    return max(dp)


class TestKnapsack(unittest.TestCase):
    def test_kit_examples_via_solve(self):
        from main import solve
        self.assertEqual(solve([(5, 10), (4, 40), (6, 30)], 10), 70)
        self.assertEqual(solve([(10, 100)], 5), 0)
        self.assertEqual(solve([(3, 5), (4, 6)], 7), 11)  # exact fit: second example answer is 11

    def test_edges(self):
        from main import solve
        self.assertEqual(solve([], 0), 0)
        self.assertEqual(solve([], 5), 0)
        self.assertEqual(solve([(1, 5), (2, 6)], 0), 0)  # W=0 with items
        self.assertEqual(solve([(9, 20)], 8), 0)  # every item too heavy
        self.assertEqual(solve([(1, 0), (2, 0)], 2), 0)  # zero values
        self.assertEqual(solve([(3, 6)] * 4, 9), 18)  # four equal items
        self.assertEqual(solve([(10**12, 10**9), (10**12 - 1, 999999999)], 10**18), 1999999999)  # extremes, all fit

    def test_reuse_and_greedy_traps(self):
        from main import solve
        # taking the item twice would give 20; exact 0/1 gives 10
        self.assertEqual(solve([(2, 10)], 4), 10)
        # best value/weight first (6/5) loses to taking both small items (3+3 -> 10)
        self.assertEqual(solve([(5, 6), (3, 5), (3, 5)], 6), 10)

    def test_solve_bytes_batch(self):
        from main import _solve_bytes
        data = b"3\n0 0\n2 7\n3 5\n4 6\n1 5\n10 100\n"
        self.assertEqual(_solve_bytes(data), b"0\n11\n0\n")

    def test_oracle_property_random_small(self):
        from main import solve
        rng = random.Random(20261210)
        for trial in range(400):
            n = rng.randint(0, 10)
            W = rng.choice([0, 1, 5, 30, 60, 10**12, 10**18])
            items = [(rng.randint(1, 20), rng.randint(0, 30)) for _ in range(n)]
            if trial % 10 == 0 and items:
                items = items + [items[0]]  # duplicates
            self.assertEqual(solve(items, W), brute(items, W), (items, W))

    def test_oracle_property_all_bounds_kinds(self):
        from main import solve
        rng = random.Random(777)
        # capacity-DP kind: small W, many items (n*W bounded)
        for _ in range(30):
            items = [(rng.randint(1, 50), rng.randint(0, 1000)) for _ in range(rng.randint(20, 60))]
            W = rng.randint(50, 300)
            usable = [(w, v) for w, v in items if v > 0 and w <= W]
            if len(usable) <= 22:
                self.assertEqual(solve(items, W), brute(usable, W), (items, W))
        # MITM kind: n<=30, huge W (neither DP fits the bounds)
        for _ in range(20):
            items = [(rng.randint(10**11, 10**12), rng.randint(10**8, 10**9)) for _ in range(rng.randint(12, 24))]
            W = sum(w for w, v in items) * rng.randint(3, 7) // 10
            self.assertEqual(solve(items, W), brute(items, W), (items, W))
        # value-DP kind: tiny values, huge weights, vs independent dict DP
        for _ in range(10):
            items = [(rng.randint(10**9, 10**12), rng.randint(1, 4)) for _ in range(60)]
            W = rng.randint(10**10, 10**11)
            self.assertEqual(solve(items, W), dict_dp_oracle(items, W), (items, W))

    def test_value_dp_path_and_mitm_path(self):
        from main import solve
        # value-DP kind: tiny values, huge weights (n*total_v small); any 3 weigh > 3e9
        items = [(10**9 + i, 2) for i in range(40)]
        self.assertEqual(solve(items, 3 * 10**9), 4)
        # MITM kind: n=30, equal values, triangular weights; 16 lightest fit (136e11<=150e11<153e11)
        items30 = [(10**11 * (i + 1), 10**8) for i in range(30)]
        self.assertEqual(solve(items30, 15 * 10**12), 16 * 10**8)

    def test_sparse_n20000(self):
        from main import solve
        # N=20000 sparse: only one usable item (f04-style filter)
        items = [(10**12, 10**9)] * 19999 + [(30, 7)]
        self.assertEqual(solve(items, 60), 7)
        # heavy duplicates grouping path: 20000 copies, capacity 60 -> take 20 of weight-3/value-5
        items2 = [(3, 5)] * 20000
        self.assertEqual(solve(items2, 60), 100)

    def test_mitm30_random_vs_independent_mitm(self):
        from main import solve
        from bisect import bisect_right as br

        def plain_mitm(items, W):
            usable = [(w, v) for w, v in items if v > 0 and w <= W]
            mid = len(usable) // 2

            def enum_part(part):
                subs = [(0, 0)]
                for w, v in part:
                    subs += [(a + w, b + v) for a, b in subs if a + w <= W]
                subs.sort()
                ow, ov, best = [], [], -1
                for w, v in subs:
                    if v > best:
                        ow.append(w); ov.append(v); best = v
                return ow, ov

            aw, av = enum_part(usable[:mid])
            bw, bv = enum_part(usable[mid:])
            best = 0
            for w, v in zip(aw, av):
                j = br(bw, W - w)
                if j:
                    best = max(best, v + bv[j - 1])
            return best

        rng = random.Random(31337)
        for n in (26, 28, 30):
            items = [(rng.randint(10**11, 10**12), rng.randint(10**8, 10**9)) for _ in range(n)]
            W = sum(w for w, v in items) // 2
            self.assertEqual(solve(items, W), plain_mitm(items, W), (n, W))

    def test_dense_style_vs_dict_oracle(self):
        from main import solve
        rng = random.Random(99)
        items = []
        for _ in range(60):
            w = rng.randint(1, 4000)
            items.append((w, w + 800 + rng.randint(-5, 5)))
        self.assertEqual(solve(items, 8000), dict_dp_oracle(items, 8000))


if __name__ == "__main__":
    unittest.main()
