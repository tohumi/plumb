"""Project decisions. Import from the trusted skill, never from a checkout being reviewed."""

import ast
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import runpy
import tempfile
import unicodedata

from plumb_symbols import symbol_hashes

# Reuse the standalone filter's bounded reader, strict JSON parser and exact gates.
_filter = runpy.run_path(str(Path(__file__).resolve().with_name('plumb-ab.py')))
_ID = re.compile(r'D[0-9]{3,9}')
_HASH = re.compile(r'[0-9a-f]{64}')
_ROLES = ('source', 'caller', 'contract', 'dependency', 'config', 'test', 'harness')
_STATES = ('proposed', 'verified', 'disputed', 'superseded', 'archived')
_LIMIT = 16384
_FIELDS = {'schema', 'id', 'key', 'decision', 'why', 'rejected', 'reconsider_when',
           'anchors', 'commit', 'date', 'status', 'suite'}


def _require(ok):
    if not ok:
        raise ValueError('Invalid Plumb decision or anchor.')


def _text(value, limit):
    _require(isinstance(value, str) and 0 < len(value) <= limit and value.strip()
             and all(not unicodedata.category(c).startswith('C') for c in value))


def _parts(relative):
    _text(relative, 512)
    _require(not PureWindowsPath(relative).drive and '\\' not in relative)
    parts = relative.split('/')
    _require(all(p not in ('', '.', '..') and p.lower() != '.git' for p in parts))
    return parts


def _inside(root, relative):
    for part in _parts(relative):
        root = root / part
        _require(not root.is_symlink())
    return root


def _selector(value):
    _text(value, 384)
    path, sep, symbol = value.partition('::')
    _parts(path)
    if sep:
        _require(all(p.isidentifier() or (not _python(path) and re.fullmatch(r'[\w$-]+[!?]?', p))
                     for p in symbol.split('.')))
    return path, symbol


def _python(path):
    return path.lower().endswith(('.py', '.pyi', '.pyw'))


def _fingerprint(root, selector, cache, previous=None):
    path, symbol = _selector(selector)
    if selector in cache:
        return cache[selector]
    data, _ = _filter['open_regular_nofollow'](_inside(root, path), 4 << 20)
    if symbol and _python(path):
        node = ast.parse(data.decode('utf-8-sig'), type_comments=True)
        for part in symbol.split('.'):
            matches = [n for n in node.body if isinstance(n, (ast.ClassDef, ast.FunctionDef,
                                                               ast.AsyncFunctionDef)) and n.name == part]
            _require(len(matches) == 1)
            node = matches[0]
        data = ast.dump(node, include_attributes=False).encode()
    digest = hashlib.sha256(data).hexdigest()
    if symbol and not _python(path):
        # The file baseline survives changes to PATH and parser availability.
        if previous and (previous['file'] == digest or previous['symbol'] is None):
            return dict(file=digest, symbol=None)
        key = (path, digest, '.' in symbol)
        if key not in cache:
            cache[key] = symbol_hashes(path, data, '.' in symbol)
        digest = dict(file=digest, symbol=cache[key].get(symbol))
    cache[selector] = digest
    return digest


def _same(original, current):
    if isinstance(original, dict):
        return (original['file'] == current['file'] or
                (original['symbol'] is not None and original['symbol'] == current['symbol']))
    return original == current


def _score(plan):
    digest = hashlib.sha256()
    payload = _filter['evaluate_suite'](['--suite', str(Path(plan).absolute())], evidence_hash=digest)
    if (payload['exit_code'] == 2 or 'extra_files' in payload
            or any(c['verdict'] == 'INVALID' for c in payload['cases'].values())):
        raise ValueError('Cannot replay incomplete or invalid suite evidence.')
    return dict(plan=payload['plan_sha256'], inputs=digest.hexdigest(), verdict=payload['verdict'],
                results=hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest())


