#!/usr/bin/env python3
"""Benign, reversible integrity demonstration on the bundled mock project only."""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / 'engineering_workstation' / 'PLC_Projects'
BACKUP = HERE / '.demo_backup'
TARGETS = ['Boiler_Control/boiler_logic.st', 'Line1_Conveyor/safety_interlocks.st',
           'Boiler_Control/controller_config.json', 'Line1_Conveyor/io_map.csv']
ADDED = ROOT / 'Line1_Conveyor/fim_demo.st'


def tamper():
    if BACKUP.exists() or ADDED.exists():
        raise RuntimeError('Existing demo backup or demo file; restore/review before repeating')
    if not all((ROOT / name).is_file() for name in TARGETS):
        raise RuntimeError('Mock directory incomplete')
    BACKUP.mkdir()
    for name in TARGETS:
        dest = BACKUP / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)
    (BACKUP / 'ready.json').write_text(json.dumps({'files': TARGETS}), encoding='utf-8')
    for name in TARGETS[:2]:
        with (ROOT / name).open('ab') as out:
            out.write(b'\n(* FIM DEMO: benign comment *)\n')
        print('[DEMO] comment added:', name)
    with (ROOT / TARGETS[2]).open('ab') as out:
        out.write(b'\n')
    print('[DEMO] whitespace added:', TARGETS[2])
    (ROOT / TARGETS[3]).unlink()
    print('[DEMO] mock mapping file removed:', TARGETS[3])
    with ADDED.open('xb') as out:
        out.write(b'(* FIM DEMO: comment-only mock artifact *)\n')
    print('[DEMO] mock file added:', ADDED.name)


def restore():
    if not (BACKUP / 'ready.json').is_file() or not all((BACKUP / name).is_file() for name in TARGETS):
        raise RuntimeError('Complete demo backup not found; restore manually from original archive')
    for name in TARGETS:
        (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BACKUP / name, ROOT / name)
        print('[RESTORE]', name)
    ADDED.unlink(missing_ok=True)
    shutil.rmtree(BACKUP)


if __name__ == '__main__':
    try:
        {'tamper': tamper, 'restore': restore}[sys.argv[1]]()
    except (IndexError, KeyError):
        print('Usage: python demo_tamper.py {tamper,restore}')
        sys.exit(1)
    except (OSError, RuntimeError) as exc:
        print(f'Demo error: {exc}', file=sys.stderr)
        sys.exit(1)
