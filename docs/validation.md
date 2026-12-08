# Validation and acceptance matrix

Executed in isolated Linux/Python 3.13.5 with no external dependencies available. `docs/test-results.txt` is the captured suite output; `docs/cli-smoke-test.txt` records a clean standalone CLI run. No real controller or Splunk server was accessed.

| ID | Scenario | Evidence/status |
|---|---|---|
| TC-01 | Approved files clean | PASS |
| TC-02 | Offline PLC source modification | PASS (unit + CLI) |
| TC-03 | Native real-time modification | SKIPPED; install watchdog and rerun |
| TC-04 | Configuration modification | PASS |
| TC-05 | Baselined file deletion | PASS |
| TC-06 | New PLC source file | PASS |
| TC-07 | Rename file | PASS (offline audit) |
| TC-08 | Restore during monitoring | PASS (reconciliation); native pending |
| TC-09 | Manifest integrity violation | PASS; refuses further comparison |
| TC-10 | Temporary file filtering | PASS |
| TC-11 | Offline change detected at startup | PASS (reconciliation) |
| TC-12 | Missing/invalid key | PASS |
| TC-13 | Malformed manifest | PASS |
| TC-14 | Monitor unavailable | PASS for heartbeat cessation; live SOC alert pending |
| TC-15 | Entire directory move | PASS (reconciliation); native pending |
| TC-16 | Unapproved baseline replacement | PASS (unit + CLI) |
| TC-17 | Approved rebaseline and version diff | PASS |
| TC-18 | Old signed baseline rollback with independent ID pin | PASS |
| TC-19 | Wrong root / invalid manifest schema | PASS |
| TC-20 | Unreadable file/missing root | PASS |
| TC-21 | ST lexical context and severity preservation | PASS |
| TC-22 | JSON changed paths and asset escalation | PASS |
| TC-23 | Log tampering, sequence gap, rotation, memory bound | PASS |
| TC-24 | External evidence match/mismatch/scope check | PASS (mock evidence) |
| TC-25 | Legacy v1 manifest compatibility | PASS |
| TC-26 | Link rejection | PASS (Linux) |
| TC-27 | Native read-event feedback suppression | SKIPPED; dependency unavailable |
| TC-28 | Live Windows/Splunk ingestion, attribution and PLC download correlation | Not executed; external systems required |

## Measured performance

See `../benchmarks/results/summary.json` and `scale_runs.csv`. Three repeated baseline/verify operations per tree size using 1 KiB synthetic files. Median wall time and CPU time; separate allocation measurement with tracemalloc. Monitor benchmark uses a 200 ms reconciliation interval, one mock source file, 10 persistent modifications/restorations and five benign touch/temporary-file operations. Latency is measured from immediately before the test write to completion of local alert logging. No transport or SIEM delay is measured. Idle CPU is normalized to one logical CPU over two seconds. Python allocation peak is not total process RSS. Small sample detection/false-alert rates are descriptive, not generalizable guarantees.

## Windows acceptance checklist

- Install `watchdog` and rerun every test. Capture native modification/restoration and directory rename events.
- Execute benchmark locally; `summary.json` should contain both native and reconciliation runs. Use Task Manager/Performance Monitor if whole-process memory is required.
- Verify Windows NTFS ACLs on the code, key, baseline/history and logs. Confirm forwarder can read but cannot alter key or reference files.
- Validate Splunk index ingestion, timestamps, parsed JSON fields, deduplication, rotation and dashboard. Trigger a missing heartbeat by stopping the monitor; verify an alert for the inventory entry.
- Enable scoped Windows file audit in the VM and correlate actual event 4663 evidence. Validate vendor-specific download logs separately if available; do not claim controller-side attestation from mock evidence.
