"""Small independent hardening helpers; standard library only."""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import re
import stat
import tempfile
from pathlib import Path

SEVERITIES = {'INFO', 'WARNING', 'HIGH', 'CRITICAL'}
HEX = re.compile(r'[0-9a-f]{64}\Z')
MAX_ANALYSIS = 256 * 1024


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.fim-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def is_link(path: Path):
    st = path.lstat()
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)


def outside(root: Path, *paths: Path):
    for path in paths:
        if path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f'Security state must be outside monitored root: {path}')
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError('Manifest, key and log paths must be distinct')


def policy_load(path: Path | None):
    policy = json.loads(path.read_text(encoding='utf-8-sig')) if path else {}
    return validate_policy(policy)


def validate_policy(policy):
    if not isinstance(policy, dict) or set(policy) - {'file_overrides'}:
        raise ValueError('Invalid policy: expected file_overrides only')
    overrides = policy.get('file_overrides', {})
    if not isinstance(overrides, dict):
        raise ValueError('file_overrides must be an object')
    for p, s in overrides.items():
        validate_rel(p)
        if s not in SEVERITIES - {'INFO'}:
            raise ValueError(f'Invalid severity for {p}')
    return {'file_overrides': overrides}


def validate_rel(p):
    if not isinstance(p, str) or not p or '\\' in p or ':' in p or '\x00' in p or any(x in ('', '.', '..') for x in p.split('/')):
        raise ValueError(f'Invalid relative file path: {p!r}')


def validate_manifest(body):
    if not isinstance(body, dict) or body.get('version') not in (1, 2) or body.get('algorithm') != 'sha256':
        raise ValueError('Unsupported manifest schema')
    files = body.get('files')
    if not isinstance(files, dict):
        raise ValueError('Manifest files must be an object')
    for p, meta in files.items():
        validate_rel(p)
        if not isinstance(meta, dict) or not isinstance(meta.get('sha256'), str) or not HEX.fullmatch(meta['sha256']):
            raise ValueError(f'Invalid SHA-256 entry: {p}')
    if body['version'] == 2:
        if not isinstance(body.get('root_path'), str) or not isinstance(body.get('baseline_id'), str) or not re.fullmatch(r'[0-9a-f]{32}', body['baseline_id']):
            raise ValueError('Missing baseline identity')
        validate_policy(body.get('policy', {}))


# Limited lexical comparison, not a compiler: preserve strings, token boundaries,
# punctuation and case. Nested/unterminated comments or unknown syntax fall back.
TOKEN = re.compile(r"\s+|\(\*|//[^\r\n]*|'(?:[^'\r\n$]|\$.)*'|\"(?:[^\"\r\n$]|\$.)*\"|[A-Za-z_][A-Za-z_0-9]*|[0-9]+(?:\.[0-9]+)?|:=|<=|>=|<>|\*\*|\.\.|[+\-*/=<>:;,.()\[\]#%&^]", re.ASCII)


def st_tokens(text):
    tokens = []
    pos = 0
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            return None
        token = m.group()
        pos = m.end()
        if token == '(*':
            end = text.find('*)', pos)
            if end < 0 or '(*' in text[pos:end]:
                return None
            pos = end + 2
        elif not token.isspace() and not token.startswith('//'):
            tokens.append(token)
    return tokens


def json_fields(value, path='', out=None):
    if out is None:
        out = {}
    # Include container kind to distinguish {} from [] and avoid path collisions.
    if isinstance(value, dict):
        out[path] = digest(['object'])
        for key, val in value.items():
            json_fields(val, path + '/' + key.replace('~', '~0').replace('/', '~1'), out)
    elif isinstance(value, list):
        out[path] = digest(['array'])
        for i, val in enumerate(value):
            json_fields(val, path + '/' + str(i), out)
    else:
        out[path] = digest(['value', value])
    return out


def analysis_metadata(path, expected_hash):
    if path.suffix.lower() not in {'.st', '.scl', '.json'}:
        return {}
    try:
        with path.open('rb') as f:
            raw = f.read(MAX_ANALYSIS + 1)
        if len(raw) > MAX_ANALYSIS or hashlib.sha256(raw).hexdigest() != expected_hash:
            return {}
        text = raw.decode('utf-8-sig')
        if path.suffix.lower() == '.json':
            def unique(pairs):
                result = {}
                for k, v in pairs:
                    if k in result:
                        raise ValueError('duplicate JSON key')
                    result[k] = v
                return result
            value = json.loads(text, object_pairs_hook=unique)
            return {'kind': 'json', 'fields': json_fields(value)}
        tokens = st_tokens(text)
        if tokens is not None:
            return {'kind': 'st_lexical', 'token_hash': digest(tokens)}
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def describe_change(old, new):
    if old.get('kind') != new.get('kind') or not old:
        return {'change_kind': 'byte_change_unclassified'}
    if old['kind'] == 'st_lexical':
        return {'change_kind': 'st_tokens_unchanged' if old['token_hash'] == new['token_hash'] else 'st_tokens_changed'}
    a, b = old['fields'], new['fields']
    changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    return {'change_kind': 'json_fields_changed' if changed else 'json_structure_unchanged',
            'changed_fields': changed[:50], 'changed_field_count': len(changed)}


def log_key(key):
    return hmac.new(key, b'plc-fim/log-auth/v1', hashlib.sha256).digest()


def log_tag(record, key):
    return hmac.new(log_key(key), canonical(record), hashlib.sha256).hexdigest()


def verify_logs(paths, key):
    """Chronological files; validate records and observed per-session sequence."""
    sessions = {}
    count = 0
    issues = []
    for path in paths:
        with path.open(encoding='utf-8') as fh:
            for i, line in enumerate(fh, 1):
                count += 1
                try:
                    record = json.loads(line)
                    tag = record.pop('record_hmac')
                    sid, seq = record['session_id'], record['sequence']
                    if not hmac.compare_digest(tag, log_tag(record, key)):
                        raise ValueError('invalid record HMAC')
                    previous = sessions.get(sid)
                    if previous is None:
                        if seq != 1 or record['previous_hmac'] != '':
                            issues.append(f'{path.name}:{i}: session prefix unavailable (rotation or deletion)')
                    elif seq != previous[0] + 1 or record['previous_hmac'] != previous[1]:
                        raise ValueError('sequence or chain discontinuity')
                    sessions[sid] = (seq, tag)
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    issues.append(f'{path.name}:{i}: {exc}')
    return count, issues
