"""Render a private local snapshot with the operator's authenticated cf CLI."""

from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from plumb_usage import BUCKETS, RELEASE

QUERY = """SELECT day,bucket,n FROM totals WHERE day >= date('now','-89 days')
           AND day <= date('now') AND release = '7.3' ORDER BY day, bucket"""


def cloudflare(*args):
    profile = os.environ.get('PLUMB_CF_PROFILE', 'plumb')
    result = subprocess.run(['cf', *args, '--profile', profile], check=True, stdout=subprocess.PIPE, timeout=30)
    return json.loads(result.stdout)


def snapshot(rows, today):
    days = {str(today - timedelta(days=i)): [0] * len(BUCKETS) for i in reversed(range(90))}
    for row in rows:
        index, n = row['bucket'], row['n']
        if type(index) is not int or not 0 <= index < len(BUCKETS) or type(n) is not int or n <= 0:
            raise ValueError('Unexpected aggregate')
        days[row['day']][index] += n
    template = Path(__file__).with_name('dashboard.html').read_text(encoding='utf-8')
    return (template.replace('/*DATA*/', json.dumps(days)).replace('/*LABELS*/', json.dumps(BUCKETS))
            .replace('RELEASE_LINE', RELEASE))


if __name__ == '__main__':
    database, = [db for db in cloudflare('d1', 'list') if db['name'] == 'plumb-counts']
    result, = cloudflare('d1', 'query', database['uuid'], '--sql', QUERY)
    if not result['success']:
        raise SystemExit('Aggregate query failed.')
    print(snapshot(result['results'], datetime.now(timezone.utc).date()))
