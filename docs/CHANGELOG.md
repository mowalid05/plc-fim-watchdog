# v2 change record

Preserved: original eight engineering mock files, SHA-256 hashing approach (64 KiB chunks), event classification defaults, temporary-file filters, original CLI commands/default paths, JSONL log fields and the seven original regression test scenarios. No additional runtime package beyond watchdog.

Changed: baseline validation and atomic update; version 2 metadata and signed severity policy; explicit approved rebaseline; optional externally pinned baseline ID; robust audit failures; observer startup sequence and event filtering; periodic reconciliation; heartbeats; authenticated bounded/rotating log; contextual metadata. The original demo CLI remains but uses harmless mock changes instead of changing industrial logic. The original real-time regression test waits specifically for a mismatch (not a heartbeat) and is skipped only when native dependency is unavailable. Original sample output is retained as historical v1 evidence, not current measurements.

Added: support module, 29 new automated tests, benchmark runner and raw results, Splunk parsing/dashboard/queries, Windows auditing guide, external evidence contract, validation matrix. Local trust boundary remains: actual approvals/ACLs/remote immutable evidence and vendor collectors are deployment dependencies. No live Windows or Splunk validation was performed.
