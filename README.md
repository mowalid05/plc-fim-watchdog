# PLC Project File Integrity Monitoring (FIM) Watchdog — v2

A defensive OT engineering workstation laboratory prototype: Python 3.10+, native `watchdog` filesystem notifications, SHA-256 fingerprints, authenticated reference manifests and structured SOC telemetry. All eight original mock project files are preserved byte-for-byte. This system detects deviations from an approved file baseline; it does not infer authorization, control a PLC, or block a download.

## Quick start (Windows PowerShell)

Extract this ZIP to `C:\PLC-FIM`, then:

```powershell
cd C:\PLC-FIM\plc-fim-watchdog-v2
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe fim_watchdog.py baseline
.\.venv\Scripts\python.exe fim_watchdog.py verify
$LASTEXITCODE
```

Activation is unnecessary; use the virtual environment interpreter directly. Default key: `~/.plc_fim/hmac.key` (override via `--key-file` or `FIM_KEY_FILE`). The default baseline and log are `baseline/manifest.json` and `logs/fim_alerts.jsonl`. Never distribute a real key, generated manifest or plant files. The initial `baseline` command must be executed on a known-good mock tree. Verify before using any demo.

### Mandatory offline demonstration

With the monitor stopped:

```powershell
.\.venv\Scripts\python.exe demo_tamper.py tamper
.\.venv\Scripts\python.exe fim_watchdog.py verify
$LASTEXITCODE
.\.venv\Scripts\python.exe demo_tamper.py restore
.\.venv\Scripts\python.exe fim_watchdog.py verify
$LASTEXITCODE
```

The benign demo changes two mock ST comments and JSON whitespace, removes a mock CSV, and adds a comment-only ST artifact. With default policy, expect five deviation alerts (four CRITICAL, one HIGH), exit code 2, then clean verification (0). `st_tokens_unchanged` and `json_structure_unchanged` are analyst context, not proof of harmlessness. Never rebaseline simply to clear an alert.

### Native monitoring (two terminals)

Terminal 1:
```powershell
.\.venv\Scripts\python.exe fim_watchdog.py watch
```
Terminal 2 (same directory):
```powershell
.\.venv\Scripts\python.exe demo_tamper.py tamper
```
Wait until alerts appear in Terminal 1, then in Terminal 2:
```powershell
.\.venv\Scripts\python.exe demo_tamper.py restore
```
Observe restoration events and heartbeat, stop with Ctrl+C. For the actual assignment use the native backend (default). If dependency installation is temporarily unavailable, `watch --backend reconcile --reconcile-interval 1` enables explicitly labeled periodic scanning; this is **not** a native event-driven test. Default debounce is 0.5 s, reconciliation 30 s, heartbeat 30 s. Very short-lived deviations between events/scans can be missed.

## Security and new capabilities

| Feature | Behavior |
|---|---|
| Secure baseline | Atomic creation; HMAC-SHA256; schema validation; v2 root binding; exclusive update lock |
| Fail closed | Invalid/missing key or manifest, wrong root, scan errors produce critical alerts; no comparison with untrusted hashes |
| Approved update | `rebaseline` requires ticket and approver text, archives prior authenticated manifest and records parent ID |
| Rollback check | `--expected-baseline-id` pins a baseline ID retrieved independently from trusted SOC/change records |
| Monitoring | Subscribe before startup audit; periodic full reconciliation; directory move/delete handling; observer liveness checks; heartbeat |
| Change context | Conservative ST lexical fingerprint, JSON changed field paths, signed per-file severity escalation; unknown/binary formats hash-only |
| SOC | JSONL record HMAC and per-session sequence chain, bounded recent alerts, rotation, baseline ID, asset and authorization fields |
| External evidence | Compare SHA-256 of the same exported bytes supplied by an external collector; does not verify controller runtime or collector identity |

Raw file SHA-256 remains authoritative. Semantic analysis is best-effort for UTF-8 ST/SCL and JSON files up to 256 KiB; comments/whitespace can be contextualized but cannot suppress an alert. ST token equivalence is not a compiler or safety assessment. JSON leaf digests reveal changed field paths, not plaintext values, but low-entropy values may still be guessable. No parser is supplied for vendor binary formats.

### Asset policy and baseline lifecycle

Optional asset-specific severity escalation: `baseline --policy config/severity_rules.example.json` at initial enrollment, or on an approved `rebaseline`. Default severity behavior is preserved. Overrides only increase severity; a CRITICAL deletion or logic mismatch cannot be downgraded by policy. Stop the watcher before rebaseline and review the actual changes with the appropriate authority.

