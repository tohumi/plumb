#!/usr/bin/env python3
"""plumb-ab.py — Zero-dependency UNIX statistical filter & cold-process ABBA/BAAB benchmarker.

Zero dependencies. Two modes:
  1. Native in-process pipe (recommended):
       node bench.mjs | plumb-ab.py --stdin [--blocks 8] [--min-win 5] [--max-regress 5]
     Each line is one randomized block of 4 positive ns/op timings in execution order:
       ABBA 1032 511 507 1028
       BAAB 508:7af2 1037:7af2 1029:7af2 515:7af2   # optional per-slot :digest parity
  2. Cold-process 1-liner:
       plumb-ab.py "cmdA" "cmdB" [--blocks 8] [--warmup 1] [--parity]

Exact fixed-sample binomial sign-test lower bound (zero symmetry assumption).
Exit codes: 0 = PASS, 1 = FAIL (regression / parity mismatch), 2 = INVALID, 3 = INSUFFICIENT_EVIDENCE.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import subprocess
import sys
import time


def parse_slot(tok: str) -> tuple[float, str | None]:
    parts = tok.split(":", 1)
    t = float(parts[0])
    if not math.isfinite(t) or t <= 0.0:
        raise ValueError(f"non-positive or non-finite time: {tok!r}")
    return t, (parts[1] if len(parts) == 2 and parts[1] != "" else None)


def parse_stdin_blocks(stream) -> tuple[list[tuple[str, list[float]]], str]:
    blocks: list[tuple[str, list[float]]] = []
    seen_digests: list[bool] = []
    for lineno, raw in enumerate(stream, 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        toks = line.split()
        if len(toks) != 5 or toks[0] not in ("ABBA", "BAAB"):
            raise ValueError(
                f"line {lineno}: expected 'ABBA|BAAB t1 t2 t3 t4' (raw A/B streams rejected; got {line!r})"
            )
        order = toks[0]
        parsed = [parse_slot(x) for x in toks[1:]]
        times = [t for t, _ in parsed]
        digests = [d for _, d in parsed]
        has_any = any(d is not None for d in digests)
        if has_any and any(d is None for d in digests):
            raise ValueError(f"line {lineno}: partial digest coverage inside block")
        if has_any and len(set(digests)) != 1:
            return [], f"PARITY_MISMATCH at block {len(blocks) + 1}: digests={digests}"
        seen_digests.append(has_any)
        blocks.append((order, times))

    if not blocks:
        raise ValueError("no ABBA/BAAB blocks provided")
    if any(seen_digests) and not all(seen_digests):
        raise ValueError("inconsistent digest coverage across blocks (all blocks or none)")
    return blocks, ("OK" if all(seen_digests) else "UNCHECKED")


def run_cold_blocks(
    cmd_a: str, cmd_b: str, n_blocks: int, warmup: int, check_parity: bool, seed: int
) -> tuple[list[tuple[str, list[float]]], str]:
    def exec_one(cmd: str) -> tuple[float, str | None]:
        t0 = time.perf_counter_ns()
        p = subprocess.run(
            ["/bin/sh", "-c", cmd],
            stdout=subprocess.PIPE if check_parity else subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        dt = float(time.perf_counter_ns() - t0)
        if p.returncode != 0:
            err = p.stderr.decode("utf-8", errors="replace").strip()[:200]
            raise RuntimeError(f"command failed (rc={p.returncode}): {cmd}\n{err}")
        dig = hashlib.sha256(p.stdout).hexdigest()[:12] if check_parity else None
        return max(1.0, dt), dig

    for _ in range(warmup):
        exec_one(cmd_a)
        exec_one(cmd_b)

    rng = random.Random(seed)
    blocks: list[tuple[str, list[float]]] = []
    for b in range(n_blocks):
        order = rng.choice(("ABBA", "BAAB"))
        times: list[float] = []
        digests: list[str] = []
        for tag in order:
            dt, dig = exec_one(cmd_a if tag == "A" else cmd_b)
            times.append(dt)
            if dig is not None:
                digests.append(dig)
        if check_parity and len(set(digests)) != 1:
            return [], f"PARITY_MISMATCH at block {b + 1}: digests={digests}"
        blocks.append((order, times))
    return blocks, ("OK" if check_parity else "UNCHECKED")


def sign_lower_index(n: int, alpha: float) -> tuple[int, float]:
    """Largest 1-based k with P(Bin(n, 0.5) <= k-1) <= alpha, plus exact one-sided confidence."""
    denom = 2 ** n
    cum = 0
    best_k, best_tail = 0, 0.0
    for k in range(1, n + 1):
        cum += math.comb(n, k - 1)
        tail = cum / denom
        if tail <= alpha + 1e-15:
            best_k, best_tail = k, tail
        else:
            break
    return best_k, (1.0 - best_tail if best_k else 0.0)


def fmt_time(ns: float) -> str:
    if ns >= 1e9:
        return f"{ns / 1e9:.3f} s"
    if ns >= 1e6:
        return f"{ns / 1e6:.3f} ms"
    if ns >= 1e3:
        return f"{ns / 1e3:.2f} us"
    return f"{ns:.1f} ns"


def main() -> int:
    ap = argparse.ArgumentParser(description="plumb-ab: exact ABBA/BAAB sign-test filter & cold benchmarker")
    ap.add_argument("cmds", nargs="*", help="Cold-process mode: cmdA cmdB")
    ap.add_argument("--stdin", action="store_true", help="Read 'ABBA|BAAB t1 t2 t3 t4' blocks from stdin")
    ap.add_argument("--blocks", type=int, default=None, help="Required block count (default: 8 in cold mode; exact check in --stdin)")
    ap.add_argument("--warmup", type=int, default=1, help="Warmup pairs in cold mode (default: 1)")
    ap.add_argument("--parity", action="store_true", help="Check stdout SHA-256 parity across slots in cold mode")
    ap.add_argument("--guard", action="store_true", help="Guard mode: pass iff lower bound > 1 / (1 + max-regress)")
    ap.add_argument("--min-win", type=float, default=5.0, help="Required latency reduction %% in primary mode (default: 5)")
    ap.add_argument("--max-regress", type=float, default=5.0, help="Max tolerated latency increase %% in --guard mode (default: 5)")
    ap.add_argument("--alpha", type=float, default=0.05, help="One-sided alpha (default: 0.05)")
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if not (0.0 < args.alpha < 0.5) or not (0.0 <= args.min_win < 100.0) or args.max_regress < 0.0:
        print("INVALID: bad alpha/min-win/max-regress", file=sys.stderr)
        return 2

    try:
        if args.stdin:
            if args.cmds:
                raise ValueError("do not pass commands together with --stdin")
            mode = "IN-PROCESS (stdin)"
            blocks, parity = parse_stdin_blocks(sys.stdin)
            if args.blocks is not None and len(blocks) != args.blocks:
                raise ValueError(f"expected exactly {args.blocks} blocks, got {len(blocks)}")
        elif len(args.cmds) == 2:
            mode = "COLD PROCESS"
            n_req = args.blocks if args.blocks is not None else 8
            blocks, parity = run_cold_blocks(args.cmds[0], args.cmds[1], n_req, args.warmup, args.parity, args.seed)
        else:
            ap.error("Provide --stdin OR two commands: plumb-ab.py \"cmdA\" \"cmdB\"")
    except Exception as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 2

    if parity.startswith("PARITY_MISMATCH"):
        print(f"FAIL: {parity}", file=sys.stderr)
        return 1

    a_all: list[float] = []
    b_all: list[float] = []
    contrasts: list[float] = []
    abba_c: list[float] = []
    baab_c: list[float] = []
    for order, times in blocks:
        d = sum(math.log(t) if tag == "A" else -math.log(t) for tag, t in zip(order, times)) / 2.0
        contrasts.append(d)
        (abba_c if order == "ABBA" else baab_c).append(d)
        for tag, t in zip(order, times):
            (a_all if tag == "A" else b_all).append(t)

    n = len(contrasts)
    s = sorted(contrasts)
    med = statistics.median(s)
    speedup = math.exp(med)
    red_pct = (1.0 - math.exp(-med)) * 100.0
    k, conf = sign_lower_index(n, args.alpha)
    lower_log = s[k - 1] if k else None
    upper_log = s[n - k] if k else None
    lower_x = math.exp(lower_log) if lower_log is not None else None
    upper_x = math.exp(upper_log) if upper_log is not None else None

    # Exact thresholds: primary win -> speedup > 1/(1-p); guard safe -> speedup > 1/(1+g)
    req_log = -math.log(1.0 + args.max_regress / 100.0) if args.guard else -math.log(1.0 - args.min_win / 100.0)
    reg_log = -math.log(1.0 + args.max_regress / 100.0)
    wins = sum(1 for d in contrasts if d > 0.0)

    if lower_log is None or upper_log is None:
        verdict, rc = "INSUFFICIENT_EVIDENCE", 3
    elif upper_log < reg_log:
        verdict, rc = "CONFIRMED_REGRESSION", 1
    elif lower_log > req_log:
        verdict, rc = "PASS", 0
    else:
        verdict, rc = "INSUFFICIENT_EVIDENCE", 3

    out = {
        "mode": mode,
        "verdict": verdict,
        "blocks": n,
        "a_median_ns": statistics.median(a_all),
        "b_median_ns": statistics.median(b_all),
        "speedup_x": speedup,
        "latency_delta_pct": -red_pct,
        "lower_bound_x": lower_x,
        "one_sided_conf": conf,
        "wins": wins,
        "abba_speedup_x": math.exp(statistics.median(abba_c)) if abba_c else None,
        "baab_speedup_x": math.exp(statistics.median(baab_c)) if baab_c else None,
        "parity": parity,
        "goal": f"guard(>{1/(1+args.max_regress/100):.3f}x)" if args.guard else f"win(>{1/(1-args.min_win/100):.3f}x)",
    }

    if args.json:
        print(json.dumps(out, indent=2, allow_nan=False))
        return rc

    print(f"[{mode}] A {fmt_time(out['a_median_ns'])} -> B {fmt_time(out['b_median_ns'])}")
    print(f"{speedup:.2f}x ({-red_pct:+.1f}% latency) | {wins}/{n} wins")
    if lower_x is not None:
        print(f"{conf * 100:.2f}% one-sided lower bound: {lower_x:.2f}x (target {out['goal']})")
    else:
        print(f"lower bound: unbounded (need more blocks for alpha={args.alpha})")
    o_a = f"{out['abba_speedup_x']:.2f}x" if out["abba_speedup_x"] else "n/a"
    o_b = f"{out['baab_speedup_x']:.2f}x" if out["baab_speedup_x"] else "n/a"
    print(f"order: ABBA {o_a} ({len(abba_c)}) | BAAB {o_b} ({len(baab_c)}) | parity {parity} | {verdict}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