def _validate(row, ident):
    _require(row.keys() == _FIELDS and row['id'] == ident and _ID.fullmatch(ident)
             and type(row['schema']) is int and row['schema'] in (1, 2) and row['status'] in _STATES)
    _text(row['key'], 80)
    _text(row['decision'], 160)
    for field in ('why', 'rejected', 'reconsider_when'):
        _text(row[field], 600)
    _text(row['date'], 10)
    datetime.strptime(row['date'], '%Y-%m-%d')
    if row['commit'] is not None:
        _text(row['commit'], 64)
        _require(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', row['commit']))
    anchors = row['anchors']
    _require(isinstance(anchors, dict) and anchors and anchors.keys() <= set(_ROLES))
    for group in anchors.values():
        _require(isinstance(group, dict) and group)
        for target, digest in group.items():
            path, symbol = _selector(target)
            if symbol and not _python(path):
                _require(row['schema'] == 2 and isinstance(digest, dict) and digest.keys() == {'file', 'symbol'})
                _require(digest['symbol'] is None or
                         (isinstance(digest['symbol'], str) and _HASH.fullmatch(digest['symbol'])))
                digest = digest['file']
            _require(isinstance(digest, str) and _HASH.fullmatch(digest))
    _require(sum(map(len, anchors.values())) <= 32)
    suite = row['suite']
    if suite is not None:
        _require(isinstance(suite, dict) and suite.keys() == {'plan', 'inputs', 'verdict', 'results'}
                 and suite['verdict'] in ('ACCEPT', 'REJECT'))
        for key in ('plan', 'inputs', 'results'):
            _require(isinstance(suite[key], str) and _HASH.fullmatch(suite[key]))


def _markdown(row):
    _validate(row, row['id'])
    if row['status'] == 'verified':
        row = dict(row, reviewed=_review_digest(row))
    body = json.dumps(row, ensure_ascii=False, indent=2)
    data = f"# {row['id']}\n\n```json\n{body}\n```\n".encode()
    _require(len(data) <= _LIMIT)
    return data


def _review_digest(row):
    """Detect edits after review. This is not an identity or trust check."""
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()


def _read(path):
    raw, _ = _filter['open_regular_nofollow'](path, _LIMIT)
    title = f'# {path.stem}\n\n```json\n'.encode()
    raw = raw.replace(b'\r\n', b'\n')
    _require(raw.startswith(title) and raw.endswith(b'\n```\n'))
    row = _filter['load_strict_json'](raw[len(title):-len(b'\n```\n')])
    reviewed = row.pop('reviewed', None)
    _validate(row, path.stem)
    if row['status'] == 'verified' and reviewed != _review_digest(row):
        row['status'] = 'disputed'
    return row


def _short(value, width):
    return value if len(value) <= width else value[:width-1] + '…'


class ProjectMemory:
    """One worktree. Rebuild the small index per query, fingerprint only matching records."""

    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.directory = _inside(self.root, '.plumb/decisions')

    def _path(self, ident):
        _require(isinstance(ident, str) and _ID.fullmatch(ident))
        return _inside(self.root, f'.plumb/decisions/{ident}.md')

    def save_decision(self, ident, *, key, decision, why, rejected, reconsider_when,
                      anchors, commit=None, plan=None, approved=False):
        """Create only. Call on explicit request. Approval concerns the decision, never the benchmark."""
        path = self._path(ident)
        _require(type(approved) is bool and isinstance(anchors, dict) and anchors.keys() <= set(_ROLES))
        frozen, cache = {}, {}
        for role, targets in anchors.items():
            _require(isinstance(targets, list) and 1 <= len(targets) <= 32)
            frozen[role] = {target: _fingerprint(self.root, target, cache) for target in targets}
        schema = 2 if any(isinstance(v, dict) for group in frozen.values() for v in group.values()) else 1
        row = dict(schema=schema, id=ident, key=key, decision=decision, why=why, rejected=rejected,
                   reconsider_when=reconsider_when, anchors=frozen, commit=commit,
                   date=datetime.now(timezone.utc).date().isoformat(),
                   status='verified' if approved else 'proposed', suite=_score(plan) if plan else None)
        data = _markdown(row)
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.directory) as tmp:
            tmp.write(data)
            tmp.flush()
            os.link(tmp.name, path)
        return ident

    def review(self, ident, *, status, expected):
        """Apply a user-approved status change to exactly the reviewed record."""
        path = self._path(ident)
        row = _read(path)
        if row != expected:
            raise ValueError('Decision changed. Read it again before review.')
        if status == 'verified' and self._changes(row, {}):
            raise ValueError('Changed anchors. Save a new decision after rechecking.')
        data = _markdown(dict(row, status=status))
        tmp = tempfile.NamedTemporaryFile(dir=self.directory, delete=False)
        try:
            with tmp:
                tmp.write(data)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    def decision(self, ident):
        return _read(self._path(ident))

    def replay(self, ident, plan):
        """Rescore caller-selected local data. Never execute a stored command or promote a decision."""
        saved = self.decision(ident)['suite']
        if not saved:
            raise ValueError('No linked suite.')
        actual = _score(plan)
        if actual['plan'] != saved['plan']:
            raise ValueError('Different frozen plan.')
        return dict(same_inputs=actual['inputs'] == saved['inputs'],
                    same_results=actual['results'] == saved['results'],
                    previous=saved['verdict'], current=actual['verdict'])

    def _index(self):
        directory = _inside(self.root, '.plumb/decisions')
        groups = defaultdict(list)
        skipped = 0
        if directory.exists():
            for path in sorted(directory.iterdir()):
                if path.suffix != '.md':
                    continue
                try:
                    row = self.decision(path.stem)
                except (OSError, ValueError, RecursionError, OverflowError):
                    skipped += 1
                    continue
                groups[row['key'].casefold()].append(row)
        return groups, skipped

    def _changes(self, row, cache):
        changed = []
        for role, targets in row['anchors'].items():
            for target, original in targets.items():
                try:
                    current = _fingerprint(self.root, target, cache, original)
                    same = _same(original, current)
                except (OSError, ValueError, SyntaxError, RecursionError, OverflowError):
                    same = False
                if not same:
                    changed.append((role, target))
        return changed

    def _assess(self, row, group, cache):
        changes = self._changes(row, cache)
        status = row['status']
        evidence = 'unreplayed' if row['suite'] else 'unlinked'
        if changes:
            evidence = 'stale'
        if status == 'verified':
            choices = {r['decision'] for r in group if r['status'] == 'verified'}
            if len(choices) > 1 or any(r['status'] == 'disputed' for r in group):
                status = 'disputed'
            elif any(role not in ('test', 'harness') for role, _ in changes):
                status = 'stale'
        file_only = [s for group in row['anchors'].values() for s, value in group.items()
                     if isinstance(value, dict) and value['symbol'] is None]
        return dict(status=status, evidence=evidence, changes=changes, file_only=file_only)

    def inspect(self, ident):
        groups, _ = self._index()
        row = self.decision(ident)
        return self._assess(row, groups[row['key'].casefold()], {})

    def _matches(self, targets, topic):
        targets = set(targets)
        paths = {_selector(t)[0] for t in targets}
        words = set(re.findall(r'\w{3,}', topic.casefold()))
        groups, skipped = self._index()
        hits = []
        for key, group in groups.items():
            seen = set()
            for row in group:
                if row['status'] in ('superseded', 'archived'):
                    continue
                selectors = {s for g in row['anchors'].values() for s in g}
                terms = ' '.join([key, row['decision'], row['why'], row['rejected'], row['reconsider_when'], *selectors])
                score = (bool(selectors.intersection(targets)), bool(paths & {s.split('::')[0] for s in selectors}),
                         len(words.intersection(re.findall(r'\w{3,}', terms.casefold()))))
                if not any(score):
                    continue
                signature = json.dumps({k: v for k, v in row.items() if k not in ('id', 'date', 'commit')},
                                       sort_keys=True)
                if signature in seen:
                    continue
                seen.add(signature)
                hits.append((score, row['status'] != 'proposed', row['id'], row, group))
        return sorted(hits, reverse=True), skipped

    def matching_ids(self, *, targets=(), topic=''):
        hits, _ = self._matches(targets, topic)
        return [hit[2] for hit in hits]

    def recall(self, *, targets=(), topic=''):
        """Bounded hints. Targets are worktree-relative selectors, including paths from the diff."""
        hits, skipped = self._matches(targets, topic)
        lines, cache = [], {}
        for _, _, ident, row, group in hits[:3]:
            info = self._assess(row, group, cache)
            hint = f"{ident} [{info['status']}, evidence {info['evidence']}]"
            if info['file_only']:
                hint += ' [file fallback]'
            if info['changes']:
                role, target = info['changes'][0]
                hint += ' changed ' + _short(f'{role} {target}', 64)
            if info['status'] == 'verified':
                hint += ' ' + row['decision']
                if not info['changes']:
                    hint += ' | ' + _short(row['why'], 72)
                hint += ' | revisit ' + _short(row['reconsider_when'], 76)
            else:
                hint += ' review ' + row['key']
            lines.append(_short(hint, 375))
        if len(hits) > 3 or skipped:
            lines.append(f'{max(0, len(hits)-3)} more matches, {skipped} unreadable. Check coverage.')
        return '\n'.join(lines)

    def summary(self):
        groups, skipped = self._index()
        if not groups and not skipped:
            return ''
        counts, cache = Counter(), {}
        for group in groups.values():
            for row in group:
                if row['status'] in ('archived', 'superseded'):
                    counts[row['status']] += 1
                    continue
                info = self._assess(row, group, cache)
                counts[info['status']] += 1
                if info['file_only']:
                    counts['file fallback'] += 1
                if info['evidence'] == 'stale':
                    counts['evidence stale'] += 1
            active = [r['decision'] for r in group if r['status'] == 'verified']
            if len(active) != len(set(active)):
                counts['possible duplicates'] += len(active) - len(set(active))
        if skipped:
            counts['unreadable'] = skipped
        return '### Project decisions\n\n' + ' · '.join(f'{k} {n}' for k, n in sorted(counts.items()))
