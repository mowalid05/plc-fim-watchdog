#!/usr/bin/env python3
"""
PLC Project File Integrity Monitoring (FIM) Watchdog
====================================================

Detects unauthorized modifications to PLC source/project files stored on an
OT engineering workstation.

  * Builds a SHA-256 baseline manifest of every project file.
  * Signs the manifest with HMAC-SHA256 so the baseline itself can't be
    silently edited to "bless" a tampered file.
  * `verify`  - one-shot offline audit against the baseline.
  * `watch`   - audits once at startup (catches changes made while the
                watchdog was not running), then monitors in real time with
                the `watchdog` library, re-hashing files on every change.
  * Raises CRITICAL alerts for changed/deleted PLC logic files and writes
    every alert to a JSON-lines log for SIEM ingestion.

Usage:
    python fim_watchdog.py baseline [--root DIR]
    python fim_watchdog.py verify   [--root DIR]
    python fim_watchdog.py watch    [--root DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
import socket
import sys
import threading
import time
import uuid
from collections import Counter
from contextlib import contextmanager
import fim_support as support
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE / "engineering_workstation" / "PLC_Projects"
DEFAULT_MANIFEST = HERE / "baseline" / "manifest.json"
DEFAULT_LOG = HERE / "logs" / "fim_alerts.jsonl"
# The HMAC key lives OUTSIDE the monitored tree / repo. In production put it on
# a hardened path readable only by the FIM service account (or in a TPM/HSM).
DEFAULT_KEY = Path(os.environ.get("FIM_KEY_FILE", Path.home() / ".plc_fim" / "hmac.key"))

CHUNK = 64 * 1024
MANIFEST_VERSION = 2

# Files whose modification changes controller behaviour -> CRITICAL.
CRITICAL_EXT = {
    ".st", ".scl", ".il", ".ld", ".fbd", ".sfc",   # IEC 61131-3 source
    ".l5x", ".l5k", ".acd",                         # Rockwell Studio 5000
    ".ap17", ".ap18", ".ap19", ".zap17", ".zap18",  # Siemens TIA Portal
    ".project", ".pro",                             # CODESYS
    ".rss", ".rsp", ".mer", ".apa",                 # RSLogix 500 / FactoryTalk
}
# Configuration / tag / I/O data -> HIGH.
HIGH_EXT = {".xml", ".json", ".csv", ".ini", ".cfg", ".yaml", ".yml"}
# Editor / OS noise that must never trigger alerts.
IGNORED_SUFFIXES = (".tmp", ".swp", ".swx", ".bak", "~", ".lock")
IGNORED_PREFIXES = ("~$", ".~", ".#")
IGNORED_NAMES = {"Thumbs.db", ".DS_Store", "desktop.ini"}

SEVERITY_ORDER = {"INFO": 0, "WARNING": 1, "HIGH": 2, "CRITICAL": 3}
COLORS = {"INFO": "\033[36m", "WARNING": "\033[33m", "HIGH": "\033[35m", "CRITICAL": "\033[1;41;97m"}
RESET = "\033[0m"


# --------------------------------------------------------------------------- #
# Hashing / manifest
# --------------------------------------------------------------------------- #
def sha256_file(path: Path, retries: int = 5) -> str | None:
    """Stream SHA-256; reject links and retry inconsistent or locked reads."""
    for attempt in range(retries):
        try:
            if support.is_link(path):
                raise OSError(f"Symbolic link/reparse point not supported: {path}")
            before = path.stat()
            h = hashlib.sha256()
            with open(path, "rb") as fh:
                for block in iter(lambda: fh.read(CHUNK), b""):
                    h.update(block)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) == (after.st_size, after.st_mtime_ns, after.st_ino):
                return h.hexdigest()
        except FileNotFoundError:
            return None
        except PermissionError:
            pass
        if attempt + 1 < retries:
            time.sleep(0.2 * (attempt + 1))
    raise OSError(f"Could not obtain stable readable file: {path}")


def is_ignored(path: Path) -> bool:
    name = path.name
    return (
        name in IGNORED_NAMES
        or name.startswith(IGNORED_PREFIXES)
        or name.lower().endswith(IGNORED_SUFFIXES)
    )


def classify(rel_path: str) -> str:
    ext = Path(rel_path).suffix.lower()
    if ext in CRITICAL_EXT:
        return "CRITICAL"
    if ext in HIGH_EXT:
        return "HIGH"
    return "WARNING"


def rel(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def scan_tree(root: Path, analyze: bool = False) -> dict[str, dict]:
    if not root.is_dir() or support.is_link(root):
        raise OSError(f"Monitored root unavailable or unsupported: {root}")
    def fail(exc):
        raise exc
    files = {}
    for dirpath, dirs, filenames in os.walk(root, onerror=fail):
        for dirname in dirs:
            if support.is_link(Path(dirpath) / dirname):
                raise OSError(f"Unsupported directory link: {dirname}")
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if is_ignored(p):
                continue
            if support.is_link(p) or not p.is_file():
                raise OSError(f"Unsupported file type: {p}")
            digest = sha256_file(p)
            if digest is None:
                raise OSError(f"File disappeared during scan: {p}")
            st = p.stat()
            meta = {"sha256": digest, "size": st.st_size, "mtime": st.st_mtime}
            if analyze:
                meta["analysis"] = support.analysis_metadata(p, digest)
            files[rel(root, p)] = meta
    return dict(sorted(files.items()))


def load_or_create_key(key_file: Path, create: bool) -> bytes:
    if key_file.exists():
        if support.is_link(key_file):
            raise ValueError("Key cannot be a link")
        if os.name != 'nt' and key_file.stat().st_mode & 0o077:
            raise PermissionError("HMAC key permissions must be 0600 (or stricter)")
        key = bytes.fromhex(key_file.read_text().strip())
        if len(key) != 32:
            raise ValueError("HMAC key must contain exactly 32 bytes")
        return key
    if not create:
        raise FileNotFoundError(f"HMAC key not found: {key_file}")
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(key.hex())
        f.flush()
        os.fsync(f.fileno())
    return key


def _canonical(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def sign(body: dict, key: bytes) -> str:
    return hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()


@contextmanager
def baseline_lock(manifest_path):
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = manifest_path.with_name(manifest_path.name + '.lock')
    fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.close(fd)
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def create_baseline(root: Path, manifest_path: Path, key_file: Path, *,
                    replace=False, ticket=None, approver=None, policy=None) -> dict:
    support.outside(root, manifest_path, key_file)
    with baseline_lock(manifest_path):
        previous = None
        if manifest_path.exists():
            if not replace or not ticket or not ticket.strip() or not approver or not approver.strip():
                raise ValueError("Baseline exists; approved replacement requires rebaseline, ticket and approver")
            previous, valid = load_baseline(manifest_path, key_file)
            if not valid:
                raise ValueError("Cannot replace unauthenticated baseline; recover trusted copy")
            check_root(previous, root)
        elif replace:
            raise ValueError("No existing baseline to replace")
        key = load_or_create_key(key_file, create=previous is None)
        effective_policy = support.validate_policy(policy if policy is not None else (previous or {}).get('policy', {}))
        body = {
            "version": MANIFEST_VERSION,
            "baseline_id": uuid.uuid4().hex,
            "parent_id": (previous or {}).get('baseline_id'),
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "host": socket.gethostname(),
            "root": root.name,
            "root_path": str(root.resolve()),
            "algorithm": "sha256",
            "approval": {"ticket": ticket, "approver": approver},
            "policy": effective_policy,
            "files": scan_tree(root, analyze=True),
        }
        manifest = {**body, "hmac_sha256": sign(body, key)}
        if previous is not None:
            history = manifest_path.parent / 'history' / ((previous.get('baseline_id') or uuid.uuid4().hex) + '.json')
            support.atomic_write(history, manifest_path.read_bytes())
        support.atomic_write(manifest_path, (json.dumps(manifest, indent=2) + "\n").encode())
        return manifest


def load_baseline(manifest_path: Path, key_file: Path) -> tuple[dict, bool]:
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict):
        raise ValueError('Manifest is not an object')
    stored = manifest.pop("hmac_sha256", "")
    key = load_or_create_key(key_file, create=False)
    ok = isinstance(stored, str) and hmac.compare_digest(stored, sign(manifest, key))
    if ok:
        support.validate_manifest(manifest)
    return manifest, ok


def check_root(manifest, root):
    if manifest['version'] == 2 and Path(manifest['root_path']).resolve() != root.resolve():
        raise ValueError('Baseline belongs to a different monitored root')
    if manifest['version'] == 1 and manifest.get('root') != root.name:
        raise ValueError('Legacy baseline root name mismatch')


# --------------------------------------------------------------------------- #
# Alerting
# --------------------------------------------------------------------------- #
@dataclass
class Alert:
    severity: str
    event: str
    path: str
    message: str
    expected_sha256: str | None = None
    actual_sha256: str | None = None
    details: dict | None = None

    def to_dict(self) -> dict:
        return {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "host": socket.gethostname(),
            "source": "plc-fim-watchdog",
            **self.__dict__,
        }


class AlertSink:
    def __init__(self, log_path: Path, color: bool = True, quiet: bool = False, *, key=None, max_bytes=10*1024*1024, backups=5, max_alerts=1000):
        self.log_path = log_path
        self.color = color and sys.stdout.isatty()
        self.quiet = quiet
        self.alerts = []  # compatibility: retain a bounded recent list
        self.max_alerts = max_alerts
        self.counts = Counter()
        self.key = key
        self.max_bytes, self.backups = max_bytes, backups
        self.session_id = uuid.uuid4().hex
        self.sequence = 0
        self.previous_hmac = ''
        self.baseline_id = None
        self.expected_baseline_id = None
        self.root = None
        self.mode = None
        self._lock = threading.Lock()
        log_path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, alert: Alert) -> None:
        with self._lock:
            record = alert.to_dict()
            self.sequence += 1
            record.update(session_id=self.session_id, sequence=self.sequence,
                          baseline_id=self.baseline_id, monitored_root=self.root,
                          mode=self.mode, previous_hmac=self.previous_hmac)
            if self.key is not None:
                record['record_hmac'] = support.log_tag(record, self.key)
            line_json = json.dumps(record) + "\n"
            if self.max_bytes and self.log_path.exists() and self.log_path.stat().st_size + len(line_json.encode()) > self.max_bytes:
                for i in range(self.backups, 0, -1):
                    src = self.log_path if i == 1 else self.log_path.with_name(self.log_path.name + f'.{i-1}')
                    dst = self.log_path.with_name(self.log_path.name + f'.{i}')
                    if src.exists():
                        os.replace(src, dst)
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(line_json)
            self.previous_hmac = record.get('record_hmac', '')
            self.counts[alert.severity] += 1
            self.alerts.append(alert)
            if len(self.alerts) > self.max_alerts:
                del self.alerts[0]
            if self.quiet:
                return
            tag = f"[{alert.severity}]"
            if self.color:
                tag = f"{COLORS[alert.severity]}{tag}{RESET}"
            line = f"{record['timestamp_utc']} {tag} {alert.event:<16} {alert.path} - {alert.message}"
            if alert.expected_sha256 or alert.actual_sha256:
                line += f"\n{'':>30}baseline: {alert.expected_sha256 or '-'}\n{'':>30}current : {alert.actual_sha256 or '-'}"
            print(line, flush=True)

    @property
    def max_severity(self) -> int:
        return max((SEVERITY_ORDER[s] for s in self.counts), default=-1)


# --------------------------------------------------------------------------- #
# Comparison logic (shared by offline verify and real-time watch)
# --------------------------------------------------------------------------- #
def evaluate_file(rel_path: str, current_hash: str | None, baseline_files: dict) -> Alert | None:
    """Compare one file's current state with the baseline. Returns an Alert or
    None if the file matches the baseline."""
    entry = baseline_files.get(rel_path)
    if entry is None:
        if current_hash is None:
            return None
        sev = "CRITICAL" if classify(rel_path) == "CRITICAL" else "WARNING"
        return Alert(sev, "FILE_ADDED", rel_path,
                     "File not present in baseline (possible implant / unapproved logic)",
                     None, current_hash)
    if current_hash is None:
        return Alert("CRITICAL", "FILE_DELETED", rel_path,
                     "Baselined PLC project file is missing", entry["sha256"], None)
    if current_hash != entry["sha256"]:
        return Alert(classify(rel_path) if classify(rel_path) != "WARNING" else "HIGH",
                     "HASH_MISMATCH", rel_path,
                     "SHA-256 differs from secure baseline - unapproved or potentially unauthorized modification",
                     entry["sha256"], current_hash)
    return None


def trusted_baseline(root, manifest_path, key_file, sink):
    try:
        manifest, sig_ok = load_baseline(manifest_path, key_file)
        if not sig_ok:
            sink.emit(Alert("CRITICAL", "BASELINE_TAMPERED", manifest_path.name,
                            "Manifest HMAC invalid; comparisons refused"))
            return None
        check_root(manifest, root)
        if sink.expected_baseline_id and manifest.get('baseline_id') != sink.expected_baseline_id:
            raise ValueError('Baseline ID differs from separately trusted expected ID')
        sink.baseline_id = manifest.get('baseline_id')
        sink.root = str(root.resolve())
        return manifest
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        sink.emit(Alert("CRITICAL", "BASELINE_ERROR", manifest_path.name, str(exc)))
        return None


def enriched_alert(alert, manifest, root, current_hash):
    if alert is None:
        return None
    overrides = manifest.get('policy', {}).get('file_overrides', {})
    # Overrides may elevate, but cannot suppress a critical baseline deviation.
    severity = overrides.get(alert.path, alert.severity)
    if SEVERITY_ORDER[severity] > SEVERITY_ORDER[alert.severity]:
        alert.severity = severity
    alert.details = {'asset': alert.path.split('/')[0], 'authorization': 'unknown'}
    if alert.event == 'HASH_MISMATCH':
        old = manifest['files'][alert.path].get('analysis', {})
        new = support.analysis_metadata(root / alert.path, current_hash)
        alert.details.update(support.describe_change(old, new))
    return alert


def verify(root: Path, manifest_path: Path, key_file: Path, sink: AlertSink) -> dict[str, str | None]:
    """Full offline audit; never compare against an untrusted manifest."""
    sink.mode = 'verify'
    manifest = trusted_baseline(root, manifest_path, key_file, sink)
    if manifest is None:
        return {}
    baseline = manifest['files']
    try:
        current = {k: v['sha256'] for k, v in scan_tree(root).items()}
    except OSError as exc:
        sink.emit(Alert('CRITICAL', 'SCAN_ERROR', str(root), str(exc)))
        return {}
    for rel_path in sorted(set(baseline) | set(current)):
        alert = enriched_alert(evaluate_file(rel_path, current.get(rel_path), baseline), manifest, root, current.get(rel_path))
        if alert:
            sink.emit(alert)
    return {**{k: None for k in baseline}, **current}


# --------------------------------------------------------------------------- #
# Real-time monitoring
# --------------------------------------------------------------------------- #
def watch(root: Path, manifest_path: Path, key_file: Path, sink: AlertSink,
          debounce: float = 0.5, stop_event: threading.Event | None = None,
          reconcile_interval: float = 30, heartbeat_interval: float = 30,
          backend: str = 'native', ready_event: threading.Event | None = None) -> int:
    """Native watchdog + periodic reconciliation; explicit reconciliation-only mode."""
    if debounce < 0 or reconcile_interval <= 0 or heartbeat_interval <= 0:
        raise ValueError('Invalid timing settings')
    sink.mode = 'watch'
    manifest = trusted_baseline(root, manifest_path, key_file, sink)
    if manifest is None:
        return 2
    baseline = manifest['files']
    state = {}
    pending = {}
    lock = threading.Lock()
    full_scan = threading.Event()
    stop_event = stop_event or threading.Event()
    observer = None

    def queue(path_str):
        p = Path(path_str)
        if is_ignored(p):
            return
        try:
            r = p.absolute().relative_to(root.absolute()).as_posix()
            support.validate_rel(r)
        except ValueError:
            return
        with lock:
            pending[r] = time.monotonic()

    def process(r, current):
        previous = state.get(r, '<unseen>')
        if previous == current:
            return
        alert = enriched_alert(evaluate_file(r, current, baseline), manifest, root, current)
        if alert:
            sink.emit(alert)
        elif r in baseline and previous not in ('<unseen>', baseline[r]['sha256']):
            sink.emit(Alert('INFO', 'RESTORED', r, 'File content restored to baseline hash', baseline[r]['sha256'], current))
        elif r not in baseline and previous != '<unseen>' and current is None:
            sink.emit(Alert('INFO', 'RESTORED', r, 'Unregistered file removed; baseline absence restored'))
        if r not in baseline and current is None:
            state.pop(r, None)
        else:
            state[r] = current

    def reconcile():
        current_manifest = trusted_baseline(root, manifest_path, key_file, sink)
        if current_manifest is None:
            return False
        if current_manifest != manifest:
            sink.emit(Alert('CRITICAL', 'BASELINE_CHANGED', manifest_path.name, 'Baseline changed while watching; stop and review before restart'))
            return False
        try:
            current = {k: v['sha256'] for k,v in scan_tree(root).items()}
        except OSError as exc:
            sink.emit(Alert('CRITICAL', 'SCAN_ERROR', str(root), str(exc)))
            return False
        for r in sorted(set(baseline) | set(state) | set(current)):
            process(r, current.get(r))
        return True

    try:
        if backend == 'native':
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
            class Handler(FileSystemEventHandler):
                def on_any_event(self, event):
                    if event.event_type not in ('created', 'modified', 'deleted', 'moved'):
                        return
                    if event.is_directory:
                        # Ignore parent metadata notifications from ordinary saves.
                        if event.event_type != 'modified':
                            full_scan.set()
                        return
                    queue(event.src_path)
                    if getattr(event, 'dest_path', None):
                        queue(event.dest_path)
            observer = Observer()
            observer.schedule(Handler(), str(root), recursive=True)
            observer.start()  # Subscribe before startup scan, eliminating the old gap.
        elif backend != 'reconcile':
            raise ValueError('Unknown backend')
        print(f'[*] Startup integrity audit of {root}', flush=True)
        if not reconcile():
            return 2
        print(f'[*] Watching {root} ({backend}; Ctrl+C to stop)', flush=True)
        if ready_event:
            ready_event.set()
        next_scan = time.monotonic() + reconcile_interval
        next_heartbeat = time.monotonic()
        while not stop_event.is_set():
            now = time.monotonic()
            if observer and (not observer.is_alive() or any(not e.is_alive() for e in observer.emitters)):
                sink.emit(Alert('CRITICAL', 'WATCH_ERROR', str(root), 'Filesystem observer stopped unexpectedly'))
                return 2
            if full_scan.is_set() or now >= next_scan:
                full_scan.clear()
                if not reconcile():
                    return 2
                next_scan = time.monotonic() + reconcile_interval
            with lock:
                ready = [r for r,t in pending.items() if now - t >= debounce]
                for r in ready:
                    del pending[r]
            for r in ready:
                try:
                    path = root / r
                    # No external reads through linked parent directories.
                    if any(support.is_link(parent) for parent in path.parents if parent != root and parent.is_relative_to(root) and parent.exists()):
                        raise OSError('Linked directory not supported')
                    current = sha256_file(path) if path.exists() or path.is_symlink() else None
                    process(r, current)
                except OSError as exc:
                    sink.emit(Alert('HIGH', 'READ_ERROR', r, str(exc)))
                    full_scan.set()
            if now >= next_heartbeat:
                # Health event in the same JSONL stream; consumers filter by event.
                sink.emit(Alert('INFO', 'HEARTBEAT', '.', 'Monitor active', details={
                    'backend': backend, 'baseline_file_count': len(baseline),
                    'deviations': sum(state.get(r) != baseline.get(r, {}).get('sha256') for r in set(state) | set(baseline)),
                    'reconcile_interval_s': reconcile_interval, 'heartbeat_interval_s': heartbeat_interval}))
                next_heartbeat = now + heartbeat_interval
            stop_event.wait(0.05)
    except KeyboardInterrupt:
        return 0
    except (OSError, ImportError, ValueError) as exc:
        sink.emit(Alert('CRITICAL', 'WATCH_ERROR', str(root), str(exc)))
        return 2
    finally:
        if observer and observer.is_alive():
            observer.stop()
            observer.join(timeout=5)
        print('[*] Watchdog stopped.', flush=True)
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.system("")  # enable ANSI colours in Windows console

    ap = argparse.ArgumentParser(description="PLC project File Integrity Monitoring watchdog")
    ap.add_argument("command", choices=["baseline", "rebaseline", "verify", "watch", "compare", "verify-log", "check-evidence"])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="PLC project directory to monitor")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="baseline manifest path")
    ap.add_argument("--key-file", type=Path, default=DEFAULT_KEY, help="HMAC key file (keep off the monitored host share)")
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG, help="JSON-lines alert log")
    ap.add_argument("--no-color", action="store_true")
    ap.add_argument('--ticket', help='Approved change reference (rebaseline)')
    ap.add_argument('--approver', help='Recorded approver (not identity authentication)')
    ap.add_argument('--policy', type=Path, help='Asset-specific severity overrides; authenticated with baseline')
    ap.add_argument('--expected-baseline-id', help='Pin approved ID obtained independently from SOC inventory')
    ap.add_argument('--previous', type=Path, help='Archived signed manifest for compare')
    ap.add_argument('--evidence', type=Path, help='External collector JSON for check-evidence')
    ap.add_argument('--backend', choices=['native', 'reconcile'], default='native')
    ap.add_argument('--debounce', type=float, default=0.5)
    ap.add_argument('--reconcile-interval', type=float, default=30)
    ap.add_argument('--heartbeat-interval', type=float, default=30)
    ap.add_argument('--max-log-bytes', type=int, default=10*1024*1024)
    ap.add_argument('--log-backups', type=int, default=5)
    args = ap.parse_args(argv)
    root = args.root.absolute()
    if args.max_log_bytes < 0 or args.log_backups < 1:
        ap.error('Invalid log rotation settings')
    try:
        support.outside(root, args.manifest, args.key_file, args.log)
    except (ValueError, OSError) as exc:
        print(f'[CRITICAL] CONFIG_ERROR: {exc}', file=sys.stderr)
        return 2
    # A missing/invalid key must still generate an alert, albeit unsigned.
    try:
        key = load_or_create_key(args.key_file, create=False)
    except (OSError, ValueError):
        key = None
    try:
        sink = AlertSink(args.log, color=not args.no_color, key=key,
                         max_bytes=args.max_log_bytes, backups=args.log_backups)
        sink.mode, sink.root = args.command, str(root)
        sink.expected_baseline_id = args.expected_baseline_id
        if args.command in ('baseline', 'rebaseline'):
            m = create_baseline(root, args.manifest, args.key_file,
                                replace=args.command == 'rebaseline', ticket=args.ticket,
                                approver=args.approver,
                                policy=support.policy_load(args.policy) if args.policy else None)
            sink.key = load_or_create_key(args.key_file, create=False)
            sink.baseline_id = m['baseline_id']
            print(f"[+] Baseline created: {len(m['files'])} files -> {args.manifest}")
            for path, meta in m['files'].items():
                print(f"    {meta['sha256']}  {path}")
            sink.emit(Alert('INFO', 'BASELINE_CREATED' if args.command == 'baseline' else 'BASELINE_APPROVED', args.manifest.name,
                            'Authenticated baseline committed', details={'approval': m['approval'], 'parent_id': m['parent_id'], 'file_count': len(m['files'])}))
            return 0
        if args.command == 'verify':
            verify(root, args.manifest, args.key_file, sink)
            if not sink.counts:
                print('[+] Integrity OK - all files match the secure baseline.')
                return 0
            crit = sink.counts['CRITICAL']
            print(f'[!] {sum(sink.counts.values())} integrity alert(s), {crit} CRITICAL. Log: {args.log}')
            return 2 if crit else 1
        if args.command == 'watch':
            return watch(root, args.manifest, args.key_file, sink, debounce=args.debounce,
                         reconcile_interval=args.reconcile_interval, heartbeat_interval=args.heartbeat_interval, backend=args.backend)
        if args.command == 'verify-log':
            if key is None:
                raise ValueError('Valid HMAC key required for log verification')
            paths = sorted((p for p in args.log.parent.glob(args.log.name + '.*') if p.suffix[1:].isdigit()), key=lambda p: int(p.suffix[1:]), reverse=True)
            if args.log.exists():
                paths.append(args.log)
            if not paths:
                raise ValueError('No log files found')
            count, issues = support.verify_logs(paths, key)
            print(json.dumps({'records': count, 'issues': issues}, indent=2))
            return 2 if issues or not count else 0
        manifest = trusted_baseline(root, args.manifest, args.key_file, sink)
        if manifest is None:
            return 2
        if args.command == 'compare':
            if not args.previous:
                raise ValueError('compare requires --previous')
            old, valid = load_baseline(args.previous, args.key_file)
            if not valid:
                raise ValueError('Archived manifest failed HMAC verification')
            check_root(old, root)
            print(json.dumps(compare_versions(old, manifest), indent=2))
            return 0
        if args.command == 'check-evidence':
            if not args.evidence:
                raise ValueError('check-evidence requires --evidence')
            alert = compare_evidence(manifest, json.loads(args.evidence.read_text(encoding='utf-8-sig')))
            sink.emit(alert)
            return 2 if alert.severity == 'CRITICAL' else 0
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(f'[CRITICAL] {args.command.upper()}_ERROR: {exc}', file=sys.stderr)
        # Do not mutate the log being verified on verification failure.
        if args.command != 'verify-log':
            try:
                sink.emit(Alert('CRITICAL', 'COMMAND_ERROR', args.command, str(exc)))
            except (OSError, UnboundLocalError):
                pass
        return 2
    return 2


def compare_versions(old, new):
    a, b = old['files'], new['files']
    changed = []
    for path in sorted(a.keys() | b.keys()):
        if path not in a:
            changed.append({'path': path, 'change': 'added'})
        elif path not in b:
            changed.append({'path': path, 'change': 'deleted'})
        elif a[path]['sha256'] != b[path]['sha256']:
            changed.append({'path': path, 'change': 'modified',
                            'expected_sha256': a[path]['sha256'], 'actual_sha256': b[path]['sha256'],
                            **support.describe_change(a[path].get('analysis', {}), b[path].get('analysis', {}))})
    return {'previous_id': old.get('baseline_id'), 'current_id': new.get('baseline_id'),
            'approval': new.get('approval'), 'changes': changed}


def compare_evidence(manifest, evidence):
    """Compare externally supplied digest of the SAME exported artifact bytes.
    Does not communicate with or attest a controller; collector trust is external.
    """
    if not isinstance(evidence, dict) or evidence.get('algorithm') != 'sha256' or evidence.get('digest_scope') != 'identical_export_bytes':
        raise ValueError('Evidence must declare SHA-256 and identical_export_bytes scope')
    path = evidence.get('path')
    support.validate_rel(path)
    if path not in manifest['files']:
        raise ValueError('Evidence path is not in approved baseline')
    actual = evidence.get('sha256')
    if not isinstance(actual, str) or not support.HEX.fullmatch(actual):
        raise ValueError('Invalid evidence hash')
    for k in ('controller_id', 'collector', 'observed_utc'):
        if not isinstance(evidence.get(k), str) or not evidence[k].strip():
            raise ValueError(f'Missing evidence field: {k}')
    stamp = datetime.fromisoformat(evidence['observed_utc'].replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('Evidence timestamp needs timezone')
    expected = manifest['files'][path]['sha256']
    ok = hmac.compare_digest(expected, actual)
    details = {k: evidence[k] for k in ('controller_id', 'collector', 'observed_utc', 'digest_scope')}
    details.update(collector_trust='not_verified', asset=path.split('/')[0])
    return Alert('INFO' if ok else 'CRITICAL', 'EXTERNAL_DIGEST_MATCH' if ok else 'EXTERNAL_DIGEST_MISMATCH', path,
                 'Supplied export digest matches baseline; collector not authenticated' if ok else 'Supplied export digest differs from baseline; investigate collector and export', expected, actual, details)


if __name__ == '__main__':
    sys.exit(main())
