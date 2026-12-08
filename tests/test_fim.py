import importlib.util
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fim_watchdog as fim  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "engineering_workstation" / "PLC_Projects"


class FimTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "PLC_Projects"
        shutil.copytree(SAMPLE, self.root)
        self.manifest = self.tmp / "manifest.json"
        self.key = self.tmp / "hmac.key"
        self.log = self.tmp / "alerts.jsonl"
        fim.create_baseline(self.root, self.manifest, self.key)
        self.sink = fim.AlertSink(self.log, color=False, quiet=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def events(self):
        return {(a.event, a.path, a.severity) for a in self.sink.alerts}

    def test_clean_baseline_has_no_alerts(self):
        fim.verify(self.root, self.manifest, self.key, self.sink)
        self.assertEqual(self.sink.alerts, [])

    def test_offline_modification_is_critical(self):
        p = self.root / "Boiler_Control" / "boiler_logic.st"
        p.write_bytes(p.read_bytes() + b"\n(* FIM test *)\n")
        fim.verify(self.root, self.manifest, self.key, self.sink)
        self.assertIn(("HASH_MISMATCH", "Boiler_Control/boiler_logic.st", "CRITICAL"), self.events())

    def test_deleted_and_added_files(self):
        (self.root / "Line1_Conveyor" / "io_map.csv").unlink()
        (self.root / "Line1_Conveyor" / "evil.st").write_text("PROGRAM X END_PROGRAM")
        fim.verify(self.root, self.manifest, self.key, self.sink)
        ev = self.events()
        self.assertIn(("FILE_DELETED", "Line1_Conveyor/io_map.csv", "CRITICAL"), ev)
        self.assertIn(("FILE_ADDED", "Line1_Conveyor/evil.st", "CRITICAL"), ev)

    def test_config_change_is_high(self):
        p = self.root / "Boiler_Control" / "controller_config.json"
        p.write_text(p.read_text() + "\n")
        fim.verify(self.root, self.manifest, self.key, self.sink)
        self.assertIn(("HASH_MISMATCH", "Boiler_Control/controller_config.json", "HIGH"), self.events())

    def test_tampered_manifest_detected(self):
        m = json.loads(self.manifest.read_text())
        target = "Boiler_Control/boiler_logic.st"
        m["files"][target]["sha256"] = "0" * 64  # attacker "re-blesses" a file
        self.manifest.write_text(json.dumps(m))
        fim.verify(self.root, self.manifest, self.key, self.sink)
        self.assertIn(("BASELINE_TAMPERED", "manifest.json", "CRITICAL"), self.events())

    def test_editor_temp_files_ignored(self):
        (self.root / "~$main_program.st").write_text("lock")
        (self.root / "scratch.tmp").write_text("x")
        fim.verify(self.root, self.manifest, self.key, self.sink)
        self.assertEqual(self.sink.alerts, [])

    @unittest.skipUnless(importlib.util.find_spec("watchdog"), "native watchdog dependency unavailable")
    def test_realtime_watch_detects_change(self):
        stop = threading.Event()
        t = threading.Thread(target=fim.watch,
                             args=(self.root, self.manifest, self.key, self.sink),
                             kwargs={"debounce": 0.2, "stop_event": stop}, daemon=True)
        t.start()
        time.sleep(1.0)
        p = self.root / "Line1_Conveyor" / "safety_interlocks.st"
        original = p.read_bytes()
        p.write_bytes(original + b"\n(* FIM live test *)\n")
        deadline = time.time() + 5
        while time.time() < deadline and not any(a.event == "HASH_MISMATCH" for a in self.sink.alerts):
            time.sleep(0.1)
        p.write_bytes(original)
        deadline = time.time() + 5
        while time.time() < deadline and not any(a.event == "RESTORED" for a in self.sink.alerts):
            time.sleep(0.1)
        stop.set()
        t.join(timeout=5)
        ev = self.events()
        self.assertIn(("HASH_MISMATCH", "Line1_Conveyor/safety_interlocks.st", "CRITICAL"), ev)
        self.assertIn(("RESTORED", "Line1_Conveyor/safety_interlocks.st", "INFO"), ev)


if __name__ == "__main__":
    unittest.main()
