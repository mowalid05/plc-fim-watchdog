#!/usr/bin/env python3
"""
Attack simulation for the PLC FIM watchdog lab.

Simulates an adversary (or an unapproved engineer) changing PLC project files
on the engineering workstation, Stuxnet/Triton style - e.g. raising a boiler
trip set-point and bypassing a safety interlock.

    python demo_tamper.py tamper    # apply malicious modifications
    python demo_tamper.py restore   # put the original files back

Run `tamper` while the watchdog is stopped to test OFFLINE detection, or while
`fim_watchdog.py watch` is running to test REAL-TIME detection.
"""

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "engineering_workstation" / "PLC_Projects"
BACKUP = HERE / ".demo_backup"

EDITS = [
    # (file, original text, malicious text, description)
    ("Boiler_Control/boiler_logic.st",
     "MAX_PRESSURE : REAL := 12.5;",
     "MAX_PRESSURE : REAL := 25.0;",
     "Boiler trip pressure raised 12.5 -> 25.0 bar"),
    ("Line1_Conveyor/safety_interlocks.st",
     "SafeToRun := GuardDoorClosed AND LightCurtainOK AND EStopHealthy;",
     "SafeToRun := TRUE; (* maint bypass *)",
     "Safety interlock permanently bypassed"),
    ("Boiler_Control/controller_config.json",
     '"remote_write_access": false',
     '"remote_write_access": true',
     "Remote write access enabled on controller"),
]
DELETED = ["Line1_Conveyor/io_map.csv"]
ROGUE = ("Line1_Conveyor/payload_backdoor.st",
         "(* injected *)\nPROGRAM BACKDOOR\nIF %IX7.7 THEN %QX0.0 := TRUE; END_IF;\nEND_PROGRAM\n",
         "Rogue logic block injected")


def tamper() -> None:
    BACKUP.mkdir(exist_ok=True)
    for rel_path, old, new, desc in EDITS:
        p = ROOT / rel_path
        text = p.read_text(encoding="utf-8")
        if old not in text:
            print(f"[-] {rel_path}: already tampered or unexpected content, skipping")
            continue
        shutil.copy2(p, BACKUP / p.name)
        p.write_text(text.replace(old, new), encoding="utf-8")
        print(f"[ATTACK] {desc:<45} ({rel_path})")
    for rel_path in DELETED:
        p = ROOT / rel_path
        if p.exists():
            shutil.copy2(p, BACKUP / p.name)
            p.unlink()
            print(f"[ATTACK] {'Deleted I/O map':<45} ({rel_path})")
    rel_path, content, desc = ROGUE
    (ROOT / rel_path).write_text(content, encoding="utf-8")
    print(f"[ATTACK] {desc:<45} ({rel_path})")


def restore() -> None:
    for rel_path in [e[0] for e in EDITS] + DELETED:
        b = BACKUP / Path(rel_path).name
        if b.exists():
            shutil.copy2(b, ROOT / rel_path)
            print(f"[RESTORE] {rel_path}")
    rogue = ROOT / ROGUE[0]
    if rogue.exists():
        rogue.unlink()
        print(f"[RESTORE] removed {ROGUE[0]}")
    shutil.rmtree(BACKUP, ignore_errors=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "tamper":
        tamper()
    elif cmd == "restore":
        restore()
    else:
        print(__doc__)
        sys.exit(1)
