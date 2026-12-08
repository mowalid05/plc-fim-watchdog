# Controller-side evidence integration contract

A controller checksum is often vendor-specific and is not generally the SHA-256 of the workstation's exported project file. Do not compare incompatible digest types. This implementation accepts **only** an externally obtained SHA-256 of identical exported artifact bytes. It does not connect to a PLC, read a live checksum, authenticate a collector, validate freshness, or prove the running program. A future vendor adapter must authenticate its collector, verify freshness, document equivalence of exported artifacts and digest scope, and obtain evidence through an approved read-only interface.

Example using the local lab file as a mock collector (not independent evidence):
```powershell
$p = 'Boiler_Control/boiler_logic.st'
$h = (Get-FileHash (Join-Path '.\engineering_workstation\PLC_Projects' $p) -Algorithm SHA256).Hash.ToLower()
@{ algorithm='sha256'; digest_scope='identical_export_bytes'; path=$p; sha256=$h; controller_id='MOCK-BOILER'; collector='lab-example'; observed_utc=(Get-Date).ToUniversalTime().ToString('o') } | ConvertTo-Json | Set-Content -Encoding utf8 .\evidence.json
.\.venv\Scripts\python.exe fim_watchdog.py check-evidence --evidence .\evidence.json
```
The result is an `EXTERNAL_DIGEST_MATCH` (INFO) or `EXTERNAL_DIGEST_MISMATCH` (CRITICAL) with `collector_trust=not_verified`. Use a separate log while watching. Inputs with a vendor CRC or unrelated digest scope are rejected. This is a compatibility interface, not operational controller attestation.
