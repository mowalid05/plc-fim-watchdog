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
MANIFEST_VERSION = 1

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
    """Stream a file through SHA-256. Retries briefly if the file is locked
    (common on Windows while an IDE is still writing). Returns None if the
    file disappeared."""
    for attempt in range(retries):
        try:
            h = hashlib.sha256()
            with open(path, "rb") as fh:
                for block in iter(lambda: fh.read(CHUNK), b""):
                    h.update(block)
            return h.hexdigest()
        except FileNotFoundError:
            return None
        except PermissionError:
            time.sleep(0.2 * (attempt + 1))
    raise PermissionError(f"Could not read {path} (locked)")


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


def scan_tree(root: Path) -> dict[str, dict]:
    files: dict[str, dict] = {}
    for dirpath, _dirs, filenames in os.walk(root):
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if is_ignored(p) or not p.is_file():
                continue
            digest = sha256_file(p)
            if digest is None:
                continue
            st = p.stat()
            files[rel(root, p)] = {"sha256": digest, "size": st.st_size, "mtime": st.st_mtime}
    return dict(sorted(files.items()))


def load_or_create_key(key_file: Path, create: bool) -> bytes:
    if key_file.exists():
        return bytes.fromhex(key_file.read_text().strip())
    if not create:
        raise FileNotFoundError(
            f"HMAC key not found at {key_file}. Run `baseline` first or set FIM_KEY_FILE."
        )
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    key_file.write_text(key.hex())
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return key


def _canonical(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def sign(body: dict, key: bytes) -> str:
    return hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()


def create_baseline(root: Path, manifest_path: Path, key_file: Path) -> dict:
    key = load_or_create_key(key_file, create=True)
    body = {
        "version": MANIFEST_VERSION,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "root": root.name,
        "algorithm": "sha256",
        "files": scan_tree(root),
    }
    manifest = {**body, "hmac_sha256": sign(body, key)}
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def load_baseline(manifest_path: Path, key_file: Path) -> tuple[dict, bool]:
    """Return (manifest, signature_ok)."""
    manifest = json.loads(manifest_path.read_text())
    stored = manifest.pop("hmac_sha256", "")
    key = load_or_create_key(key_file, create=False)
    ok = hmac.compare_digest(stored, sign(manifest, key))
    return manifest, ok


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

    def to_dict(self) -> dict:
        return {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "host": socket.gethostname(),
            "source": "plc-fim-watchdog",
            **self.__dict__,
        }


class AlertSink:
    def __init__(self, log_path: Path, color: bool = True, quiet: bool = False):
        self.log_path = log_path
        self.color = color and sys.stdout.isatty()
        self.quiet = quiet
        self.alerts: list[Alert] = []
        self._lock = threading.Lock()
        log_path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, alert: Alert) -> None:
        with self._lock:
            self.alerts.append(alert)
            record = alert.to_dict()
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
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
        return max((SEVERITY_ORDER[a.severity] for a in self.alerts), default=-1)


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
                     "SHA-256 differs from secure baseline - unauthorized modification",
                     entry["sha256"], current_hash)
    return None


def verify(root: Path, manifest_path: Path, key_file: Path, sink: AlertSink) -> dict[str, str | None]:
    """Full offline audit. Returns {rel_path: current_hash} for state tracking."""
    manifest, sig_ok = load_baseline(manifest_path, key_file)
    if not sig_ok:
        sink.emit(Alert("CRITICAL", "BASELINE_TAMPERED", manifest_path.name,
                        "Manifest HMAC signature invalid - baseline cannot be trusted"))
    baseline = manifest["files"]
    current = {k: v["sha256"] for k, v in scan_tree(root).items()}
    for rel_path in sorted(set(baseline) | set(current)):
        alert = evaluate_file(rel_path, current.get(rel_path), baseline)
        if alert:
            sink.emit(alert)
    return {**{k: None for k in baseline}, **current}


