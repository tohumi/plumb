#!/usr/bin/env python3
"""Plumb 6.5.0-exp — fixed-sample ABBA/BAAB sign bounds. Standard library only.

Confirmation requires --blocks N --parity (single case) or --suite PLAN.json
(frozen native speed suite). A is original, B candidate.
Exit 0 PASS/ACCEPT, 1 regression/parity mismatch, 2 invalid, 3 insufficient.
"""

import argparse
import hashlib
import io
import json
import math
import os
import random
import re
import shlex
import signal
import stat
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace


ORDERS = ('ABBA', 'BAAB')
MAX_BLOCKS = 10000
MAX_OUTPUT = 1 << 20
MAX_PLAN_BYTES = 65536
MAX_SUITE_CASES = 64
MIN_NUMBER = Fraction(1, 10**300)
MIN_TIME = Fraction(1, 10**32)
CASE_ID_RE = re.compile(r'[a-z][a-z0-9_-]{0,63}')
PLAN_REQUIRED = frozenset({
    'version', 'run', 'original', 'candidate', 'harness',
    'blocks', 'alpha', 'min_win', 'max_regress', 'max_order_gap',
    'primary', 'guards',
})
PLAN_ALLOWED = PLAN_REQUIRED | frozenset({'aa'})


class Mismatch(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def decimal(token):
    # Bound the exponent before Fraction can expand it. No NaN, infinity or p/q.
    if not isinstance(token, str) or len(token) > 64 or not re.fullmatch(
        r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?', token
    ):
        raise ValueError('expected a bounded decimal')
    value = Fraction(token)
    if value and not MIN_NUMBER <= abs(value) <= MIN_NUMBER.denominator:
        raise ValueError('decimal outside supported range')
    return value


def validate_margins(alpha, min_win, max_regress, max_order_gap, blocks):
    if not (0 < alpha < Fraction(1, 2) and 0 <= min_win < 100 and max_regress >= 0 and max_order_gap >= 0):
        raise ValueError('require 0 < alpha < 0.5, 0 <= min-win < 100 and nonnegative regression/order margins')
    if blocks is not None and not (type(blocks) is int and 1 <= blocks <= MAX_BLOCKS):
        raise ValueError(f'blocks must be 1..{MAX_BLOCKS}')


def options(argv):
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
    a = ap.parse_args(argv)
    validate_margins(a.alpha, a.min_win, a.max_regress, a.max_order_gap, a.blocks)
    if a.stdin:
        if a.cmds or any(x is not None for x in (a.warmup, a.timeout, a.seed)):
            ap.error('commands, warmup, timeout and seed are cold-only')
    else:
        if len(a.cmds) != 2:
            ap.error('provide --stdin, --suite PLAN.json, or two commands')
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


def open_regular_nofollow(path, max_bytes=None):
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ValueError(f'{path.name}: cannot open regular file ({exc.strerror or exc})') from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f'{path.name}: not a regular file')
        if max_bytes is not None and st.st_size > max_bytes:
            raise ValueError(f'{path.name}: exceeds {max_bytes} bytes')
        with os.fdopen(fd, 'rb') as fh:
            fd = -1
            data = fh.read(max_bytes + 1) if max_bytes is not None else fh.read()
        if max_bytes is not None and len(data) > max_bytes:
            raise ValueError(f'{path.name}: exceeds {max_bytes} bytes')
        return data, (st.st_dev, st.st_ino)
    finally:
        if fd != -1:
            os.close(fd)


def load_strict_json(raw_bytes):
    try:
        text = raw_bytes.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('plan is not valid UTF-8') from exc

    def no_dups(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f'duplicate JSON key: {k}')
            obj[k] = v
        return obj

    def reject_const(token):
        raise ValueError(f'non-finite JSON constant: {token}')

    try:
        data = json.loads(text, object_pairs_hook=no_dups, parse_constant=reject_const)
    except json.JSONDecodeError as exc:
        raise ValueError(f'invalid JSON: {exc.msg}') from exc
    if not isinstance(data, dict):
        raise ValueError('plan root must be a JSON object')
    return data


def validate_case_id(cid, label):
    if not isinstance(cid, str) or not CASE_ID_RE.fullmatch(cid):
        raise ValueError(f'invalid {label} case id')
    return cid


