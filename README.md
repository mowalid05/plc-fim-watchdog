# PLC Project File Integrity Monitoring (FIM) Watchdog

A file integrity monitoring watchdog that detects unauthorized changes to PLC source and project files on an OT engineering workstation. It is built with Python 3, the [`watchdog`](https://pypi.org/project/watchdog/) library and SHA-256 hashing.

Attacks like Stuxnet and Triton/TRISIS worked by changing controller logic on, or through, engineering workstations. If someone edits a ladder routine, a Structured Text block or a safety set-point without approval, the change can reach the PLC on the next download. This tool catches those edits as they happen, and also catches edits made while it was not running.

## Features

| Capability | Details |
|---|---|
| **Secure baseline** | SHA-256 of every project file, saved in `baseline/manifest.json` |
| **Signed manifest** | HMAC-SHA256 signature. The key is kept outside the monitored tree, so an attacker can't re-hash a tampered file into the baseline |
| **Offline audit** | `verify` compares the current tree with the baseline (exit code `2` = critical) |
| **Real-time watch** | `watch` audits once at startup, then re-hashes files on every create/modify/move/delete event, with debouncing |
| **Severity model** | PLC logic (`.st .scl .L5X .ACD .ap17 .project ...`) → **CRITICAL**; config/tag/IO (`.xml .json .csv ...`) → **HIGH**; deleted files and new logic files → **CRITICAL**; files restored to their baseline hash → **INFO** |
| **SIEM-ready log** | Writes every alert to `logs/fim_alerts.jsonl` as one JSON object per line |
| **Noise filtering** | Ignores editor lock/temp files (`~$*`, `*.tmp`, `*.swp`, ...) and content-identical "touch" events |

## Project layout

```
plc-fim-watchdog/
├── fim_watchdog.py              # the FIM watchdog (baseline / verify / watch)
├── demo_tamper.py               # attack simulation (tamper / restore)
├── engineering_workstation/
│   └── PLC_Projects/            # mock engineering directory
│       ├── Line1_Conveyor/      # main_program.st, safety_interlocks.st, io_map.csv, Line1_Conveyor.L5X
│       └── Boiler_Control/      # boiler_logic.st, hmi_tags.xml, controller_config.json
├── baseline/                    # manifest.json is generated here (git-ignored)
├── docs/sample_realtime_output.txt
└── tests/test_fim.py            # unit + real-time tests
```

## Quick start

```bash
pip install -r requirements.txt

# 1. Create the secure baseline (also creates the HMAC key at ~/.plc_fim/hmac.key)
python fim_watchdog.py baseline

# 2. Confirm everything matches
python fim_watchdog.py verify
```

## Lab: Verify critical alerts

### A. Offline tampering (watchdog not running)

```bash
python demo_tamper.py tamper      # raise boiler trip point, bypass interlock, delete I/O map, inject rogue block
python fim_watchdog.py verify     # -> CRITICAL alerts, exit code 2
python demo_tamper.py restore
```

Sample output:

```
[CRITICAL] HASH_MISMATCH    Boiler_Control/boiler_logic.st - SHA-256 differs from secure baseline - unauthorized modification
                              baseline: 3b18ebeadd6f083f1ac0c93a67b4af43bfac5fecb6f0e06d8a03da1008f803d0
                              current : 872e8720949bc9e9e381f2cb6c6222656dc96ab990bf617a30deb7a1aeb174a6
[HIGH]     HASH_MISMATCH    Boiler_Control/controller_config.json - SHA-256 differs from secure baseline ...
[CRITICAL] FILE_DELETED     Line1_Conveyor/io_map.csv - Baselined PLC project file is missing
[CRITICAL] FILE_ADDED       Line1_Conveyor/payload_backdoor.st - File not present in baseline (possible implant / unapproved logic)
[CRITICAL] HASH_MISMATCH    Line1_Conveyor/safety_interlocks.st - SHA-256 differs from secure baseline ...
[!] 5 integrity alert(s), 4 CRITICAL.
```

`watch` runs the same audit when it starts, so offline changes are reported as soon as the service comes back up.

### B. Real-time detection

```bash
# terminal 1
python fim_watchdog.py watch
# terminal 2
python demo_tamper.py tamper
python demo_tamper.py restore
```

The watcher raises CRITICAL/HIGH alerts within about 0.5 s, then INFO `RESTORED` events once each file matches its baseline hash again. See [docs/sample_realtime_output.txt](docs/sample_realtime_output.txt).

### C. Baseline tampering

If someone edits a hash in `baseline/manifest.json` to "approve" a malicious change, the HMAC check fails and the tool raises `CRITICAL BASELINE_TAMPERED`.

## CLI reference

```
python fim_watchdog.py {baseline,verify,watch}
    --root DIR        PLC project directory (default: engineering_workstation/PLC_Projects)
    --manifest FILE   baseline manifest (default: baseline/manifest.json)
    --key-file FILE   HMAC key (default: ~/.plc_fim/hmac.key, or $FIM_KEY_FILE)
    --log FILE        JSON-lines alert log (default: logs/fim_alerts.jsonl)
    --no-color
```

Exit codes for `verify`: `0` = clean, `1` = non-critical alerts, `2` = critical alerts. Use them to block a PLC download in a change-management pipeline or a scheduled task.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests cover: a clean baseline, offline modification, deletion and addition, config severity, manifest tampering, ignored temp files, and real-time detection followed by restore.

## Hardening notes for real deployments

- Run the watchdog as a dedicated service account. Make the key readable only by that account, or store it in a TPM, HSM or secrets vault.
- Keep a copy of the signed manifest off-host (for example on a historian or SIEM server). That way, deleting the local copy is detectable too.
- Re-baseline only after an approved Management of Change (MOC) and record who approved it.
- Forward `fim_alerts.jsonl` to the SOC (Splunk, Elastic, Wazuh) and correlate alerts with PLC download events.
- Use this alongside controller-side checks: PLC program checksums, key-switch position monitoring, and project versioning (for example Rockwell AssetCentre or Siemens Version Control Interface).

## Disclaimer

All PLC files in this repository are mock data created for education and lab use. They don't contain any real plant configuration.
