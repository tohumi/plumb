"""Render local Plumb history as Markdown. Reports never transmit data."""

from collections import Counter
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

VERSION = '7.3.1'
DIRECTORY = 'PLUMB_TELEMETRY_DIR'
MODES = ('performance', 'cost', 'bug', 'stress', 'prune')
SINGLE = ('PASS', 'CONFIRMED_REGRESSION', 'PARITY_MISMATCH', 'INSUFFICIENT_EVIDENCE')
OUTCOMES = {'primary': SINGLE, 'guard': SINGLE, 'suite': ('ACCEPT', 'REJECT')}
MAX_LINE = 512
SHARING_STATE = 'sharing-v1.sqlite'


def history_path():
    location = os.environ.get(DIRECTORY)
    if not location:
        return None
    folder = Path(location)
    if not folder.is_absolute() or folder.is_symlink():
        raise ValueError('Choose an absolute, non-symlink history directory.')
    return folder / 'events.jsonl'


def open_history(path, *, append):
    if append:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError('Refusing a symlink.')
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT if append else os.O_RDONLY
    flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('Expected one regular file.')
        if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise ValueError('Use a private file owned by the current user.')
        return os.fdopen(fd, 'ab' if append else 'rb', buffering=0 if append else -1)
    except (OSError, ValueError):
        os.close(fd)
        raise


def valid_event(row):
    if not isinstance(row, dict) or row.get('schema') != 1 or type(row['schema']) is not int:
        return False
    fields = {'schema', 'version', 'day', 'source', 'mode'}
    version = row.get('version')
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,4}(\.[0-9]{1,4}){2}', version):
        return False
    day = row.get('day')
    if not isinstance(day, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', day):
        return False
    try:
        datetime.fromisoformat(day)
    except ValueError:
        return False
    mode = row.get('mode')
    if row.get('source') == 'agent':
        return row.keys() == fields and mode in MODES
    if row.get('source') != 'measurement' or not isinstance(mode, str):
        return False
    if row.get('verdict') not in OUTCOMES.get(mode, ()):
        return False
    fields.add('verdict')
    if 'speedup_x' in row:
        speed = row['speedup_x']
        if mode == 'guard' or row['verdict'] not in ('PASS', 'ACCEPT'):
            return False
        if type(speed) not in (float, int) or not 1 < speed <= 1e64 or not math.isfinite(speed):
            return False
        fields.add('speedup_x')
    return row.keys() == fields


def append_event(path, source, mode, **metrics):
    row = dict(schema=1, version=VERSION, day=datetime.now(timezone.utc).date().isoformat(),
               source=source, mode=mode, **metrics)
    if not valid_event(row):
        raise ValueError('Invalid event.')
    data = (json.dumps(row, allow_nan=False, separators=(',', ':')) + '\n').encode()
    with open_history(path, append=True) as stream:
        if stream.write(data) != len(data):
            raise OSError('Short history write.')
    if (path.parent / SHARING_STATE).exists():
        try:
            from plumb_usage import count_event
            count_event(path.parent, source, mode, row.get('verdict'))
        except ImportError:
            print('Optional usage sharing is unavailable.', file=sys.stderr)


def record_measurement(mode, verdict, speedup_x=None):
    path = history_path()
    if path is None:
        return
    metrics = {'verdict': verdict}
    if mode != 'guard' and verdict in ('PASS', 'ACCEPT') and speedup_x is not None and speedup_x > 1:
        metrics['speedup_x'] = speedup_x
    append_event(path, 'measurement', mode, **metrics)


def read_history(stream):
    while True:
        line = stream.readline(MAX_LINE + 1)
        if not line:
            return
        if len(line) > MAX_LINE or not line.endswith(b'\n'):
            while line and not line.endswith(b'\n'):
                line = stream.readline(MAX_LINE + 1)
            yield None
            continue
        try:
            row = json.loads(line.decode('utf-8'))
        except ValueError:
            row = None
        yield row if valid_event(row) else None


def render_report(events, share=False):
    measurements, marks = Counter(), Counter()
    skipped = 0
    latest = None
    for event in events:
        if event is None:
            skipped += 1
            continue
        key = (event['version'], event['mode'])
        if event['source'] == 'agent':
            marks[key] += 1
        else:
            measurements[key + (event['verdict'],)] += 1
            latest = event

    lines = ['## Plumb ' + ('counts for review' if share else 'local report'), '']
    if latest and not share:
        result = f"{latest['mode']} · {latest['verdict']}"
        if 'speedup_x' in latest:
            result += f" · primary {latest['speedup_x']:.4g}×"
        lines += [f"Latest measurement · {latest['day']} UTC · v{latest['version']} · {result}", '']
    lines += [f"### Automatic measurements ({sum(measurements.values())})", '']
    if measurements:
        lines += ['| Version | Check | Verdict | Count |', '| --- | --- | --- | ---: |']
        for (version, mode, verdict), count in sorted(measurements.items()):
            lines.append(f'| {version} | {mode} | {verdict} | {count} |')
    else:
        lines.append('No recorded measurements.')
    lines += ['', f'### Agent marks ({sum(marks.values())})', '']
    if marks:
        lines += ['| Version | Mode | Count |', '| --- | --- | ---: |']
        for (version, mode), count in sorted(marks.items()):
            lines.append(f'| {version} | {mode} | {count} |')
    else:
        lines.append('No recorded marks.')
    lines += ['', 'Counts cover the retained history. Replays count again. A suite counts once.',
              'Agent marks are self-reported. Neither source counts unique users or merged changes.']
    if skipped:
        lines.append(f'\nSkipped {skipped} unreadable or unsupported records.')
    return '\n'.join(lines)


def parse_options(argv):
    if not argv:
        return False, None
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--share', action='store_true', help='preview counts only, without dates or ratios')
    action.add_argument('--mark', choices=MODES, help='record one agent-reported task without a measurement')
    args = parser.parse_args(argv)
    return args.share, args.mark


def main():
    share, mark = parse_options(sys.argv[1:])
    if not share and not mark and Path('.plumb').is_dir():
        try:
            from plumb_memory import ProjectMemory
            summary = ProjectMemory(Path.cwd()).summary()
            if summary:
                print(summary + '\n')
        except (ImportError, OSError, ValueError):
            print('Cannot read project decisions.', file=sys.stderr)
    try:
        path = history_path()
        if path is None:
            print('Local telemetry is off. To opt in, set PLUMB_TELEMETRY_DIR to a private absolute directory.')
            return 2 if mark else 0
        if mark:
            append_event(path, 'agent', mark)
            return 0
        if not share:
            enabled = False
            if (path.parent / SHARING_STATE).exists():
                try:
                    from plumb_usage import sharing_enabled
                    enabled = sharing_enabled(path.parent)
                except ImportError:
                    print('Optional usage sharing is unavailable.', file=sys.stderr)
            print('Usage sharing · ' + ('on · metrics.tohumi.com' if enabled else 'off') + '\n')
        try:
            stream = open_history(path, append=False)
        except FileNotFoundError:
            print(render_report([], share))
        else:
            with stream:
                print(render_report(read_history(stream), share))
        return 0
    except (OSError, ValueError):
        print('Cannot access Plumb history. Check the directory and private file permissions.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