def parse_suite_plan(plan_path):
    raw_bytes, plan_ino = open_regular_nofollow(plan_path, max_bytes=MAX_PLAN_BYTES)
    plan_sha = hashlib.sha256(raw_bytes).hexdigest()
    obj = load_strict_json(raw_bytes)
    keys = set(obj.keys())
    missing = sorted(PLAN_REQUIRED - keys)
    extra = sorted(keys - PLAN_ALLOWED)
    if missing or extra:
        parts = []
        if missing:
            parts.append('missing keys: ' + ','.join(missing))
        if extra:
            parts.append('unknown keys: ' + ','.join(extra))
        raise ValueError('; '.join(parts))
    if type(obj['version']) is not int or obj['version'] != 1:
        raise ValueError('plan version must be integer 1')
    identities = {}
    for field in ('run', 'original', 'candidate', 'harness'):
        val = obj[field]
        if not isinstance(val, str) or not val.strip() or len(val) > 256:
            raise ValueError(f'plan {field} must be a nonempty string (<= 256 chars)')
        identities[field] = val
    blocks = obj['blocks']
    alpha = decimal(obj['alpha'])
    min_win = decimal(obj['min_win'])
    max_regress = decimal(obj['max_regress'])
    max_order_gap = decimal(obj['max_order_gap'])
    validate_margins(alpha, min_win, max_regress, max_order_gap, blocks)

    primary = validate_case_id(obj['primary'], 'primary')
    guards_raw = obj['guards']
    if not isinstance(guards_raw, list) or not guards_raw:
        raise ValueError('guards must be a nonempty list')
    guards = [validate_case_id(c, 'guard') for c in guards_raw]
    aa_raw = obj.get('aa')
    if aa_raw is not None:
        if not isinstance(aa_raw, list):
            raise ValueError('aa must be a list of case ids')
        aa = [validate_case_id(c, 'aa') for c in aa_raw]
    else:
        aa = []

    ordered_roles = [(primary, 'primary')] + [(g, 'guard') for g in guards] + [(c, 'aa') for c in aa]
    seen_ids = set()
    for cid, _ in ordered_roles:
        if cid in seen_ids:
            raise ValueError(f'duplicate or overlapping case id: {cid}')
        seen_ids.add(cid)
    if len(ordered_roles) > MAX_SUITE_CASES:
        raise ValueError(f'suite exceeds {MAX_SUITE_CASES} cases')

    return dict(
        plan_sha256=plan_sha,
        plan_ino=plan_ino,
        blocks=blocks,
        alpha=alpha,
        min_win=min_win,
        max_regress=max_regress,
        max_order_gap=max_order_gap,
        ordered_roles=ordered_roles,
        aa_declared=bool(aa),
        **identities,
    )


