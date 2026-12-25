#!/usr/bin/env python3
"""Plumb 6.3.0 — fixed-sample ABBA/BAAB sign bounds. Standard library only.

Confirmation requires --blocks N --parity. A is original, B candidate.
Exit 0 PASS, 1 regression/parity mismatch, 2 invalid, 3 insufficient.
"""

import argparse
import hashlib
import json
import math
import os
import random
import re
import shlex
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from fractions import Fraction


ORDERS = ('ABBA', 'BAAB')
MAX_BLOCKS = 10000
MAX_OUTPUT = 1 << 20
MIN_NUMBER = Fraction(1, 10**300)
MIN_TIME = Fraction(1, 10**32)


class Mismatch(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def decimal(token):
    # Bound the exponent before Fraction can expand it. No NaN, infinity or p/q.
    if len(token) > 64 or not re.fullmatch(r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?', token):
        raise ValueError('expected a bounded decimal')
    value = Fraction(token)
    if value and not MIN_NUMBER <= abs(value) <= MIN_NUMBER.denominator:
        raise ValueError('decimal outside supported range')
    return value


def options():
    ap = Parser(description=__doc__, allow_abbrev=False)
    ap.add_argument('cmds', nargs='*', help='two quoted argv strings, no shell; each runs in a fresh empty directory')
    ap.add_argument('--stdin', action='store_true', help='read ORDER t:digest t:digest t:digest t:digest in ns/op')
    ap.add_argument('--blocks', type=int, help='fixed block count; otherwise exploratory (cold default 8)')
    ap.add_argument('--parity', action='store_true', help='require slot digests or nonempty cold stdout')
    ap.add_argument('--guard', action='store_true', help='test non-inferiority instead of a primary win')
    ap.add_argument('--min-win', type=decimal, default='5', help='primary latency saving in %% (default 5)')
    ap.add_argument('--max-regress', type=decimal, default='5', help='tolerated latency increase in %% (default 5)')
    ap.add_argument('--max-order-gap', type=decimal, default='5', help='maximum order median ratio gap in %% (default 5)')
    ap.add_argument('--alpha', type=decimal, default='0.05', help='one-sided level (default 0.05)')
    ap.add_argument('--warmup', type=int, help='cold warmup pairs (default 0)')
    ap.add_argument('--timeout', type=decimal, help='seconds per cold command (default 300)')
    ap.add_argument('--seed', type=int, help='replay a cold schedule (default fresh)')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    if not (0 < a.alpha < Fraction(1, 2) and 0 <= a.min_win < 100 and a.max_regress >= 0 and a.max_order_gap >= 0):
        ap.error('require 0 < alpha < 0.5, 0 <= min-win < 100 and nonnegative regression/order margins')
    if a.blocks is not None and not 1 <= a.blocks <= MAX_BLOCKS:
        ap.error(f'blocks must be 1..{MAX_BLOCKS}')
    if a.stdin:
        if a.cmds or any(x is not None for x in (a.warmup, a.timeout, a.seed)):
            ap.error('commands, warmup, timeout and seed are cold-only')
    else:
        if len(a.cmds) != 2:
            ap.error('provide --stdin or two commands')
        if not 0 <= (a.warmup or 0) <= MAX_BLOCKS or a.timeout is not None and not 0 < a.timeout <= 86400:
            ap.error(f'warmup must be 0..{MAX_BLOCKS} and timeout in (0,86400]')
        if a.seed is None:
            a.seed = random.SystemRandom().getrandbits(53)
    return a


def parse_slot(token):
    raw, sep, digest = token.partition(':')
    t = decimal(raw)
    # Even the product of two central squared ratios must fit a display float.
    if not MIN_TIME <= t <= MIN_TIME.denominator:
        raise ValueError('time must be in [1e-32, 1e32] ns/op')
    if sep and not re.fullmatch(r'[A-Za-z0-9_.+-]{1,128}', digest):
        raise ValueError('invalid digest token')
    return t, digest or None


def stdin_blocks(stream, parity):
    blocks = []
    checked = None
    for line_no, raw in enumerate(iter(lambda: stream.readline(1025), ''), 1):
        if len(raw) > 1024:
            raise ValueError(f'line {line_no}: too long')
        fields = re.split(r'(?:^|\s)#', raw, maxsplit=1)[0].split()
        if not fields:
            continue
        if len(fields) != 5 or fields[0] not in ORDERS:
            raise ValueError(f'line {line_no}: expected ABBA or BAAB and four slots')
        times, digests = zip(*(parse_slot(t) for t in fields[1:]))
        if any(digests) and not all(digests):
            raise ValueError(f'line {line_no}: partial digest coverage')
        if len(set(digests)) != 1:
            raise Mismatch(f'block {len(blocks) + 1}: slot digests differ')
        if checked is not None and checked != all(digests):
            raise ValueError('mixed digest coverage across blocks')
        checked = all(digests)
        if len(blocks) == MAX_BLOCKS:
            raise ValueError('too many blocks')
        blocks.append((fields[0], times))
    if not blocks:
        raise ValueError('no blocks')
    if parity and not checked:
        raise ValueError('--parity requires a digest in every slot')
    return blocks, checked


def cold_slot(argv, tag, parity, timeout):
    # Bound both pipe memory and wall time, including a child holding stdout open.
    data = b''
    with tempfile.TemporaryDirectory(prefix='plumb-') as cwd:
        start = time.perf_counter_ns()
        with subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              stdout=subprocess.PIPE if parity else subprocess.DEVNULL,
                              start_new_session=os.name == 'posix') as proc:
            def collect():
                nonlocal data
                if proc.stdout:
                    data = proc.stdout.read(MAX_OUTPUT + 1)
                if len(data) <= MAX_OUTPUT:
                    proc.wait()

            worker = threading.Thread(target=collect, daemon=True)
            worker.start()
            worker.join(timeout)
            elapsed = time.perf_counter_ns() - start
            if worker.is_alive() or len(data) > MAX_OUTPUT:
                with suppress(ProcessLookupError):
                    if os.name == 'posix':
                        os.killpg(proc.pid, signal.SIGKILL)
                    else:
                        proc.kill()
                raise ValueError(f'{tag}: ' + ('stdout exceeds 1 MiB' if len(data) > MAX_OUTPUT else 'timeout'))
            if proc.returncode != 0 or elapsed <= 0:
                raise ValueError(f'{tag}: exit {proc.returncode}, elapsed {elapsed} ns')
    if parity and not data.strip():
        raise ValueError(f'{tag}: empty stdout; emit a deterministic result or artifact manifest')
    return elapsed, hashlib.sha256(data).digest() if parity else None


def cold_blocks(a, n):
    commands = {}
    for tag, command in zip('AB', a.cmds):
        argv = shlex.split(command)
        if not argv or not argv[0]:
            raise ValueError('empty command')
        if os.path.dirname(argv[0]):
            argv[0] = os.path.abspath(argv[0])
        commands[tag] = argv

    def run(order, label):
        times, digests = zip(*(cold_slot(commands[t], t, a.parity, float(a.timeout or 300)) for t in order))
        if len(set(digests)) != 1:
            raise Mismatch(f'{label}: stdout differs')
        return times

    rng = random.Random(a.seed)
    for i in range(a.warmup or 0):
        run(rng.choice(('AB', 'BA')), f'warmup {i + 1}')
    blocks = []
    for i in range(n):
        order = rng.choice(ORDERS)
        blocks.append((order, run(order, f'block {i + 1}')))
    return blocks, a.parity


def sign_lower_index(n, alpha):
    """Largest 1-based k with sum(C(n,i), i < k) <= alpha * 2**n."""
    den = 1 << n
    limit = alpha.numerator * den // alpha.denominator
    k = total = 0
    term = 1
    while total + term <= limit:
        total += term
        k += 1
        term = term * (n - k + 1) // k
    return k, Fraction(den - total, den) if k else None


def median_fourth(sorted_squares):
    # exp(median(log speedup)) ** 4, including the even-sample case.
    n = len(sorted_squares)
    return sorted_squares[(n - 1) // 2] * sorted_squares[n // 2]


def root4(value):
    return math.sqrt(math.sqrt(value))


def score(blocks, checked, a):
    samples = {'A': [], 'B': []}
    orders = {order: [] for order in ORDERS}
    for order, times in blocks:
        for tag, t in zip(order, times):
            samples[tag].append(t)
        outer = Fraction(times[0] * times[3], times[1] * times[2])
        orders[order].append(outer if order == 'ABBA' else 1 / outer)

    squares = sorted(orders['ABBA'] + orders['BAAB'])
    n = len(squares)
    k, confidence = sign_lower_index(n, a.alpha)
    lo, hi = (squares[k-1], squares[n-k]) if k else (None, None)
    reg = 100 / (100 + a.max_regress)
    target = reg if a.guard else 100 / (100 - a.min_win)
    margin = target**2
    above = sum(x > margin for x in squares)
    below = sum(x < margin for x in squares)
    med = median_fourth(squares)
    speed = root4(med)
    # Rationalize 1/speed - 1 to avoid cancellation near equality.
    delta = 100 * float(1 - med) / (speed * (1 + speed) * (1 + speed**2))
    by_order = {o: median_fourth(sorted(xs)) for o, xs in orders.items() if xs}
    low, high = min(by_order.values()), max(by_order.values())
    gap = high / low if len(by_order) == 2 else None
    out = dict(blocks=n, parity='OK' if checked else 'UNCHECKED',
               a_median_ns=float(statistics.median(samples['A'])), b_median_ns=float(statistics.median(samples['B'])),
               speedup_x=speed, latency_delta_pct=delta, goal='guard' if a.guard else 'win',
               target_x=str(target), regression_x=str(reg), alpha=str(a.alpha),
               margin_counts=dict(above=above, equal=n-above-below, below=below),
               lower_bound_x=math.sqrt(lo) if k else None, upper_bound_x=math.sqrt(hi) if k else None,
               one_sided_conf=float(confidence) if k else None, tail_probability=float(1-confidence) if k else None,
               max_order_gap_pct=str(a.max_order_gap),
               order_gap_pct=100 * (root4(high) / root4(low) - 1) if gap is not None else None)
    for order in ORDERS:
        out[order.lower() + '_blocks'] = len(orders[order])
        out[order.lower() + '_speedup_x'] = root4(by_order[order]) if order in by_order else None

    gap_ok = gap is not None and gap <= (1 + a.max_order_gap / 100)**4
    if a.blocks is None or not a.parity or not checked:
        reason = 'exploratory only: confirmation requires --blocks N --parity'
    elif not k:
        reason = 'no finite sign bound for this block count and alpha'
    elif gap is None:
        reason = 'missing order'
    elif hi < reg**2 and high < reg**4 and (gap_ok or high**2 < low * reg**4):
        return out, 'CONFIRMED_REGRESSION', (
            'upper bound and both orders below regression margin'
            if gap_ok else 'upper bound and order-gap-penalized ceiling below regression margin'
        )
    elif lo > margin and low > margin**2 and (gap_ok or low**2 > high * margin**2):
        return out, 'PASS', (
            'lower bound and both orders clear the margin'
            if gap_ok else 'lower bound and order-gap-penalized floor clear the margin'
        )
    elif not gap_ok:
        reason = 'order median gap exceeds limit and could flip the margin'
    else:
        reason = 'bound or order median does not clear a strict decision margin'
    return out, 'INSUFFICIENT_EVIDENCE', reason


def report(out, verdict, reason, as_json):
    rc = {'PASS': 0, 'CONFIRMED_REGRESSION': 1, 'PARITY_MISMATCH': 1, 'INVALID': 2, 'INSUFFICIENT_EVIDENCE': 3}[verdict]
    if as_json:
        print(json.dumps(dict(out, verdict=verdict, reason=reason), allow_nan=False))
    else:
        if 'speedup_x' in out:
            print('[{mode}] A {a_median_ns:.8g} -> B {b_median_ns:.8g} ns | ~{speedup_x:.8g}x ({latency_delta_pct:+.6g}% latency)'.format(**out))
            print('{goal} > {target_x}x | regression < {regression_x}x | margin counts: {margin_counts}'.format(**out))
            print('lower {lower_bound_x}, upper {upper_bound_x} (each one-sided tail {tail_probability})'.format(**out))
            print('ABBA {abba_speedup_x} ({abba_blocks}), BAAB {baab_speedup_x} ({baab_blocks}) | parity {parity}'.format(**out))
        if out.get('seed') is not None:
            print('seed:', out['seed'])
        print(f'{verdict}: {reason}', file=sys.stderr if rc in (1, 2) else sys.stdout)
    return rc


def main():
    out = {}
    try:
        a = options()
        out.update(mode='NATIVE' if a.stdin else 'COLD PROCESS', seed=a.seed)
        if a.stdin:
            blocks, checked = stdin_blocks(sys.stdin, a.parity)
            if a.blocks is not None and len(blocks) != a.blocks:
                raise ValueError(f'expected {a.blocks} blocks, got {len(blocks)}')
        else:
            n = a.blocks or 8
            if not sign_lower_index(n, a.alpha)[0]:
                return report(out, 'INSUFFICIENT_EVIDENCE', 'no finite sign bound; commands not run', a.json)
            blocks, checked = cold_blocks(a, n)
        summary, verdict, reason = score(blocks, checked, a)
        out.update(summary)
    except Mismatch as exc:
        verdict, reason = 'PARITY_MISMATCH', str(exc)
    except (ValueError, OSError, OverflowError) as exc:
        verdict, reason = 'INVALID', str(exc)
    return report(out, verdict, reason, '--json' in sys.argv[1:])


if __name__ == '__main__':
    raise SystemExit(main())