```powershell
.\.venv\Scripts\python.exe fim_watchdog.py rebaseline --ticket CHG-001 --approver "Lab reviewer" --policy config/severity_rules.example.json
Get-ChildItem .\baseline\history\*.json
$old = (Get-ChildItem .\baseline\history\*.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
.\.venv\Scripts\python.exe fim_watchdog.py compare --previous $old
```

The ticket/approver fields are self-reported metadata; there is no identity provider, RBAC or approval server. Use a separate authorized approval process. Keep signed baseline copies and current baseline IDs off-host. Example: `verify --expected-baseline-id <trusted ID>`; do not read the ID from a potentially compromised local manifest. Legacy v1 manifests can be verified (root-name binding only); upgrade through approved rebaseline, never silently. If moving the repository, v2 manifests are bound to the original absolute root; create a separately approved baseline for the new root instead of editing the manifest. A stale `.lock` after a crash requires administrator review before removal.

### Log integrity

Stop other writers before running `verify-log`:
```powershell
.\.venv\Scripts\python.exe fim_watchdog.py verify-log
Get-Content .\logs\fim_alerts.jsonl | ForEach-Object { $_ | ConvertFrom-Json } | Format-Table timestamp_utc,severity,event,path
```

Default rotation is 10 MiB with five backups, oldest first verification. `--max-log-bytes 0` disables rotation if external management is used. CLI records are signed with a domain-separated HMAC key; direct library callers must explicitly supply `key` to `AlertSink`. Key-unavailable error records are necessarily unsigned. `verify-log` flags unsigned/modified records, chain gaps and missing prefixes (including ordinary retention rotation); it cannot detect deletion of a complete session or last records without an independent remote checkpoint. Old unsigned v1 logs should be retained separately. Use a single writer per rotating log; concurrent one-shot commands should use a separate `--log` path. Protect and forward logs to off-host storage promptly.

## SOC integration

See [Splunk installation guide](integrations/splunk/README.md), [SPL searches](integrations/splunk/searches.md), [Windows deployment](integrations/windows/README.md) and [external evidence contract](docs/external-evidence.md). The supplied dashboard XML is parsed locally, but ingestion, SPL and alert scheduling need validation in your actual Splunk lab. Correlation requires separately collected Windows Security and vendor engineering telemetry.

## Tests and performance

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe benchmarks/benchmark_fim.py --output benchmarks/local-results
```

See [test evidence](docs/test-results.txt), [validation matrix](docs/validation.md), and `benchmarks/results/summary.json` / `scale_runs.csv` for measured results. Native watchdog tests are explicitly skipped when the package cannot be imported; the benchmark then measures reconciliation only. These synthetic local tests are not a production performance guarantee. For Windows acceptance rerun with `watchdog` installed; any skipped native test is still an open acceptance item.

## CLI

`python fim_watchdog.py {baseline,rebaseline,verify,watch,compare,verify-log,check-evidence} --help`

All original command names, default locations and `--root`, `--manifest`, `--key-file`, `--log`, `--no-color` options remain. Verify returns 0 clean, 1 non-critical alerts, 2 critical/failure. Watch returns 2 on trust/monitor failure, 0 on orderly stop (historical deviations are emitted as alerts, not a process failure). `check-evidence` returns 0 for matching supplied digest, 2 for mismatch/error. The code never sends PLC commands.

## Trust boundary and limitations

Designed for lab use on trusted monitoring software and protected credentials, not an administrator-level adversary. HMAC keys and approval controls require OS protection; the script does not set Windows ACLs. Signed old baselines can be replayed unless independently pinned; the initial baseline must be enrolled securely. No immutable log storage or authenticated vendor collector is provided. Reads are checked for common concurrent modifications and links/reparse points are rejected, but these checks are not a defense against hostile filesystem races. A scan error fails the audit rather than declaring clean. No exact file-level writer identity is inferred from filesystem notifications. Operational deployment requires vendor-specific validation, independent health monitoring, controlled ACLs, backup and recovery, and change management.

## Deliverables (report and presentation)

- `deliverables/PLC_FIM_Watchdog_Final_Report.pdf`: final project report
- `deliverables/PLC_FIM_Watchdog_Presentation.pptx`: presentation with speaker notes
- Edit `deliverables/project_info.json`, then run `deliverables/build/build_all.ps1` to regenerate both from the captured Windows run outputs (`docs/windows-run/`, `benchmarks/windows-results/`).