# --------------------------------------------------------------------------- #
# Real-time monitoring
# --------------------------------------------------------------------------- #
def watch(root: Path, manifest_path: Path, key_file: Path, sink: AlertSink,
          debounce: float = 0.5, stop_event: threading.Event | None = None) -> None:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    print(f"[*] Startup integrity audit of {root}")
    state = verify(root, manifest_path, key_file, sink)  # catches OFFLINE changes
    if sink.max_severity < SEVERITY_ORDER["WARNING"]:
        print("[+] All files match the secure baseline.")
    baseline = load_baseline(manifest_path, key_file)[0]["files"]

    pending: dict[str, float] = {}
    lock = threading.Lock()
    stop_event = stop_event or threading.Event()

    def queue(path_str: str) -> None:
        p = Path(path_str)
        if is_ignored(p):
            return
        try:
            r = rel(root, p)
        except ValueError:
            return
        with lock:
            pending[r] = time.monotonic()

    class Handler(FileSystemEventHandler):
        def on_any_event(self, event):
            if event.is_directory:
                return
            queue(event.src_path)
            dest = getattr(event, "dest_path", None)
            if dest:
                queue(dest)

    def process(rel_path: str) -> None:
        path = root / rel_path
        current = sha256_file(path) if path.is_file() else None
        if state.get(rel_path, "<unseen>") == current:
            return  # no real content change (duplicate event / touch)
        previous = state.get(rel_path, "<unseen>")
        state[rel_path] = current
        alert = evaluate_file(rel_path, current, baseline)
        if alert:
            sink.emit(alert)
        elif rel_path in baseline and previous != baseline[rel_path]["sha256"]:
            sink.emit(Alert("INFO", "RESTORED", rel_path,
                            "File content restored to baseline hash",
                            baseline[rel_path]["sha256"], current))

    observer = Observer()
    observer.schedule(Handler(), str(root), recursive=True)
    observer.start()
    print(f"[*] Watching {root} (Ctrl+C to stop)")
    try:
        while not stop_event.is_set():
            time.sleep(0.1)
            now = time.monotonic()
            with lock:
                ready = [r for r, t in pending.items() if now - t >= debounce]
                for r in ready:
                    del pending[r]
            for r in ready:
                try:
                    process(r)
                except PermissionError as exc:
                    sink.emit(Alert("WARNING", "READ_ERROR", r, str(exc)))
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
        print("[*] Watchdog stopped.")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.system("")  # enable ANSI colours in Windows console

    ap = argparse.ArgumentParser(description="PLC project File Integrity Monitoring watchdog")
    ap.add_argument("command", choices=["baseline", "verify", "watch"])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="PLC project directory to monitor")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="baseline manifest path")
    ap.add_argument("--key-file", type=Path, default=DEFAULT_KEY, help="HMAC key file (keep off the monitored host share)")
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG, help="JSON-lines alert log")
    ap.add_argument("--no-color", action="store_true")
    args = ap.parse_args(argv)

    root = args.root.resolve()
    if not root.is_dir():
        ap.error(f"root directory not found: {root}")

    if args.command == "baseline":
        m = create_baseline(root, args.manifest, args.key_file)
        print(f"[+] Baseline created: {len(m['files'])} files -> {args.manifest}")
        for path, meta in m["files"].items():
            print(f"    {meta['sha256']}  {path}")
        print(f"[+] Manifest signed with HMAC key {args.key_file}")
        return 0

    if not args.manifest.exists():
        ap.error(f"no baseline manifest at {args.manifest}; run `baseline` first")

    sink = AlertSink(args.log, color=not args.no_color)
    if args.command == "verify":
        verify(root, args.manifest, args.key_file, sink)
        if not sink.alerts:
            print("[+] Integrity OK - all files match the secure baseline.")
            return 0
        crit = sum(a.severity == "CRITICAL" for a in sink.alerts)
        print(f"[!] {len(sink.alerts)} integrity alert(s), {crit} CRITICAL. Log: {args.log}")
        return 2 if crit else 1

    watch(root, args.manifest, args.key_file, sink)
    return 0


if __name__ == "__main__":
    sys.exit(main())
