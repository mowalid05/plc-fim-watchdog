import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fim_watchdog as fim
import fim_support as support

SAMPLE = fim.DEFAULT_ROOT
LOGIC = 'Boiler_Control/boiler_logic.st'
CONFIG = 'Boiler_Control/controller_config.json'


class Hardening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'PLC_Projects'
        shutil.copytree(SAMPLE, self.root)
        self.manifest, self.key, self.log = [self.base / n for n in ('manifest.json','key','alerts.jsonl')]
        self.m = fim.create_baseline(self.root, self.manifest, self.key)
        self.sink = fim.AlertSink(self.log, quiet=True, key=fim.load_or_create_key(self.key, False))

    def audit(self):
        return fim.verify(self.root, self.manifest, self.key, self.sink)

    def events(self, name):
        return [a for a in self.sink.alerts if a.event == name]

    def mutate(self, name=LOGIC):
        p = self.root / name
        p.write_bytes(p.read_bytes() + b'\n(* benign comment *)\n')

    def start(self, backend='reconcile', interval=.15):
        stop, ready = threading.Event(), threading.Event()
        result = []
        t = threading.Thread(target=lambda: result.append(fim.watch(self.root, self.manifest, self.key, self.sink,
            backend=backend, reconcile_interval=interval, heartbeat_interval=.15,
            debounce=.05, stop_event=stop, ready_event=ready)), daemon=True)
        t.start()
        def cleanup():
            stop.set()
            t.join(5)
            self.assertFalse(t.is_alive())
        self.addCleanup(cleanup)
        self.assertTrue(ready.wait(5), 'watch failed to start')
        return stop, t, result

    def wait_for(self, predicate):
        deadline = time.monotonic()+5
        while time.monotonic()<deadline:
            if predicate():
                return
            time.sleep(.02)
        self.fail('expected event not observed')

    def test_rename_file(self):
        (self.root / LOGIC).rename(self.root / 'renamed.st')
        self.audit()
        self.assertEqual({a.path for a in self.events('FILE_DELETED')}, {LOGIC})
        self.assertEqual({a.path for a in self.events('FILE_ADDED')}, {'renamed.st'})

    def test_missing_key_fails_closed(self):
        self.key.unlink()
        self.mutate()
        self.assertEqual(self.audit(), {})
        self.assertEqual([a.event for a in self.sink.alerts], ['BASELINE_ERROR'])

    def test_malformed_manifest_fails_closed(self):
        self.manifest.write_text('{ broken')
        self.assertEqual(self.audit(), {})
        self.assertEqual([a.event for a in self.sink.alerts], ['BASELINE_ERROR'])

    def test_invalid_key_length(self):
        self.key.write_text('00')
        self.assertEqual(self.audit(), {})
        self.assertTrue(self.events('BASELINE_ERROR'))

    def test_manifest_tamper_no_comparisons(self):
        self.mutate()
        m = json.loads(self.manifest.read_text())
        m['files'][LOGIC]['sha256'] = '0'*64
        self.manifest.write_text(json.dumps(m))
        self.assertEqual(self.audit(), {})
        self.assertEqual([a.event for a in self.sink.alerts], ['BASELINE_TAMPERED'])

    def test_reject_authenticated_invalid_schema(self):
        m = dict(self.m)
        m.pop('hmac_sha256')
        m['files']['../outside'] = m['files'][LOGIC]
        m['hmac_sha256'] = fim.sign(m, fim.load_or_create_key(self.key, False))
        self.manifest.write_text(json.dumps(m))
        self.assertEqual(self.audit(), {})
        self.assertTrue(self.events('BASELINE_ERROR'))

    def test_pinned_baseline_id_rejects_rollback(self):
        previous = self.manifest.read_bytes()
        new = fim.create_baseline(self.root,self.manifest,self.key,replace=True,ticket="T",approver="A")
        self.sink.expected_baseline_id = new["baseline_id"]
        self.manifest.write_bytes(previous)
        self.assertEqual(self.audit(), {})
        self.assertTrue(self.events("BASELINE_ERROR"))

    def test_wrong_root(self):
        other = self.base / 'other' / self.root.name
        shutil.copytree(self.root, other)
        self.assertEqual(fim.verify(other, self.manifest, self.key, self.sink), {})
        self.assertTrue(self.events('BASELINE_ERROR'))

    def test_rebaseline_rejected(self):
        original = self.manifest.read_bytes()
        self.mutate()
        with self.assertRaises(ValueError):
            fim.create_baseline(self.root, self.manifest, self.key)
        with self.assertRaises(ValueError):
            fim.create_baseline(self.root, self.manifest, self.key, replace=True, ticket='CHG-1')
        self.assertEqual(self.manifest.read_bytes(), original)

    def test_approved_version_and_compare(self):
        self.mutate()
        new = fim.create_baseline(self.root, self.manifest, self.key, replace=True, ticket='CHG-1', approver='lab reviewer')
        old, valid = fim.load_baseline(self.manifest.parent/'history'/(self.m['baseline_id']+'.json'), self.key)
        self.assertTrue(valid)
        self.assertEqual(new['parent_id'], old['baseline_id'])
        self.assertEqual(fim.compare_versions(old,new)['changes'][0]['path'], LOGIC)
        self.audit()
        self.assertFalse(self.sink.alerts)

    def test_legacy_v1_compatible(self):
        old = {k:self.m[k] for k in ('created_utc','host','root','algorithm','files')}
        old['version'] = 1
        old['hmac_sha256'] = fim.sign(old, fim.load_or_create_key(self.key,False))
        self.manifest.write_text(json.dumps(old))
        self.audit()
        self.assertFalse(self.sink.alerts)

    def test_read_error_not_clean(self):
        with patch.object(fim,'sha256_file',side_effect=PermissionError('test unreadable')):
            self.assertEqual(self.audit(), {})
        self.assertTrue(self.events('SCAN_ERROR'))

    def test_missing_root(self):
        shutil.rmtree(self.root)
        self.assertEqual(self.audit(), {})
        self.assertTrue(self.events('SCAN_ERROR'))

    def test_comment_change_keeps_critical(self):
        self.mutate()
        self.audit()
        alert = self.events('HASH_MISMATCH')[0]
        self.assertEqual(alert.severity,'CRITICAL')
        self.assertEqual(alert.details['change_kind'],'st_tokens_unchanged')

    def test_token_diff(self):
        p = self.root / 'Line1_Conveyor/main_program.st'
        p.write_bytes(p.read_bytes() + b'\nVAR demo_marker : BOOL; END_VAR\n')
        self.audit()
        self.assertEqual(self.events('HASH_MISMATCH')[0].details['change_kind'],'st_tokens_changed')

    def test_json_fields_and_asset_policy(self):
        fim.create_baseline(self.root,self.manifest,self.key,replace=True,ticket='T',approver='A',policy={'file_overrides':{CONFIG:'CRITICAL'}})
        p = self.root / CONFIG
        data = json.loads(p.read_text()); data['lab_note'] = 'test'; p.write_text(json.dumps(data))
        self.audit()
        a = self.events('HASH_MISMATCH')[0]
        self.assertEqual(a.severity,'CRITICAL')
        self.assertEqual(a.details['changed_fields'],['/lab_note'])

    def test_policy_cannot_downgrade(self):
        fim.create_baseline(self.root,self.manifest,self.key,replace=True,ticket='T',approver='A',policy={'file_overrides':{LOGIC:'WARNING'}})
        self.mutate(); self.audit()
        self.assertEqual(self.events('HASH_MISMATCH')[0].severity,'CRITICAL')

    def test_log_authentication_and_modified_record(self):
        self.mutate(); self.audit()
        key = fim.load_or_create_key(self.key,False)
        self.assertEqual(support.verify_logs([self.log],key),(1,[]))
        data = json.loads(self.log.read_text()); data['severity']='INFO'
        self.log.write_text(json.dumps(data)+'\n')
        self.assertTrue(support.verify_logs([self.log],key)[1])

    def test_log_rotation_and_bounded_memory(self):
        sink = fim.AlertSink(self.log, quiet=True, key=fim.load_or_create_key(self.key,False),max_bytes=1,backups=4,max_alerts=2)
        for i in range(4): sink.emit(fim.Alert('INFO','TEST',str(i),'test'))
        self.assertEqual(len(sink.alerts),2)
        self.assertEqual(sink.counts['INFO'],4)
        paths = [self.log.with_name(self.log.name+f'.{i}') for i in (3,2,1)]+[self.log]
        self.assertEqual(support.verify_logs(paths,sink.key),(4,[]))

    def test_log_sequence_gap(self):
        for i in range(3): self.sink.emit(fim.Alert('INFO','TEST',str(i),'test'))
        lines = self.log.read_text().splitlines(); self.log.write_text(lines[0]+'\n'+lines[2]+'\n')
        self.assertTrue(support.verify_logs([self.log],self.sink.key)[1])

    def test_startup_offline_change(self):
        self.mutate(); self.start()
        self.assertTrue(self.events('HASH_MISMATCH'))

    def test_reconciliation_restore_and_heartbeat(self):
        self.start(); p=self.root/LOGIC; original=p.read_bytes(); self.mutate()
        self.wait_for(lambda: self.events('HASH_MISMATCH'))
        p.write_bytes(original)
        self.wait_for(lambda: self.events('RESTORED'))
        self.wait_for(lambda: len(self.events('HEARTBEAT'))>=2)
        self.assertEqual(len(self.events('HASH_MISMATCH')),1)

    def test_directory_move_reconciliation(self):
        self.start()
        (self.root/'Boiler_Control').rename(self.root/'Moved')
        self.wait_for(lambda: len(self.events('FILE_DELETED'))==3 and len(self.events('FILE_ADDED'))==3)

    def test_watch_rejects_manifest_change(self):
        _, t, result = self.start()
        self.manifest.write_text('{}')
        t.join(5)
        self.assertEqual(result,[2]); self.assertTrue(self.events('BASELINE_TAMPERED'))

    def test_heartbeat_stops_with_monitor(self):
        stop,t,result = self.start()
        self.wait_for(lambda: self.events('HEARTBEAT'))
        stop.set(); t.join(5); count=len(self.events('HEARTBEAT')); time.sleep(.25)
        self.assertEqual(result,[0]); self.assertEqual(len(self.events('HEARTBEAT')),count)

    def test_external_digest_contract(self):
        data = {'algorithm':'sha256','digest_scope':'identical_export_bytes','path':LOGIC,'sha256':self.m['files'][LOGIC]['sha256'],
                'controller_id':'mock','collector':'lab','observed_utc':'2026-01-01T00:00:00Z'}
        self.assertEqual(fim.compare_evidence(self.m,data).event,'EXTERNAL_DIGEST_MATCH')
        data['sha256']='0'*64
        self.assertEqual(fim.compare_evidence(self.m,data).severity,'CRITICAL')
        data['digest_scope']='vendor_crc'
        with self.assertRaises(ValueError): fim.compare_evidence(self.m,data)

    @unittest.skipUnless(importlib.util.find_spec('watchdog'),'native watchdog dependency unavailable')
    def test_native_directory_move(self):
        self.start('native', interval=60)
        (self.root/'Boiler_Control').rename(self.root/'Moved')
        self.wait_for(lambda: len(self.events('FILE_DELETED'))==3 and len(self.events('FILE_ADDED'))==3)

    @unittest.skipUnless(importlib.util.find_spec('watchdog'),'native watchdog dependency unavailable')
    def test_native_no_feedback_from_reads(self):
        self.start('native', interval=60)
        self.mutate(); self.wait_for(lambda:self.events('HASH_MISMATCH'))
        time.sleep(.4); self.assertEqual(len(self.events('HASH_MISMATCH')),1)

    @unittest.skipIf(os.name=='nt','symlink creation may require Windows privilege')
    def test_symlink_rejected(self):
        (self.root/'link.st').symlink_to(self.key)
        self.audit(); self.assertTrue(self.events('SCAN_ERROR'))

if __name__=='__main__': unittest.main()