def run_suite(argv):
    def reject(exit_code, reason, extra=None):
        payload = dict(scope='relative_timing_only', verdict='REJECT', exit_code=exit_code, reason=reason)
        if extra:
            payload.update(extra)
        print(json.dumps(payload, allow_nan=False))
        return exit_code

    if len(argv) not in (2, 3) or argv[0] != '--suite' or (len(argv) == 3 and argv[2] != '--json'):
        return reject(2, 'suite syntax is: --suite PLAN.json [--json]')
    plan_arg = argv[1]
    if not plan_arg or plan_arg.startswith('-'):
        return reject(2, 'missing plan path after --suite')

    plan_path = Path(plan_arg)
    try:
        plan = parse_suite_plan(plan_path)
    except (ValueError, OSError, OverflowError) as exc:
        return reject(2, str(exc))

    ev_dir = plan_path.parent
    expected_files = {f'{cid}.blocks': cid for cid, _ in plan['ordered_roles']}
    expected_entries = set(expected_files.keys()) | {plan_path.name}
    extra_entries = []
    try:
        for entry in sorted(os.listdir(ev_dir)):
            if entry not in expected_entries:
                extra_entries.append(entry)
    except OSError as exc:
        return reject(2, f'cannot list evidence directory: {exc.strerror or exc}')

    seen_inos = {plan['plan_ino']}
    cases_out = {}
    has_exit1 = False
    has_exit2 = bool(extra_entries)
    has_exit3 = False
    blocking = []
    aa_all_pass = True

    def make_case_opts(is_guard):
        return SimpleNamespace(
            blocks=plan['blocks'],
            parity=True,
            guard=is_guard,
            min_win=plan['min_win'],
            max_regress=plan['max_regress'],
            max_order_gap=plan['max_order_gap'],
            alpha=plan['alpha'],
        )

    for cid, role in plan['ordered_roles']:
        fpath = ev_dir / f'{cid}.blocks'
        try:
            raw_bytes, ino = open_regular_nofollow(fpath)
            if ino in seen_inos:
                raise ValueError('reused or aliased inode')
            seen_inos.add(ino)
            try:
                text = raw_bytes.decode('utf-8')
            except UnicodeDecodeError as exc:
                raise ValueError('block file is not valid UTF-8') from exc
            first, sep, rest = text.partition('\n')
            first = first.rstrip('\r')
            expected_hdr = f'# plumb-suite-v1 {plan["plan_sha256"]} {cid}'
            if first != expected_hdr:
                raise ValueError('missing or mismatched suite header')
            if not sep or not rest.strip():
                raise ValueError('no blocks after header')
            blocks, checked = stdin_blocks(io.StringIO(rest), True)
            if len(blocks) != plan['blocks']:
                raise ValueError(f'expected {plan["blocks"]} blocks, got {len(blocks)}')

            if role == 'aa':
                g_opts = make_case_opts(True)
                fwd_sum, fwd_v, fwd_r = score(blocks, checked, g_opts)
                swapped = [('BAAB' if o == 'ABBA' else 'ABBA', t) for o, t in blocks]
                rev_sum, rev_v, rev_r = score(swapped, checked, g_opts)
                if fwd_v == 'PASS' and rev_v == 'PASS':
                    cases_out[cid] = dict(role=role, verdict='PASS', reason='symmetric A/A equivalence holds',
                                          forward=dict(fwd_sum, verdict=fwd_v, reason=fwd_r),
                                          reverse=dict(rev_sum, verdict=rev_v, reason=rev_r))
                else:
                    aa_all_pass = False
                    has_exit3 = True
                    blocking.append(cid)
                    cases_out[cid] = dict(role=role, verdict='INSUFFICIENT_EVIDENCE',
                                          reason='A/A control failed symmetric equivalence',
                                          forward=dict(fwd_sum, verdict=fwd_v, reason=fwd_r),
                                          reverse=dict(rev_sum, verdict=rev_v, reason=rev_r))
            else:
                c_opts = make_case_opts(role != 'primary')
                c_sum, c_v, c_r = score(blocks, checked, c_opts)
                cases_out[cid] = dict(role=role, verdict=c_v, reason=c_r, **c_sum)
                if c_v == 'CONFIRMED_REGRESSION':
                    has_exit1 = True
                    blocking.append(cid)
                elif c_v != 'PASS':
                    has_exit3 = True
                    blocking.append(cid)
        except Mismatch as exc:
            has_exit1 = True
            blocking.append(cid)
            if role == 'aa':
                aa_all_pass = False
            cases_out[cid] = dict(role=role, verdict='PARITY_MISMATCH', reason=str(exc))
        except (ValueError, OSError, OverflowError) as exc:
            has_exit2 = True
            blocking.append(cid)
            if role == 'aa':
                aa_all_pass = False
            cases_out[cid] = dict(role=role, verdict='INVALID', reason=str(exc))

    if has_exit1:
        rc, verdict, reason = 1, 'REJECT', 'parity mismatch or confirmed A/B regression'
    elif has_exit2:
        rc, verdict = 2, 'REJECT'
        reason = ('unexpected extra files in evidence dir: ' + ','.join(extra_entries)) if extra_entries else 'invalid, missing, stale or malformed suite evidence'
    elif has_exit3:
        rc, verdict, reason = 3, 'REJECT', 'inconclusive primary, guard or A/A control'
    else:
        rc, verdict = 0, 'ACCEPT'
        reason = (
            'all declared relative timing gates passed; A/A not run'
            if not plan['aa_declared']
            else 'all predeclared primary, guard and A/A timing gates passed'
        )

    controls_status = 'NOT_RUN' if not plan['aa_declared'] else ('PASS' if aa_all_pass else 'FAIL')
    payload = dict(
        scope='relative_timing_only',
        verdict=verdict,
        exit_code=rc,
        reason=reason,
        plan_sha256=plan['plan_sha256'],
        run=plan['run'],
        original=plan['original'],
        candidate=plan['candidate'],
        harness=plan['harness'],
        policy=dict(
            blocks=plan['blocks'],
            alpha=str(plan['alpha']),
            min_win_pct=str(plan['min_win']),
            max_regress_pct=str(plan['max_regress']),
            max_order_gap_pct=str(plan['max_order_gap']),
        ),
        expected_ids=[cid for cid, _ in plan['ordered_roles']],
        controls_status=controls_status,
        blocking=sorted(blocking),
        cases=cases_out,
    )
    if extra_entries:
        payload['extra_files'] = extra_entries
    print(json.dumps(payload, allow_nan=False))
    return rc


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


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == '--suite':
        return run_suite(argv)
    out = {}
    try:
        a = options(argv)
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
    return report(out, verdict, reason, '--json' in argv)


if __name__ == '__main__':
    raise SystemExit(main())
