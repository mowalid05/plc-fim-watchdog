# SOC searches (Splunk SPL templates)

Create index `plc_fim`, use sourcetype `plc:fim:json`. Deduplicate by session_id and sequence if rotations are replayed. The dashboard and queries are supplied but have **not been executed on a live Splunk installation**. Confirm field extraction and event timestamps in your lab.

## Critical alert (schedule every minute; suppress repeats by session_id/sequence)
```spl
index=plc_fim sourcetype=plc:fim:json severity=CRITICAL earliest=-5m
| dedup session_id sequence
| table _time host event path message baseline_id session_id sequence
```

## Missing heartbeat (inventory required, catches hosts never seen)
Create a lookup `plc_expected_monitors.csv` with columns `host,monitored_root`, matching exact heartbeat values. Configure every minute with a 90 s threshold for the default 30 s heartbeat; adjust for scan time and ingestion lag.
```spl
index=plc_fim sourcetype=plc:fim:json event=HEARTBEAT earliest=-10m
| stats latest(_time) as last_seen by host monitored_root
| inputlookup append=true plc_expected_monitors.csv
| stats max(last_seen) as last_seen by host monitored_root
| where isnull(last_seen) OR now()-last_seen>90
| eval status=if(isnull(last_seen),"MISSING","STALE")
```
Without the lookup, a host that never reports (or falls outside the search window) cannot be detected. Use ingestion-time monitoring too if timestamps are delayed or manipulated.

## Windows attribution: correlation candidates, not proof of authorship
Requires the Windows Security input, Audit File System success and a scoped SACL for write/delete access on the protected tree. Normalize field names first for your Windows add-on. Example assumes `EventCode`, `ObjectName`, `SubjectUserName`, `ProcessName`, `AccessMask`; verify with your actual events. Restrict to relevant write/delete access masks in your deployment. The 5-minute time bin can miss boundary events and can match unrelated users; investigate rather than assign automatic blame.
```spl
(index=plc_fim sourcetype=plc:fim:json (event=HASH_MISMATCH OR event=FILE_ADDED OR event=FILE_DELETED)) OR (index=windows EventCode=4663)
| spath
| eval target=if(index="plc_fim",lower(monitored_root."/".path),lower(ObjectName))
| eval target=replace(target,"\\\\","/")
| where isnotnull(target)
| bin _time span=5m
| stats values(event) as fim_events values(SubjectUserName) as candidate_users values(ProcessName) as candidate_processes values(AccessMask) as access_masks by host target _time
| where isnotnull(fim_events)
```

## PLC engineering download correlation (external vendor telemetry required)
Normalize vendor logs into index `ot_engineering`, fields `asset`, `controller_id`, `action`, `user`, `host`, `_time`. Map `asset` to `details.asset` from FIM using your asset inventory. Example is a coarse 5-minute correlation, not confirmation that changed bytes were downloaded.
```spl
(index=plc_fim sourcetype=plc:fim:json severity=CRITICAL event=HASH_MISMATCH) OR (index=ot_engineering action=plc_download)
| spath
| eval asset=coalesce(asset,'details.asset')
| bin _time span=5m
| stats values(event) as fim_events values(action) as actions values(controller_id) as controllers values(user) as candidate_users by asset _time
| where mvfind(fim_events,"HASH_MISMATCH")>=0 AND mvfind(actions,"plc_download")>=0
```

## Change triage
```spl
index=plc_fim sourcetype=plc:fim:json event=HASH_MISMATCH
| spath
| table _time host path severity details.change_kind details.changed_fields{} details.authorization
```

## Official configuration references
- Splunk timestamp formats: https://help.splunk.com/en/splunk-cloud-platform/get-started/get-data-in/9.2.2406/configure-timestamps/configure-timestamp-recognition
- Splunk monitor input: https://help.splunk.com/en/splunk-enterprise/get-started/get-data-in/9.4/get-data-from-files-and-directories/monitor-files-and-directories-with-inputs.conf
- Windows event 4663: https://learn.microsoft.com/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-4663
