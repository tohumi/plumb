"""Voluntary aggregate sharing. Never read the event log or accept a destination from a project."""

from _thread import allocate_lock
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from urllib.parse import quote_from_bytes

HOST = 'metrics.tohumi.com'
RELEASE = '7.3'
BATCH = 8
# Wire order is frozen for v1. Never derive it from dict or report ordering.
BUCKETS = (
    'primary.PASS', 'primary.CONFIRMED_REGRESSION', 'primary.PARITY_MISMATCH',
    'primary.INSUFFICIENT_EVIDENCE', 'guard.PASS', 'guard.CONFIRMED_REGRESSION',
    'guard.PARITY_MISMATCH', 'guard.INSUFFICIENT_EVIDENCE', 'suite.ACCEPT', 'suite.REJECT',
    'agent.performance', 'agent.cost', 'agent.bug', 'agent.stress', 'agent.prune',
)
STATE = 'sharing-v1.sqlite'
EMPTY = '0' * len(BUCKETS)
# Serialize local SQLite connections on macOS too. Never hold this during a POST.
_DB_LOCK = allocate_lock()


def _private(path, folder=False):
    info = path.lstat()
    regular = stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not regular or (os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ValueError('Sharing requires private local storage.')


def _open(directory, *, readonly=False):
    _private(directory, folder=True)
    path = directory / STATE
    _private(path)
    mode = 'ro' if readonly else 'rw'
    # Path.as_uri() imports the HTTP stack on recent Python versions.
    if os.name == 'posix':
        uri = 'file://' + quote_from_bytes(os.fsencode(path))
    elif os.name == 'nt' and path.drive.endswith(':'):
        uri = 'file:///' + quote_from_bytes(os.fsencode(path.as_posix()), safe='/:')
    else:
        uri = path.as_uri()
    return sqlite3.connect(uri + '?mode=' + mode, uri=True, timeout=1)


def _consent_location():
    # A checkout containing a prepared SQLite file cannot opt its readers in.
    return Path.home() / '.local' / 'state' / 'plumb'


def set_sharing(enabled):
    """Only call after an explicit user choice in their trusted environment."""
    from plumb_report import history_path
    history = history_path() if enabled else None
    if (enabled and history is None) or type(enabled) is not bool:
        raise ValueError('Choose a private PLUMB_TELEMETRY_DIR first.')
    directory = _consent_location()
    if enabled and history.parent != directory:
        raise ValueError('Sharing requires PLUMB_TELEMETRY_DIR=$HOME/.local/state/plumb.')
    path = directory / STATE
    if enabled:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        _private(directory, folder=True)
        if not path.exists():
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    elif not path.exists():
        return
    with _DB_LOCK, closing(_open(directory)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS sharing (id INTEGER PRIMARY KEY CHECK(id=1), '
                   'enabled INTEGER NOT NULL, counts TEXT NOT NULL)')
        db.execute('INSERT INTO sharing VALUES(1, ?, ?) ON CONFLICT(id) DO UPDATE SET '
                   'enabled=excluded.enabled, counts=excluded.counts WHERE enabled != excluded.enabled',
                   (int(enabled), EMPTY))


def sharing_enabled(directory):
    try:
        if directory != _consent_location() or not (directory / STATE).exists():
            return False
        with _DB_LOCK, closing(_open(directory, readonly=True)) as db:
            return db.execute('SELECT enabled FROM sharing WHERE id=1').fetchone() == (1,)
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        return False


def _next_batch(directory, bucket):
    with _DB_LOCK, closing(_open(directory)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT counts FROM sharing WHERE id=1 AND enabled=1').fetchone()
        if not row:
            return None
        digits, = row
        if not isinstance(digits, str) or len(digits) != len(BUCKETS) or not digits.isascii() or not digits.isdigit():
            raise ValueError('Invalid local counters.')
        counts = list(map(int, digits))
        if sum(counts) >= BATCH:
            raise ValueError('Invalid batch size.')
        counts[BUCKETS.index(bucket)] += 1
        full = sum(counts) == BATCH
        # Consume before network I/O. Never replay uncertain deliveries.
        db.execute('UPDATE sharing SET counts=? WHERE id=1', (EMPTY if full else ''.join(map(str, counts)),))
        if full:
            return json.dumps([1, RELEASE, counts], separators=(',', ':')).encode('ascii')


def _post(payload):
    import http.client
    import ssl

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    try:
        with closing(http.client.HTTPSConnection(HOST, timeout=2, context=context)) as connection:
            connection.request('POST', '/v1/counts', body=payload, headers={'Content-Type': 'application/json'})
            return connection.getresponse().status == 204
    except http.client.HTTPException:
        return False


def count_event(directory, source, mode, verdict):
    try:
        if directory != _consent_location():
            return
        bucket = 'agent.' + mode if source == 'agent' else mode + '.' + verdict
        payload = _next_batch(directory, bucket)
        if payload is not None and sharing_enabled(directory) and not _post(payload):
            print('Plumb skipped an optional usage batch.', file=sys.stderr)
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        print('Plumb skipped optional usage sharing.', file=sys.stderr)
