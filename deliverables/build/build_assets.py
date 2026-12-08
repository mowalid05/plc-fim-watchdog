"""Build figures for the report and presentation.

* Terminal screenshots are rendered from the REAL captured outputs in
  docs/windows-run/*.txt (Windows 11 run) using headless Microsoft Edge.
* Architecture / design diagrams are generated as SVG (vector, used by the
  report) and PNG (used by the slides).
* Charts are drawn with matplotlib from benchmarks/windows-results/summary.json.

Run with a Python that has matplotlib + Pillow (e.g. Anaconda):
    python deliverables/build/build_assets.py
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageChops

BUILD = Path(__file__).resolve().parent
PROJECT = BUILD.parents[1]
ASSETS = BUILD.parent / "assets"
RUN = PROJECT / "docs" / "windows-run"
BENCH = PROJECT / "benchmarks" / "windows-results" / "summary.json"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
ASSETS.mkdir(parents=True, exist_ok=True)

# Palette shared with the slides / report
NAVY, SLATE, STEEL, MUTED = "#0E1B2A", "#1E3448", "#3D5A73", "#6B7C8C"
AMBER, RED, GREEN, ICE, WHITE = "#F2A900", "#D64045", "#2E9E6B", "#E8EEF3", "#FFFFFF"
VIOLET, CYAN = "#8E5BD0", "#2A9DB8"


# --------------------------------------------------------------------------- #
# Headless Edge rendering
# --------------------------------------------------------------------------- #
def render_html(page: str, out_png: Path, width: int = 1600, height: int = 2400) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.html"
        src.write_text(page, encoding="utf-8")
        shot = Path(tmp) / "shot.png"
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--force-device-scale-factor=2", f"--window-size={width},{height}",
                        f"--user-data-dir={tmp}\\prof", f"--screenshot={shot}", src.as_uri()],
                       check=True, capture_output=True, timeout=120)
        img = Image.open(shot).convert("RGB")
    # Crop to content (page background is pure white)
    bg = Image.new("RGB", img.size, (255, 255, 255))
    bbox = ImageChops.difference(img, bg).getbbox()
    if bbox:
        pad = 4
        img = img.crop((max(bbox[0] - pad, 0), max(bbox[1] - pad, 0),
                        min(bbox[2] + pad, img.width), min(bbox[3] + pad, img.height)))
    img.save(out_png, optimize=True)


# --------------------------------------------------------------------------- #
# 1. Terminal screenshots from real captured output
# --------------------------------------------------------------------------- #
TERM_CSS = """
body{margin:0;background:#fff;font-family:'Cascadia Mono',Consolas,monospace}
.win{display:inline-block;margin:16px;border-radius:10px;overflow:hidden;
     box-shadow:0 6px 24px rgba(0,0,0,.25);background:#0C0C0C;min-width:900px}
.bar{background:#1F1F1F;color:#cfcfcf;font:13px 'Segoe UI',sans-serif;padding:9px 14px;
     display:flex;align-items:center;gap:10px}
.dot{width:12px;height:12px;border-radius:50%;display:inline-block}
pre{margin:0;padding:16px 20px 20px;color:#CCCCCC;font-size:15px;line-height:1.42;
    white-space:pre-wrap;word-break:break-all;max-width:WIDTHpx}
.ps{color:#F9F1A5}.crit{background:#C50F1F;color:#fff;font-weight:bold}
.high{color:#E879F9;font-weight:bold}.info{color:#61D6D6;font-weight:bold}
.ok{color:#16C60C;font-weight:bold}.warn{color:#F2A900;font-weight:bold}
.hash{color:#8A8A8A}.ts{color:#7A9CC6}.key{color:#9CDCFE}.str{color:#CE9178}
.attack{color:#F2A900}.pass{color:#16C60C}
"""


def colorize(line: str) -> str:
    s = html.escape(line)
    if s.startswith("PS&gt;"):
        return f'<span class="ps">{s}</span>'
    s = re.sub(r"^(\d{4}-\d\d-\d\dT[\d:.+]+)", r'<span class="ts">\1</span>', s)
    s = s.replace("[CRITICAL]", '<span class="crit">[CRITICAL]</span>')
    s = s.replace("[HIGH]", '<span class="high">[HIGH]</span>')
    s = s.replace("[INFO]", '<span class="info">[INFO]</span>')
    s = re.sub(r"^\[\+\]", '<span class="ok">[+]</span>', s)
    s = re.sub(r"^\[!\]", '<span class="warn">[!]</span>', s)
    s = re.sub(r"^\[(DEMO|RESTORE)\]", r'<span class="attack">[\1]</span>', s)
    s = re.sub(r"(baseline: |current : )([0-9a-f\-]{1,64})", r'\1<span class="hash">\2</span>', s)
    s = re.sub(r"(exit code = )(\d)", lambda m: m.group(1) + f'<span class="{"ok" if m.group(2)=="0" else "warn"}">{m.group(2)}</span>', s)
    s = re.sub(r"(&quot;[\w_]+&quot;)(:)", r'<span class="key">\1</span>\2', s)
    s = re.sub(r" ok$", ' <span class="pass">ok</span>', s)
    s = re.sub(r"^OK", '<span class="pass">OK</span>', s)
    return s


def shorten(text: str) -> str:
    # Keep screenshots readable: collapse the long absolute project path.
    text = text.replace("C:\\CY\\physical\\plc-fim-watchdog-v2\\plc-fim-watchdog-v2", "C:\\...\\plc-fim-watchdog-v2")
    return text


def terminal(name: str, title: str, out: str, width: int = 1240, max_lines: int | None = None,
             filt=None) -> None:
    text = shorten((RUN / name).read_text(encoding="utf-8-sig"))
    lines = text.rstrip("\n").splitlines()
    if filt:
        lines = [l for l in lines if filt(l)]
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines - 1] + ["..."]
    body = "\n".join(colorize(l) for l in lines)
    page = (f"<html><head><meta charset='utf-8'><style>{TERM_CSS.replace('WIDTH', str(width))}</style></head><body>"
            f"<div class='win'><div class='bar'><span class='dot' style='background:#FF5F57'></span>"
            f"<span class='dot' style='background:#FEBC2E'></span><span class='dot' style='background:#28C840'></span>"
            f"&nbsp;Windows PowerShell &mdash; {html.escape(title)}</div><pre>{body}</pre></div></body></html>")
    render_html(page, ASSETS / out, width=width + 120)
    print("terminal ->", out)


def build_terminals() -> None:
    hashline = lambda l: not re.match(r"^\s{20,}(baseline|current)", l)
    terminal("01_baseline.txt", "fim_watchdog.py baseline", "shot_01_baseline.png")
    terminal("02_verify_clean.txt", "verify (clean)", "shot_02_verify_clean.png", width=900)
    terminal("03_tamper.txt", "demo_tamper.py tamper", "shot_03_tamper.png", width=900)
    terminal("04_verify_tampered.txt", "verify after offline tampering", "shot_04_verify_tampered.png", width=1300)
    terminal("05_restore.txt", "demo_tamper.py restore", "shot_05_restore.png", width=900)
    terminal("06_verify_restored.txt", "verify after restore", "shot_06_verify_restored.png", width=900)
    terminal("07_watch_realtime.txt", "watch (native, real time)", "shot_07_watch_realtime.png", width=1300, filt=hashline)
    terminal("08_verify_log.txt", "verify-log", "shot_08_verify_log.png", width=900)
    terminal("09_json_alert_record.txt", "signed JSON alert record", "shot_09_json_record.png", width=1100)
    terminal("10_manifest_tampered.txt", "manifest tampering attempt", "shot_10_manifest_tampered.png", width=1300)
    terminal("11_log_tampered.txt", "alert-log tampering attempt", "shot_11_log_tampered.png", width=1000)
    terminal("12_unapproved_rebaseline.txt", "unapproved baseline overwrite", "shot_12_unapproved_rebaseline.png", width=1300)
    terminal("13_rebaseline_compare.txt", "approved rebaseline + compare", "shot_13_rebaseline_compare.png", width=1300)
    terminal("14_check_evidence.txt", "external evidence check", "shot_14_check_evidence.png", width=1300)
    terminal("16_unit_tests.txt", "unit tests (36)", "shot_16_unit_tests.png", width=1300,
             filt=lambda l: "RemoteException" not in l)


# --------------------------------------------------------------------------- #
# 2. SVG diagrams
# --------------------------------------------------------------------------- #
FONT = "Segoe UI, Calibri, Arial, sans-serif"


class Svg:
    def __init__(self, w: int, h: int):
        self.w, self.h, self.parts = w, h, []

    def add(self, s: str):
        self.parts.append(s)

    def rect(self, x, y, w, h, fill=WHITE, stroke=STEEL, rx=12, sw=1.6, dash=None, opacity=1):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                 f'fill-opacity="{opacity}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, s, size=14, color=NAVY, weight="normal", anchor="middle", italic=False):
        st = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{color}" '
                 f'font-weight="{weight}" text-anchor="{anchor}"{st}>{html.escape(s)}</text>')

    def box(self, x, y, w, h, title, sub="", fill=WHITE, stroke=STEEL, tc=NAVY, sc=MUTED,
            tsize=15, ssize=12, rx=12, sw=1.6, dash=None):
        self.rect(x, y, w, h, fill, stroke, rx, sw, dash)
        lines = [l for l in sub.split("\n") if l] if sub else []
        total = tsize + len(lines) * (ssize + 4)
        ty = y + h / 2 - total / 2 + tsize - 2
        self.text(x + w / 2, ty, title, tsize, tc, "bold")
        for i, l in enumerate(lines):
            self.text(x + w / 2, ty + (i + 1) * (ssize + 4) + 2, l, ssize, sc)

    def arrow(self, pts, color=STEEL, label=None, lx=None, ly=None, dash=None, sw=2, lsize=12, lcolor=None,
              anchor="middle"):
        d = "M " + " L ".join(f"{x} {y}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        mid = color.replace("#", "")
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da} marker-end="url(#ah{mid})"/>')
        self.markers.add(color)
        if label:
            if lx is None:
                (x1, y1), (x2, y2) = pts[0], pts[-1]
                lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 6
            self.text(lx, ly, label, lsize, lcolor or color, "600", anchor)

    def diamond(self, cx, cy, w, h, label, fill=WHITE, stroke=STEEL, size=13):
        pts = f"{cx},{cy-h/2} {cx+w/2},{cy} {cx},{cy+h/2} {cx-w/2},{cy}"
        self.add(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>')
        for i, l in enumerate(label.split("\n")):
            n = len(label.split("\n"))
            self.text(cx, cy + 5 + (i - (n - 1) / 2) * (size + 3), l, size, NAVY, "bold")

    def ellipse(self, cx, cy, rx, ry, label, fill=WHITE, stroke=STEEL, size=13):
        self.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        ls = label.split("\n")
        for i, l in enumerate(ls):
            self.text(cx, cy + 5 + (i - (len(ls) - 1) / 2) * (size + 3), l, size, NAVY, "600")

    def actor(self, cx, y, label, color=NAVY):
        self.add(f'<circle cx="{cx}" cy="{y+12}" r="11" fill="none" stroke="{color}" stroke-width="2.2"/>'
                 f'<path d="M{cx} {y+23} L{cx} {y+52} M{cx-18} {y+34} L{cx+18} {y+34} '
                 f'M{cx} {y+52} L{cx-15} {y+74} M{cx} {y+52} L{cx+15} {y+74}" stroke="{color}" stroke-width="2.2" fill="none"/>')
        for i, l in enumerate(label.split("\n")):
            self.text(cx, y + 94 + i * 16, l, 13, color, "bold")

    markers: set

    def save(self, name: str):
        defs = "".join(
            f'<marker id="ah{c.replace("#", "")}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>'
            for c in self.markers)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
               f'width="{self.w}" height="{self.h}"><defs>{defs}</defs>'
               f'<rect width="{self.w}" height="{self.h}" fill="#FFFFFF"/>{"".join(self.parts)}</svg>')
        (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
        page = f"<html><body style='margin:0;background:#fff'><div style='padding:2px'>{svg}</div></body></html>"
        render_html(page, ASSETS / f"{name}.png", width=self.w + 40, height=self.h + 40)
        print("diagram ->", name)


def new(w, h):
    s = Svg(w, h)
    s.markers = set()
    return s


def diagram_architecture():
    s = new(1500, 860)
    # Zones
    s.rect(20, 70, 330, 600, "#F3F6F9", STEEL, 16, 1.4, "6 4")
    s.text(185, 100, "ENGINEERING WORKSTATION", 14, STEEL, "bold")
    s.text(185, 120, "monitored root: PLC_Projects/", 12, MUTED)
    s.rect(400, 70, 680, 700, "#FFFFFF", NAVY, 18, 2.2)
    s.rect(400, 70, 680, 46, NAVY, NAVY, 18, 0)
    s.rect(400, 96, 680, 20, NAVY, NAVY, 0, 0)
    s.text(740, 100, "FIM WATCHDOG  —  fim_watchdog.py + fim_support.py", 16, WHITE, "bold")
    s.rect(1130, 70, 350, 330, "#FFF8E5", AMBER, 16, 1.6, "6 4")
    s.text(1305, 100, "PROTECTED STATE", 14, "#9A6A00", "bold")
    s.text(1305, 120, "outside the monitored root", 12, MUTED)
    s.rect(1130, 440, 350, 330, "#EEF7F2", GREEN, 16, 1.6, "6 4")
    s.text(1305, 470, "SOC / OUTPUTS", 14, "#1F6E4A", "bold")

    # Actors
    s.actor(95, 700, "OT Engineer", NAVY)
    s.actor(275, 700, "Attacker /\ndemo_tamper.py", RED)
    s.arrow([(95, 695), (95, 660)], NAVY)
    s.arrow([(275, 695), (275, 660)], RED, dash="5 4")

    # Project files
    files = [("Line1_Conveyor/", True), ("main_program.st", False), ("safety_interlocks.st", False),
             ("Line1_Conveyor.L5X", False), ("io_map.csv", False), ("Boiler_Control/", True),
             ("boiler_logic.st", False), ("controller_config.json", False), ("hmi_tags.xml", False)]
    y = 150
    for name, folder in files:
        if folder:
            s.rect(45, y, 280, 34, "#DCE5ED", STEEL, 8, 1.2)
            s.text(60, y + 23, "▸ " + name, 14, NAVY, "bold", "start")
            y += 44
        else:
            crit = name.endswith((".st", ".L5X"))
            s.rect(70, y, 255, 32, WHITE, RED if crit else AMBER, 8, 1.4)
            s.text(84, y + 21, name, 13, NAVY, "normal", "start")
            s.text(312, y + 21, "CRIT" if crit else "HIGH", 10, RED if crit else "#9A6A00", "bold", "end")
            y += 40
    s.text(185, 600, "+ README.txt (other → WARNING/HIGH)", 11, MUTED)

    # Inside watchdog
    s.box(430, 140, 300, 78, "Event Monitor", "watchdog Observer\n(ReadDirectoryChangesW)", ICE, STEEL)
    s.box(750, 140, 300, 78, "Reconciler", "startup audit + full scan\nevery 30 s  ·  heartbeat", ICE, STEEL)
    s.box(430, 250, 300, 70, "Debounce Queue", "0.5 s per path, temp-file filter", WHITE, STEEL)
    s.box(750, 250, 300, 70, "Hash Engine", "SHA-256, 64 KiB chunks,\nstable-read + link rejection", WHITE, STEEL)
    s.box(430, 360, 620, 84, "Comparator & Severity Classifier", "evaluate_file(): ADDED / DELETED / HASH_MISMATCH / RESTORED\nextension rules + signed policy escalation (never downgrade)", "#FDECEC", RED, tsize=16)
    s.box(430, 480, 300, 78, "Change Analyzer", "ST lexical tokens,\nJSON changed field paths", WHITE, STEEL)
    s.box(750, 480, 300, 78, "Baseline Manager", "HMAC-SHA256 sign/verify, lock,\natomic write, history, root bind", "#FFF8E5", AMBER)
    s.box(430, 595, 620, 84, "Alert Sink", "per-record HMAC + sequence chain  ·  rotation 10 MiB × 5\ncolour console output  ·  exit codes 0 / 1 / 2", "#EEF7F2", GREEN, tsize=16)
    s.text(740, 735, "CLI: baseline · rebaseline · verify · watch · compare · verify-log · check-evidence", 13, NAVY, "600")

    # Internal arrows
    s.arrow([(580, 218), (580, 250)])
    s.arrow([(730, 285), (750, 285)])
    s.arrow([(900, 320), (900, 360)])
    s.arrow([(900, 218), (900, 250)])
    s.arrow([(580, 444), (580, 480)])
    s.arrow([(900, 480), (900, 444)], AMBER)
    s.arrow([(740, 444), (740, 595)], RED)

    # files -> monitor
    s.arrow([(325, 180), (430, 180)], STEEL)
    s.text(378, 162, "events", 12, STEEL, "600")
    s.text(378, 205, "+ scans", 12, STEEL, "600")

    # Protected state
    s.box(1160, 140, 290, 62, "HMAC key (32 bytes)", "~/.plc_fim/hmac.key", WHITE, AMBER)
    s.box(1160, 220, 290, 72, "Signed baseline manifest", "baseline/manifest.json (v2)\nbaseline_id · root_path · policy", WHITE, AMBER)
    s.box(1160, 310, 290, 62, "Baseline history", "baseline/history/<id>.json", WHITE, AMBER)
    s.arrow([(1050, 500), (1090, 500), (1090, 255), (1160, 255)], AMBER)
    s.arrow([(1160, 171), (1115, 171), (1115, 535), (1050, 535)], AMBER)

    # Outputs
    s.box(1160, 500, 290, 62, "Signed alert log", "logs/fim_alerts.jsonl", WHITE, GREEN)
    s.box(1160, 590, 290, 62, "Splunk UF → index plc_fim", "sourcetype plc:fim:json", WHITE, GREEN)
    s.box(1160, 680, 290, 62, "SOC dashboard & searches", "critical · missing heartbeat", WHITE, GREEN)
    s.arrow([(1050, 637), (1100, 637), (1100, 531), (1160, 531)], GREEN)
    s.arrow([(1305, 562), (1305, 590)], GREEN)
    s.arrow([(1305, 652), (1305, 680)], GREEN)
    s.save("diag_architecture")


def diagram_lifecycle():
    s = new(1500, 560)
    s.box(30, 110, 200, 90, "Known-good tree", "approved PLC\nproject files", ICE, STEEL)
    s.box(300, 110, 220, 90, "Trusted baseline", "SHA-256 per file\nHMAC-signed, unique ID", "#FFF8E5", AMBER)
    s.box(590, 110, 220, 90, "Monitoring", "verify (offline) or\nwatch (real time)", ICE, STEEL)
    s.box(880, 110, 220, 90, "Alert raised", "CRITICAL / HIGH\nsigned JSONL record", "#FDECEC", RED)
    s.diamond(1260, 155, 220, 120, "Investigation:\nauthorised?")
    s.box(1150, 330, 220, 90, "Restore files", "from backup / VCS", "#FDECEC", RED)
    s.box(830, 330, 250, 90, "Approved change", "rebaseline --ticket\n--approver [--policy]", "#EEF7F2", GREEN)
    s.box(480, 330, 270, 90, "Archive + new version", "old manifest → history/\nnew ID with parent_id", "#EEF7F2", GREEN)
    s.box(30, 330, 330, 90, "Fail-closed", "bad key / manifest / root →\nBASELINE_ERROR, no comparison", "#F3F3F3", MUTED)

    s.arrow([(230, 155), (300, 155)], STEEL, "baseline", 265, 145)
    s.arrow([(520, 155), (590, 155)], STEEL)
    s.arrow([(810, 155), (880, 155)], RED, "deviation", 845, 145)
    s.arrow([(1100, 155), (1150, 155)], RED)
    s.arrow([(1260, 215), (1260, 330)], RED, "No", 1280, 280, anchor="start")
    s.arrow([(1205, 183), (1205, 290), (955, 290), (955, 330)], GREEN, "Yes (change ticket)", 1080, 282)
    s.arrow([(830, 375), (750, 375)], GREEN)
    s.arrow([(480, 375), (440, 375), (440, 200)], GREEN, "new trusted baseline", 452, 300, anchor="start")
    s.arrow([(1260, 420), (1260, 480), (790, 480), (790, 200)], RED, "INFO RESTORED → back to monitoring", 1030, 472, dash="6 4")
    s.arrow([(330, 200), (330, 330)], MUTED, "invalid key /", 320, 258, dash="5 4", anchor="end")
    s.text(320, 274, "manifest / root", 12, MUTED, "600", "end")
    s.save("diag_lifecycle")


def diagram_watch_flow():
    s = new(1000, 1180)
    s.box(350, 60, 300, 56, "Start watch", "", NAVY, NAVY, WHITE, tsize=16)
    s.box(330, 150, 340, 66, "Load baseline + verify HMAC", "schema · root binding · pinned ID", "#FFF8E5", AMBER)
    s.diamond(500, 285, 260, 100, "Trusted?")
    s.box(730, 255, 240, 60, "BASELINE_TAMPERED / ERROR", "exit 2 (fail closed)", "#FDECEC", RED, tsize=13)
    s.box(330, 360, 340, 60, "Subscribe native observer", "before audit → no blind gap", ICE, STEEL)
    s.box(330, 450, 340, 66, "Startup reconciliation", "full scan catches OFFLINE edits", ICE, STEEL)
    s.box(330, 550, 340, 60, "Main loop (every 50 ms)", "", NAVY, NAVY, WHITE, tsize=15)
    s.box(40, 660, 270, 80, "File event received", "queue path with timestamp\n(ignore temp / dir-modified)", WHITE, STEEL)
    s.box(365, 660, 270, 80, "Periodic reconcile", "every 30 s or on dir\ncreate / move / delete", WHITE, STEEL)
    s.box(690, 660, 270, 80, "Heartbeat", "INFO HEARTBEAT every 30 s\n(liveness for SIEM)", WHITE, GREEN)
    s.box(40, 780, 270, 66, "Debounce 0.5 s", "then SHA-256 re-hash", WHITE, STEEL)
    s.diamond(500, 900, 300, 110, "Hash differs from\nlast state?")
    s.box(40, 990, 300, 86, "evaluate_file()", "ADDED / DELETED / MISMATCH\n→ severity + change context", "#FDECEC", RED)
    s.box(660, 990, 300, 86, "Equal to baseline again?", "emit INFO RESTORED\nelse: no duplicate alert", "#EEF7F2", GREEN)
    s.box(330, 1110, 340, 56, "Signed JSONL + console alert", "", "#EEF7F2", GREEN, tsize=14)

    s.arrow([(500, 116), (500, 150)])
    s.arrow([(500, 216), (500, 235)])
    s.arrow([(630, 285), (730, 285)], RED, "No", 680, 275)
    s.arrow([(500, 335), (500, 360)], STEEL, "Yes", 520, 352, anchor="start")
    s.arrow([(500, 420), (500, 450)])
    s.arrow([(500, 516), (500, 550)])
    s.arrow([(420, 610), (175, 660)])
    s.arrow([(500, 610), (500, 660)])
    s.arrow([(580, 610), (825, 660)], GREEN)
    s.arrow([(175, 740), (175, 780)])
    s.arrow([(175, 846), (175, 880), (350, 900)])
    s.arrow([(500, 740), (500, 845)])
    s.arrow([(400, 935), (300, 990)], RED, "Yes", 330, 950)
    s.arrow([(600, 935), (700, 990)], GREEN, "No / restored", 690, 950)
    s.arrow([(190, 1076), (190, 1138), (330, 1138)], RED)
    s.arrow([(810, 1076), (810, 1138), (670, 1138)], GREEN)
    s.save("diag_watch_flow")


def diagram_decision():
    s = new(1400, 770)
    s.box(550, 20, 300, 56, "Path + current SHA-256", "", NAVY, NAVY, WHITE)
    s.diamond(700, 150, 260, 100, "In baseline?")
    s.diamond(300, 290, 240, 96, "File exists?")
    s.diamond(1050, 290, 240, 96, "File exists?")
    s.box(40, 410, 300, 96, "FILE_ADDED", "CRITICAL if logic extension\n(.st .L5X .ACD ...)\nelse WARNING", "#FDECEC", RED)
    s.box(380, 410, 200, 96, "No alert", "(nothing there)", "#F3F3F3", MUTED)
    s.box(700, 410, 240, 96, "FILE_DELETED", "always CRITICAL", "#FDECEC", RED)
    s.diamond(1200, 458, 220, 100, "Hash equal?")
    s.box(900, 580, 230, 90, "No new alert", "INFO RESTORED if it\nwas previously changed", "#EEF7F2", GREEN)
    s.box(1160, 580, 220, 90, "HASH_MISMATCH", "severity rules below", "#FDECEC", RED)
    s.box(40, 600, 820, 70, "HASH_MISMATCH severity", "logic (.st .scl .L5X .ACD .ap17 ...) → CRITICAL  ·  config / IO / other → HIGH\nsigned asset policy may only RAISE severity, never lower it", "#FFF8E5", AMBER, tsize=15)
    s.arrow([(700, 76), (700, 100)])
    s.arrow([(570, 150), (300, 150), (300, 242)], STEEL, "No", 430, 140)
    s.arrow([(830, 150), (1050, 150), (1050, 242)], STEEL, "Yes", 950, 140)
    s.arrow([(190, 338), (190, 410)], RED, "Yes", 175, 380, anchor="end")
    s.arrow([(360, 338), (450, 410)], MUTED, "No", 425, 368, anchor="start")
    s.arrow([(990, 338), (860, 410)], RED, "No", 905, 368, anchor="end")
    s.arrow([(1110, 338), (1190, 413)], STEEL, "Yes", 1162, 368, anchor="start")
    s.arrow([(1145, 485), (1060, 580)], GREEN, "Yes", 1085, 530, anchor="end")
    s.arrow([(1255, 485), (1270, 580)], RED, "No", 1275, 535, anchor="start")
    s.save("diag_decision")


def diagram_usecase():
    s = new(1300, 760)
    s.rect(250, 20, 800, 720, "#F7F9FB", NAVY, 18, 2)
    s.text(650, 52, "PLC FIM Watchdog", 16, NAVY, "bold")
    s.actor(110, 90, "OT Engineer", NAVY)
    s.actor(110, 420, "Change\nApprover", GREEN)
    s.actor(1190, 90, "SOC Analyst", STEEL)
    s.actor(1190, 560, "Attacker", RED)
    left = [(110, "Create baseline"), (200, "Verify integrity\n(offline audit)"), (290, "Monitor in\nreal time"),
            (430, "Approve rebaseline\n(ticket + approver)"), (520, "Compare baseline\nversions")]
    right = [(110, "Review alerts\n(console / SIEM)"), (200, "Verify alert-log\nintegrity"),
             (290, "Detect missing\nheartbeat"), (380, "Check external\ndigest evidence")]
    for y, l in left:
        s.ellipse(470, y, 150, 38, l, WHITE, STEEL, 13)
    for y, l in right:
        s.ellipse(830, y, 150, 38, l, WHITE, STEEL, 13)
    for y, l in ((580, "Modify / inject /\ndelete project files"), (670, "Tamper manifest\nor alert log")):
        s.ellipse(830, y, 150, 38, l, "#FDECEC", RED, 13)
    for y, _ in left[:3]:
        s.add(f'<line x1="135" y1="140" x2="320" y2="{y}" stroke="{NAVY}" stroke-width="1.4"/>')
    for y, _ in left[3:]:
        s.add(f'<line x1="135" y1="470" x2="320" y2="{y}" stroke="{GREEN}" stroke-width="1.4"/>')
    for y, _ in right:
        s.add(f'<line x1="1165" y1="140" x2="980" y2="{y}" stroke="{STEEL}" stroke-width="1.4"/>')
    for y in (580, 670):
        s.add(f'<line x1="1165" y1="610" x2="980" y2="{y}" stroke="{RED}" stroke-width="1.6" stroke-dasharray="6 4"/>')
    s.rect(290, 600, 350, 110, WHITE, RED, 12, 1.2, "5 4")
    s.text(465, 630, "Threat use cases are detected by:", 13, RED, "bold")
    s.text(465, 654, "verify / watch → HASH_MISMATCH, ADDED, DELETED", 12, NAVY)
    s.text(465, 675, "HMAC check → BASELINE_TAMPERED", 12, NAVY)
    s.text(465, 696, "verify-log → chain discontinuity", 12, NAVY)
    s.save("diag_usecase")


def diagram_threats():
    s = new(1400, 760)
    rows = [
        ("Modify PLC logic in project file", "T0889 Modify Program · T0873 Project File Infection", "SHA-256 HASH_MISMATCH → CRITICAL + ST token context"),
        ("Inject new logic / implant file", "T0873 Project File Infection", "FILE_ADDED → CRITICAL for logic extensions"),
        ("Delete or rename project files", "T0809 Data Destruction", "FILE_DELETED → CRITICAL (rename = delete + add)"),
        ("Edit while monitor is stopped", "offline tampering", "startup audit + periodic reconciliation (30 s)"),
        ("Re-bless tampered file in manifest", "defence evasion", "HMAC-SHA256 check → BASELINE_TAMPERED, comparisons refused"),
        ("Replay an old signed baseline", "rollback", "--expected-baseline-id pin from independent record"),
        ("Alter / delete alert evidence", "T0872 Indicator Removal on Host", "per-record HMAC + sequence chain → verify-log"),
        ("Stop the monitoring process", "T0881 Service Stop", "HEARTBEAT every 30 s → SIEM missing-heartbeat search"),
    ]
    s.text(250, 80, "ATTACK", 13, RED, "bold")
    s.text(700, 80, "TECHNIQUE", 13, MUTED, "bold")
    s.text(1150, 80, "DETECTION / CONTROL", 13, GREEN, "bold")
    for i, (a, t, c) in enumerate(rows):
        y = 100 + i * 80
        s.box(40, y, 420, 62, a, "", "#FDECEC", RED, tsize=15)
        s.box(510, y + 8, 380, 46, t, "", "#F3F3F3", "#C9D1D9", MUTED, tsize=13, rx=23)
        s.box(940, y, 430, 62, c, "", "#EEF7F2", GREEN, tsize=13)
        s.arrow([(460, y + 31), (510, y + 31)], MUTED)
        s.arrow([(890, y + 31), (940, y + 31)], GREEN)
    s.save("diag_threats")


def diagram_logchain():
    s = new(1400, 330)
    for i, (seq, ev) in enumerate([("n-1", "HEARTBEAT"), ("n", "HASH_MISMATCH"), ("n+1", "FILE_DELETED")]):
        x = 40 + i * 460
        s.rect(x, 70, 400, 190, "#FFFFFF", NAVY, 14, 2)
        s.rect(x, 70, 400, 40, NAVY, NAVY, 14, 0)
        s.rect(x, 96, 400, 14, NAVY, NAVY, 0, 0)
        s.text(x + 200, 97, f"record  sequence = {seq}", 15, WHITE, "bold")
        s.text(x + 20, 140, f"event: {ev}", 13, NAVY, "normal", "start")
        s.text(x + 20, 162, "session_id · baseline_id · severity · path · hashes", 12, MUTED, "normal", "start")
        s.rect(x + 15, 178, 370, 30, "#FFF8E5", AMBER, 8, 1.2)
        s.text(x + 25, 198, f"previous_hmac = tag(n{'-2' if i==0 else ('-1' if i==1 else '')})", 13, "#9A6A00", "600", "start")
        s.rect(x + 15, 218, 370, 30, "#EEF7F2", GREEN, 8, 1.2)
        s.text(x + 25, 238, f"record_hmac = HMAC(K_log, canonical(record))", 13, "#1F6E4A", "600", "start")
        if i < 2:
            s.arrow([(x + 385, 233), (x + 430, 233), (x + 430, 193), (x + 475, 193)], GREEN)
    s.text(700, 295, "K_log = HMAC(K, \"plc-fim/log-auth/v1\")  —  editing, deleting or reordering any record breaks the chain; verify-log reports it (exit 2)", 14, NAVY, "600")
    s.save("diag_logchain")


# --------------------------------------------------------------------------- #
# 3. Charts
# --------------------------------------------------------------------------- #
def style_axes(ax):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#9AA8B5")
    ax.tick_params(colors="#3D4A57", labelsize=11)
    ax.yaxis.grid(True, color="#E3E8ED", linewidth=1)
    ax.set_axisbelow(True)


def charts():
    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 12})
    d = json.loads(BENCH.read_text(encoding="utf-8"))
    sc = d["scalability"]
    files = [s["files"] for s in sc]

    # Scalability
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.6), dpi=200)
    import numpy as np
    x = np.arange(len(files))
    b = [s["baseline_s_median"] for s in sc]
    v = [s["verify_s_median"] for s in sc]
    a1.bar(x - 0.2, b, 0.38, color=NAVY, label="baseline")
    a1.bar(x + 0.2, v, 0.38, color=AMBER, label="verify")
    for i in range(len(files)):
        a1.text(x[i] - 0.2, b[i] * 1.15, f"{b[i]:.2f}s", ha="center", fontsize=10, color=NAVY)
        a1.text(x[i] + 0.2, v[i] * 1.15, f"{v[i]:.2f}s", ha="center", fontsize=10, color="#8A6100")
    a1.set_yscale("log"); a1.set_xticks(x, [f"{f:,} files" for f in files])
    a1.set_ylabel("median wall time (s, log scale)"); a1.set_title("Baseline & verify time vs. tree size", fontweight="bold", color=NAVY)
    a1.legend(frameon=False); style_axes(a1)
    m = [s["verify_peak_python_alloc_mib"] for s in sc]
    a2.plot(files, m, marker="o", color=GREEN, linewidth=2.5)
    for f, mm in zip(files, m):
        a2.annotate(f"{mm:.1f} MiB", (f, mm), textcoords="offset points", xytext=(0, 10), ha="center", fontsize=10, color=GREEN)
    a2.set_xscale("log"); a2.set_xlabel("files (log scale)"); a2.set_ylabel("peak Python allocation (MiB)")
    a2.set_title("Verify memory vs. tree size", fontweight="bold", color=NAVY); style_axes(a2)
    fig.tight_layout(); fig.savefig(ASSETS / "chart_scalability.png"); plt.close(fig)

    # Latency
    mons = {m["backend"]: m for m in d["monitor"]}
    fig, ax = plt.subplots(figsize=(12, 4.6), dpi=200)
    trials = range(1, len(mons["native"]["latency_ms"]) + 1)
    ax.plot(trials, mons["native"]["latency_ms"], marker="o", color=NAVY, linewidth=2.2,
            label=f"native watchdog events (median {mons['native']['latency_median_ms']:.0f} ms)")
    ax.plot(trials, mons["reconcile"]["latency_ms"], marker="s", color=AMBER, linewidth=2.2,
            label=f"reconcile scan every 0.2 s (median {mons['reconcile']['latency_median_ms']:.0f} ms)")
    ax.axhline(1500, color=RED, linestyle="--", linewidth=1.2)
    ax.text(10.1, 1500, " ≈ 1.0 s watchdog Windows\n   batching + 0.5 s debounce", va="center", fontsize=10, color=RED)
    ax.annotate("trial 10: caught first by the\n30 s periodic reconciliation scan", (10, mons["native"]["latency_ms"][-1]),
                xytext=(10.25, 620), fontsize=10, color=NAVY, arrowprops=dict(arrowstyle="->", color=NAVY))
    ax.set_xlim(0.5, 12.6); ax.set_ylim(0, 1800)
    ax.set_xticks(list(trials)); ax.set_xlabel("trial (file modified, then restored)")
    ax.set_ylabel("detection latency (ms)")
    ax.set_title("Detection latency on Windows 11 — 10/10 changes detected by both backends, 0 false alerts",
                 fontweight="bold", color=NAVY, fontsize=13)
    ax.legend(frameon=False, loc="center left"); style_axes(ax)
    fig.tight_layout(); fig.savefig(ASSETS / "chart_latency.png"); plt.close(fig)

    # Tests by category
    cats = [("Original v1 regression", 7, 0), ("Baseline trust / fail-closed", 10, 0),
            ("Real-time monitoring", 7, 0), ("Scan robustness", 3, 1),
            ("Change context & policy", 4, 0), ("Log integrity", 3, 0), ("External evidence", 1, 0)]
    fig, ax = plt.subplots(figsize=(12, 4.4), dpi=200)
    names = [c[0] for c in cats][::-1]
    p = [c[1] for c in cats][::-1]
    sk = [c[2] for c in cats][::-1]
    ax.barh(names, p, color=GREEN, label="passed (35)")
    ax.barh(names, sk, left=p, color="#B8C2CC", label="skipped (1: symlink needs admin on Windows)")
    for i, (pp, ss) in enumerate(zip(p, sk)):
        ax.text(pp + ss + 0.15, i, f"{pp}/{pp+ss}", va="center", fontsize=11, color=NAVY, fontweight="bold")
    ax.set_xlim(0, 12); ax.set_xlabel("tests")
    ax.set_title("Automated test suite on Windows 11 — 36 tests, 35 passed, 1 skipped, 0 failed",
                 fontweight="bold", color=NAVY, fontsize=13)
    ax.legend(frameon=False, loc="lower right"); style_axes(ax); ax.xaxis.grid(True, color="#E3E8ED"); ax.yaxis.grid(False)
    fig.tight_layout(); fig.savefig(ASSETS / "chart_tests.png"); plt.close(fig)

    # Offline demo detection
    acts = [("boiler_logic.st modified", "CRITICAL"), ("safety_interlocks.st modified", "CRITICAL"),
            ("fim_demo.st injected", "CRITICAL"), ("io_map.csv deleted", "CRITICAL"),
            ("controller_config.json modified", "HIGH")]
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=200)
    names = [a[0] for a in acts][::-1]
    cols = [RED if a[1] == "CRITICAL" else VIOLET for a in acts][::-1]
    ax.barh(names, [1] * 5, color=cols)
    for i, a in enumerate(acts[::-1]):
        ax.text(0.5, i, a[1], va="center", ha="center", color="white", fontweight="bold", fontsize=12)
    ax.set_xticks([]); ax.set_title("Offline tampering: 5 of 5 changes detected (exit code 2)",
                                    fontweight="bold", color=NAVY)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(colors="#3D4A57", labelsize=11, length=0)
    fig.tight_layout(); fig.savefig(ASSETS / "chart_demo_detection.png"); plt.close(fig)
    print("charts done")


if __name__ == "__main__":
    import sys
    what = sys.argv[1:] or ["terminals", "diagrams", "charts"]
    if "terminals" in what:
        build_terminals()
    if "diagrams" in what:
        diagram_architecture(); diagram_lifecycle(); diagram_watch_flow(); diagram_decision()
        diagram_usecase(); diagram_threats(); diagram_logchain()
    if "charts" in what:
        charts()
