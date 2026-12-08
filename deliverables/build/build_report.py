"""Assemble the academic report (HTML) and print it to PDF with headless Edge.

Two passes: pass 1 renders the PDF and locates hidden markers to learn the page
of every heading/figure/table; pass 2 fills those page numbers into the Table of
Contents and the lists of figures and tables.

    python deliverables/build/build_report.py
Requires PyMuPDF (fitz) for page lookup (Anaconda ships it).
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

import fitz  # PyMuPDF

BUILD = Path(__file__).resolve().parent
DELIV = BUILD.parent
INFO = json.loads((DELIV / "project_info.json").read_text(encoding="utf-8"))
CONTENT = (BUILD / "report_content.html").read_text(encoding="utf-8")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
OUT_PDF = DELIV / "PLC_FIM_Watchdog_Final_Report.pdf"
HTML_OUT = BUILD / "report.html"

REFERENCES = [
    'K. Stouffer, M. Pease, C. Tang, T. Zimmerman, V. Pillitteri, S. Lightman, A. Hahn, S. Saravia, A. Sherule and M. Thompson, "Guide to Operational Technology (OT) Security," NIST Special Publication 800-82 Rev. 3, National Institute of Standards and Technology, Sept. 2023, doi: 10.6028/NIST.SP.800-82r3.',
    'International Electrotechnical Commission, <i>IEC 61131-3:2013 Programmable controllers — Part 3: Programming languages</i>, 3rd ed. Geneva: IEC, 2013.',
    'N. Falliere, L. O. Murchu and E. Chien, "W32.Stuxnet Dossier," Symantec Security Response, ver. 1.4, Feb. 2011.',
    'R. Langner, "Stuxnet: Dissecting a cyberwarfare weapon," <i>IEEE Security &amp; Privacy</i>, vol. 9, no. 3, pp. 49–51, May/Jun. 2011, doi: 10.1109/MSP.2011.67.',
    'B. Johnson, D. Caban, M. Krotofil, D. Scali, N. Brubaker and C. Glyer, "Attackers deploy new ICS attack framework \'TRITON\' and cause operational disruption to critical infrastructure," FireEye Threat Research Blog, Dec. 2017.',
    'Dragos Inc., "TRISIS Malware: Analysis of Safety System Targeted Malware," Dragos white paper, Dec. 2017.',
    'R. M. Lee, M. J. Assante and T. Conway, "Analysis of the Cyber Attack on the Ukrainian Power Grid," E-ISAC and SANS ICS, Defense Use Case, Mar. 2016.',
    'The MITRE Corporation, "MITRE ATT&amp;CK for Industrial Control Systems," [Online]. Available: https://attack.mitre.org/matrices/ics/ (accessed Dec. 2026).',
    'S. McLaughlin, C. Konstantinou, X. Wang, L. Davi, A.-R. Sadeghi, M. Maniatakos and R. Karri, "The cybersecurity landscape in industrial control systems," <i>Proceedings of the IEEE</i>, vol. 104, no. 5, pp. 1039–1057, May 2016, doi: 10.1109/JPROC.2015.2512235.',
    'N. Govil, A. Agrawal and N. O. Tippenhauer, "On ladder logic bombs in industrial control systems," in <i>Computer Security (CyberICPS 2017)</i>, LNCS vol. 10683, Cham: Springer, 2018, pp. 110–126.',
    'National Institute of Standards and Technology, "Secure Hash Standard (SHS)," FIPS PUB 180-4, Aug. 2015, doi: 10.6028/NIST.FIPS.180-4.',
    'H. Krawczyk, M. Bellare and R. Canetti, "HMAC: Keyed-Hashing for Message Authentication," RFC 2104, IETF, Feb. 1997.',
    'National Institute of Standards and Technology, "The Keyed-Hash Message Authentication Code (HMAC)," FIPS PUB 198-1, Jul. 2008.',
    'G. H. Kim and E. H. Spafford, "The design and implementation of Tripwire: A file system integrity checker," in <i>Proc. 2nd ACM Conf. Computer and Communications Security (CCS \'94)</i>, 1994, pp. 18–29.',
    'AIDE Project, "AIDE — Advanced Intrusion Detection Environment," [Online]. Available: https://aide.github.io/ (accessed Dec. 2026).',
    'Wazuh Inc., "File integrity monitoring," Wazuh Documentation, [Online]. Available: https://documentation.wazuh.com/ (accessed Dec. 2026).',
    'B. Schneier and J. Kelsey, "Secure audit logs to support computer forensics," <i>ACM Trans. Information and System Security</i>, vol. 2, no. 2, pp. 159–176, May 1999.',
    'D. Ma and G. Tsudik, "A new approach to secure logging," <i>ACM Trans. Storage</i>, vol. 5, no. 1, Art. 2, Mar. 2009.',
    'K. Kent and M. Souppaya, "Guide to Computer Security Log Management," NIST Special Publication 800-92, Sept. 2006.',
    'International Electrotechnical Commission, <i>IEC 62443-3-3:2013 Industrial communication networks — Network and system security — Part 3-3: System security requirements and security levels</i>. Geneva: IEC, 2013.',
    'Rockwell Automation, "FactoryTalk AssetCentre," product documentation, [Online]. Available: https://www.rockwellautomation.com/ (accessed Dec. 2026).',
    'Y. Mangalapilly, M. Schoentgen et al., "watchdog: Python API and shell utilities to monitor file system events," ver. 7.1.1, [Online]. Available: https://github.com/gorakhargosh/watchdog (accessed Dec. 2026).',
    'Microsoft, "ReadDirectoryChangesW function (winbase.h)," Microsoft Learn, [Online]. Available: https://learn.microsoft.com/ (accessed Dec. 2026).',
    'Splunk Inc., "Monitor files and directories with inputs.conf," Splunk Enterprise Documentation, [Online]. Available: https://help.splunk.com/ (accessed Dec. 2026).',
    'Microsoft, "4663(S): An attempt was made to access an object," Microsoft Learn — Windows security auditing, [Online]. Available: https://learn.microsoft.com/ (accessed Dec. 2026).',
    'Q. Dang, "Recommendation for Applications Using Approved Hash Algorithms," NIST Special Publication 800-107 Rev. 1, Aug. 2012.',
    'Mandiant (N. Brubaker, K. Lunden, et al.), "INCONTROLLER: New state-sponsored cyber attack tools target multiple industrial control systems," Mandiant Threat Intelligence, Apr. 2022.',
]

ABBREVIATIONS = [
    ("EWS", "Engineering Workstation"), ("FIM", "File Integrity Monitoring"), ("HMAC", "Hash-based Message Authentication Code"),
    ("HMI", "Human–Machine Interface"), ("ICS", "Industrial Control System"), ("IEC", "International Electrotechnical Commission"),
    ("JSONL", "JSON Lines (one JSON object per line)"), ("MOC", "Management of Change"), ("NIST", "National Institute of Standards and Technology"),
    ("OT", "Operational Technology"), ("PLC", "Programmable Logic Controller"), ("SHA-256", "Secure Hash Algorithm, 256-bit digest"),
    ("SIEM", "Security Information and Event Management"), ("SOC", "Security Operations Centre"), ("SPL", "Splunk Processing Language"),
    ("ST", "Structured Text (IEC 61131-3 language)"), ("UF", "Splunk Universal Forwarder"),
]

CSS = """
@page { size: A4; margin: 24mm 22mm 22mm 24mm;
  @bottom-center { content: counter(page); font: 10pt 'Segoe UI', sans-serif; color: #6B7C8C; }
  @bottom-left { content: "PLC FIM Watchdog — Final Report"; font: 8.5pt 'Segoe UI', sans-serif; color: #9AA8B5; }
}
@page cover { margin: 0; @bottom-center { content: none; } @bottom-left { content: none; } }
* { -webkit-print-color-adjust: exact; print-color-adjust: exact; box-sizing: border-box; }
body { font-family: Cambria, 'Times New Roman', serif; font-size: 11.5pt; line-height: 1.5; color: #1b2733; margin: 0; }
p { text-align: justify; margin: 0 0 9pt; hyphens: auto; }
h1, h2, h3, .fm-title { font-family: 'Segoe UI', Calibri, Arial, sans-serif; color: #0E1B2A; }
h1.chapter { page-break-before: always; font-size: 24pt; margin: 0 0 18pt; padding-top: 10mm; line-height: 1.2; }
h1.chapter .num { display: block; font-size: 12pt; letter-spacing: 3px; color: #C98C00; font-weight: 700; margin-bottom: 4pt; }
h2 { font-size: 15pt; margin: 18pt 0 8pt; page-break-after: avoid; }
h3 { font-size: 12.5pt; margin: 14pt 0 6pt; color: #1E3448; page-break-after: avoid; }
ul, ol { margin: 0 0 9pt 0; padding-left: 22pt; } li { margin-bottom: 4pt; text-align: justify; }
code { font-family: Consolas, 'Cascadia Mono', monospace; font-size: 9.5pt; background: #EEF2F5; padding: 0 3px; border-radius: 3px; }
pre.code { font-family: Consolas, 'Cascadia Mono', monospace; font-size: 8.6pt; line-height: 1.35; background: #0E1B2A; color: #E3E8ED;
  padding: 10pt 12pt; border-radius: 6px; white-space: pre-wrap; page-break-inside: avoid; margin: 6pt 0 12pt; }
table { width: 100%; border-collapse: collapse; margin: 4pt 0 14pt; font-family: 'Segoe UI', Calibri, sans-serif; font-size: 9.6pt; page-break-inside: auto; }
table.small { font-size: 9pt; }
th { background: #1E3448; color: #fff; text-align: left; padding: 5pt 6pt; font-weight: 600; }
td { border-bottom: 1px solid #D8E0E7; padding: 4.5pt 6pt; vertical-align: top; }
tr:nth-child(even) td { background: #F5F8FA; }
tr { page-break-inside: avoid; }
td.crit { color: #B3262B; font-weight: 700; } td.pass { color: #1F7A50; font-weight: 700; }
td.skip { color: #8A6100; font-weight: 700; } td.partial { color: #8A6100; font-weight: 700; }
.tcap { font-family: 'Segoe UI', sans-serif; font-size: 9.5pt; font-weight: 700; color: #1E3448; margin: 12pt 0 3pt; page-break-after: avoid; }
figure { margin: 10pt 0 14pt; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; border: 1px solid #E3E8ED; border-radius: 4px; }
figcaption { font-family: 'Segoe UI', sans-serif; font-size: 9.5pt; color: #3D5A73; margin-top: 5pt; }
figcaption b { color: #0E1B2A; }
.callout { background: #FFF8E5; border: 1px solid #F2C14E; border-radius: 6px; padding: 8pt 12pt; text-align: left; }
.mk { font-size: 1px; color: #fff; line-height: 0; }
/* front matter */
.cover { page: cover; height: 297mm; position: relative; background: #0E1B2A; color: #fff; overflow: hidden; }
.cover .band { position: absolute; left: 0; right: 0; top: 0; height: 92mm; background: #1E3448; }
.cover .inner { position: absolute; left: 24mm; right: 24mm; top: 26mm; bottom: 20mm; font-family: 'Segoe UI', sans-serif; }
.cover .uni { font-size: 15pt; font-weight: 700; letter-spacing: .5px; max-width: 108mm; }
.cover .fac { font-size: 11.5pt; color: #B9C6D2; margin-top: 3pt; }
.cover .tag { display: inline-block; margin-top: 46mm; background: #F2A900; color: #0E1B2A; font-weight: 800; font-size: 10pt; padding: 4pt 10pt; border-radius: 3px; letter-spacing: 1.5px; }
.cover h1 { font-size: 30pt; line-height: 1.15; margin: 10pt 0 8pt; color: #fff; }
.cover .sub { font-size: 13.5pt; color: #CFD9E2; line-height: 1.4; max-width: 150mm; }
.cover .meta { position: absolute; bottom: 0; left: 0; right: 0; font-size: 11pt; }
.cover table { width: auto; font-size: 11pt; margin: 0 0 12pt; }
.cover td { border: none; background: none !important; padding: 2pt 18pt 2pt 0; color: #fff; }
.cover th { background: none; color: #F2A900; padding: 2pt 18pt 4pt 0; font-size: 9.5pt; letter-spacing: 1.5px; }
.cover .hexrow { position: absolute; right: 20mm; top: 14mm; opacity: .95; transform: scale(.8); transform-origin: top right; }
.fm { page-break-before: always; }
.fm-title { font-size: 20pt; font-weight: 700; margin: 4mm 0 12pt; }
.toc { width: 100%; font-family: 'Segoe UI', sans-serif; font-size: 10.5pt; border-collapse: collapse; }
.toc td { border: none; background: none !important; padding: 1.7pt 0; }
.toc td.pg { text-align: right; width: 12mm; color: #1E3448; font-weight: 600; }
.toc tr.l1 td { font-weight: 700; padding-top: 5pt; color: #0E1B2A; }
table.ids td:first-child { white-space: nowrap; }
.toc tr.l2 td.t { padding-left: 16pt; }
.toc .dots { border-bottom: 1px dotted #9AA8B5; }
.sig { margin-top: 26pt; font-family: 'Segoe UI', sans-serif; font-size: 10.5pt; }
.sig td { border: none; padding: 10pt 6pt 2pt; background: none !important; }
.kw { font-family: 'Segoe UI', sans-serif; font-size: 10pt; }
.refs p { text-align: left; padding-left: 28pt; text-indent: -28pt; margin-bottom: 6pt; font-size: 10.5pt; }
"""


def esc(s: str) -> str:
    return html.escape(s, quote=False)


# --------------------------------------------------------------------------- #
# Process body: headings, figures, tables, cross references
# --------------------------------------------------------------------------- #
def process(content: str):
    toc, figs, tabs, labels = [], [], [], {}
    out, chapter, fcount, tcount, mk = [], 0, 0, 0, 0

    # first pass to assign labels (so forward references work)
    ch = 0; fc = tc = 0
    for m in re.finditer(r'<h1 class="chapter" data-n="(\d+)">|<!--FIG id="([^"]+)"|<!--TAB id="([^"]+)"', content):
        if m.group(1):
            ch = int(m.group(1)); fc = tc = 0
        elif m.group(2):
            fc += 1; labels[m.group(2)] = f"Figure {ch}.{fc}"
        else:
            tc += 1; labels["tab:" + m.group(3)] = f"Table {ch}.{tc}"

    def ref(m):
        key = m.group(1)
        return labels.get(key) or labels.get("tab:" + key) or f"??{key}"
    content = re.sub(r"\{\{fig:([\w]+)\}\}", ref, content)
    content = re.sub(r"\{\{tab:([\w]+)\}\}", lambda m: labels.get("tab:" + m.group(1), "??"), content)

    pos = 0
    pattern = re.compile(r'<h1 class="chapter" data-n="(\d+)">(.*?)</h1>|<h2>(.*?)</h2>|'
                         r'<!--FIG id="([^"]+)" src="([^"]+)" w="(\d+)" cap="([^"]+)"-->|'
                         r'<!--TAB id="([^"]+)" cap="([^"]+)"-->', re.S)
    for m in pattern.finditer(content):
        out.append(content[pos:m.start()]); pos = m.end()
        mk += 1; marker = f"QZ{mk:03d}QZ"
        if m.group(1):
            chapter = int(m.group(1)); title = m.group(2)
            toc.append((1, f"Chapter {chapter}: {title}", marker))
            out.append(f'<h1 class="chapter"><span class="num">CHAPTER {chapter}</span>{title}<span class="mk">{marker}</span></h1>')
        elif m.group(3):
            toc.append((2, m.group(3), marker))
            out.append(f'<h2>{m.group(3)}<span class="mk">{marker}</span></h2>')
        elif m.group(4):
            fid, src, w, cap = m.group(4), m.group(5), m.group(6), m.group(7)
            num = labels[fid]
            figs.append((num, cap, marker))
            out.append(f'<figure><img src="../assets/{src}" style="width:{w}%"><figcaption><b>{num}:</b> {cap}'
                       f'<span class="mk">{marker}</span></figcaption></figure>')
        else:
            tid, cap = m.group(8), m.group(9)
            num = labels["tab:" + tid]
            tabs.append((num, cap, marker))
            out.append(f'<div class="tcap">{num}: {cap}<span class="mk">{marker}</span></div>')
    out.append(content[pos:])
    return "".join(out), toc, figs, tabs, mk


# --------------------------------------------------------------------------- #
# Front and back matter
# --------------------------------------------------------------------------- #
def cover() -> str:
    team_rows = "".join(f"<tr><td>{esc(t['name'])}</td><td>{esc(t['id'])}</td></tr>" for t in INFO["team"])
    hexes = "".join(
        f'<polygon points="{x+26},{y} {x+52},{y+15} {x+52},{y+45} {x+26},{y+60} {x},{y+45} {x},{y+15}" '
        f'fill="{c}" fill-opacity="{o}" stroke="#F2A900" stroke-opacity=".5"/>'
        for x, y, c, o in [(0, 0, "#1E3448", 1), (56, 0, "#F2A900", .9), (28, 48, "#1E3448", 1), (84, 48, "#3D5A73", 1),
                           (56, 96, "#D64045", .9), (112, 96, "#1E3448", 1), (84, 144, "#2E9E6B", .9)])
    return f"""
<div class="cover"><div class="band"></div>
 <svg class="hexrow" width="170" height="210" viewBox="0 0 170 210">{hexes}</svg>
 <div class="inner">
  <div class="uni">{esc(INFO['university'])}</div>
  <div class="fac">{esc(INFO['faculty'])}{(' · ' + esc(INFO['course'])) if INFO.get('course') else ''}</div>
  <div class="tag">FINAL PROJECT REPORT · {esc(INFO['project_number']).upper()}</div>
  <h1>{esc(INFO['title'])}</h1>
  <div class="sub">{esc(INFO['subtitle'])}</div>
  <div class="meta">
   <table><tr><th>TEAM MEMBER</th><th>STUDENT ID</th></tr>{team_rows}</table>
   <table><tr><th>SUPERVISED BY</th><th>SUBMITTED</th></tr>
    <tr><td>{esc(INFO['supervisor'])}</td><td>{esc(INFO['date'])}</td></tr></table>
  </div>
 </div></div>"""


def front_matter(toc, figs, tabs, pages) -> str:
    def pg(mk):
        return str(pages.get(mk, ""))
    names = ", ".join(t["name"] for t in INFO["team"])
    sig_rows = "".join(f"<tr><td style='width:45%'>{esc(t['name'])}</td><td>Signature: ______________________</td></tr>" for t in INFO["team"])
    toc_rows = "".join(
        f'<tr class="l{lvl}"><td class="t">{esc(re.sub("<[^>]+>", "", txt))}</td><td class="pg">{pg(mk)}</td></tr>'
        for lvl, txt, mk in toc)
    lof = "".join(f'<tr class="l2"><td class="t"><b>{n}</b>&nbsp; {c}</td><td class="pg">{pg(mk)}</td></tr>' for n, c, mk in figs)
    lot = "".join(f'<tr class="l2"><td class="t"><b>{n}</b>&nbsp; {c}</td><td class="pg">{pg(mk)}</td></tr>' for n, c, mk in tabs)
    abbr = "".join(f"<tr><td style='width:28mm'><b>{a}</b></td><td>{d}</td></tr>" for a, d in ABBREVIATIONS)
    return f"""
<div class="fm"><div class="fm-title">Declaration<span class="mk">QZDECLQZ</span></div>
<p>We, the undersigned, declare that this project report, entitled <i>"{esc(INFO['title'])}"</i>, is our own work and has not been submitted, in whole or in part, for any other degree or qualification. All sources of information and all contributions by others have been acknowledged and cited in accordance with academic conventions. The software, experiments and results described here were produced by the project team, and all results reflect the actual implementation and measurements.</p>
<table class="sig">{sig_rows}</table>
<p style="margin-top:18pt">Date: {esc(INFO['date'])}</p>

<div class="fm-title" style="margin-top:22mm">Acknowledgment<span class="mk">QZACKQZ</span></div>
<p>We would like to express our sincere gratitude to our supervisor, {esc(INFO['supervisor'])}, for guidance and constructive feedback throughout this project. We also thank the {esc(INFO['faculty'])} at the {esc(INFO['university'])} for providing the learning environment and resources, and our colleagues who reviewed and hardened the second version of the software. Finally, we thank the open-source community behind Python and the <code>watchdog</code> library.</p>
</div>

<div class="fm"><div class="fm-title">Abstract<span class="mk">QZABSQZ</span></div>
<p>Programmable Logic Controllers (PLCs) run physical industrial processes, and their control programs are authored and stored as project files on engineering workstations. Attacks such as Stuxnet and TRITON show that an adversary who can alter these files can change the behaviour of the plant at the next program download. This project designs, implements and evaluates a <b>PLC Project File Integrity Monitoring (FIM) Watchdog</b>: a lightweight Python 3 tool that computes SHA-256 fingerprints of every PLC source and configuration file, stores them in a baseline manifest authenticated with HMAC-SHA256, and detects unauthorised modifications, additions and deletions both offline and in real time using the <code>watchdog</code> file-system event library.</p>
<p>The system classifies deviations by the criticality of the file type (CRITICAL for IEC 61131-3, Rockwell and Siemens logic files; HIGH for configuration and I/O data) and writes every alert as a tamper-evident, HMAC-chained JSON record ready for SIEM ingestion. A hardened second version adds fail-closed trust checks, an approved re-baselining workflow with version history and rollback pinning, change context for Structured Text and JSON files, heartbeats and periodic reconciliation. Evaluated on Windows 11 against a mock engineering directory, the watchdog detected all five simulated offline modifications (four CRITICAL, one HIGH, exit code 2) and 10 of 10 real-time changes with a median latency of 1.53 s and zero false alerts. It also detected every attempt to tamper with its own manifest or alert log. 35 of 36 automated tests passed (one skipped for privilege reasons), and a 1,000-file tree was audited in 0.72 s. The results show that a transparent, low-cost integrity control aligned with IEC 62443-3-3 SR 3.4 and NIST SP 800-82 can be built from standard cryptographic primitives.</p>
<p class="kw"><b>Keywords:</b> Industrial Control Systems, PLC, OT security, File Integrity Monitoring, SHA-256, HMAC, engineering workstation, tamper-evident logging, watchdog, SIEM.</p>
</div>

<div class="fm"><div class="fm-title">Table of Contents<span class="mk">QZTOCQZ</span></div>
<table class="toc">
<tr class="l1"><td class="t">Declaration</td><td class="pg">{pg('QZDECLQZ')}</td></tr>
<tr class="l1"><td class="t">Acknowledgment</td><td class="pg">{pg('QZACKQZ')}</td></tr>
<tr class="l1"><td class="t">Abstract</td><td class="pg">{pg('QZABSQZ')}</td></tr>
<tr class="l1"><td class="t">List of Figures</td><td class="pg">{pg('QZLOFQZ')}</td></tr>
<tr class="l1"><td class="t">List of Tables</td><td class="pg">{pg('QZLOTQZ')}</td></tr>
<tr class="l1"><td class="t">List of Abbreviations</td><td class="pg">{pg('QZABBQZ')}</td></tr>
{toc_rows}
<tr class="l1"><td class="t">References</td><td class="pg">{pg('QZREFQZ')}</td></tr>
<tr class="l1"><td class="t">Appendix A: User Guide and Command Reference</td><td class="pg">{pg('QZAPAQZ')}</td></tr>
<tr class="l1"><td class="t">Appendix B: Additional Implementation Screenshots</td><td class="pg">{pg('QZAPBQZ')}</td></tr>
<tr class="l1"><td class="t">Appendix C: SIEM Searches and Source Availability</td><td class="pg">{pg('QZAPCQZ')}</td></tr>
</table></div>

<div class="fm"><div class="fm-title">List of Figures<span class="mk">QZLOFQZ</span></div><table class="toc">{lof}</table></div>
<div class="fm"><div class="fm-title">List of Tables<span class="mk">QZLOTQZ</span></div><table class="toc">{lot}</table>
<div class="fm-title" style="margin-top:14mm">List of Abbreviations<span class="mk">QZABBQZ</span></div><table class="small">{abbr}</table></div>
"""


def back_matter() -> str:
    refs = "".join(f"<p>[{i}]&nbsp;&nbsp;{r}</p>" for i, r in enumerate(REFERENCES, 1))
    fig = lambda src, w, cap: f'<figure><img src="../assets/{src}" style="width:{w}%"><figcaption>{cap}</figcaption></figure>'
    return f"""
<h1 class="chapter"><span class="num">BIBLIOGRAPHY</span>References<span class="mk">QZREFQZ</span></h1>
<div class="refs">{refs}</div>

<h1 class="chapter"><span class="num">APPENDIX A</span>User Guide and Command Reference<span class="mk">QZAPAQZ</span></h1>
<h3>A.1 Installation (Windows PowerShell)</h3>
<pre class="code">cd plc-fim-watchdog-v2
py -3 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt        # installs watchdog</pre>
<h3>A.2 Demonstration sequence</h3>
<pre class="code">python fim_watchdog.py baseline                  # enrol the known-good mock project
python fim_watchdog.py verify                    # expect: Integrity OK, exit 0
python demo_tamper.py tamper                     # simulate offline tampering
python fim_watchdog.py verify                    # expect: 5 alerts, 4 CRITICAL, exit 2
python demo_tamper.py restore
python fim_watchdog.py watch                     # terminal 1: real-time monitor
python demo_tamper.py tamper                     # terminal 2: alerts appear in terminal 1
python demo_tamper.py restore                    # terminal 2: INFO RESTORED in terminal 1
python fim_watchdog.py verify-log                # verify signed alert-log chain
python fim_watchdog.py rebaseline --ticket CHG-001 --approver "Lab reviewer"
python fim_watchdog.py compare --previous baseline\\history\\&lt;id&gt;.json
python -m unittest discover -s tests -v          # 36 tests
python benchmarks\\benchmark_fim.py --output benchmarks\\local-results</pre>
<h3>A.3 Options</h3>
<table class="small"><tr><th>Option</th><th>Default</th><th>Meaning</th></tr>
<tr><td><code>--root</code></td><td>engineering_workstation/PLC_Projects</td><td>Monitored directory</td></tr>
<tr><td><code>--manifest</code></td><td>baseline/manifest.json</td><td>Signed baseline path (must be outside root)</td></tr>
<tr><td><code>--key-file</code></td><td>~/.plc_fim/hmac.key or $FIM_KEY_FILE</td><td>32-byte HMAC key</td></tr>
<tr><td><code>--log</code></td><td>logs/fim_alerts.jsonl</td><td>Signed JSON-lines alert log</td></tr>
<tr><td><code>--backend</code></td><td>native</td><td><code>native</code> (watchdog events) or <code>reconcile</code> (periodic scan only)</td></tr>
<tr><td><code>--debounce / --reconcile-interval / --heartbeat-interval</code></td><td>0.5 s / 30 s / 30 s</td><td>Timing parameters</td></tr>
<tr><td><code>--max-log-bytes / --log-backups</code></td><td>10 MiB / 5</td><td>Log rotation</td></tr>
<tr><td><code>--expected-baseline-id</code></td><td>—</td><td>Pin the approved baseline ID (rollback protection)</td></tr>
<tr><td><code>--policy</code></td><td>—</td><td>Signed per-file severity escalation (JSON)</td></tr>
</table>

<h1 class="chapter"><span class="num">APPENDIX B</span>Additional Implementation Screenshots<span class="mk">QZAPBQZ</span></h1>
{fig("shot_02_verify_clean.png", 62, "B.1: verify on the clean baseline: Integrity OK, exit code 0")}
{fig("shot_05_restore.png", 62, "B.2: Restoring the mock project after the demonstration")}
{fig("shot_06_verify_restored.png", 62, "B.3: verify after restore returns to a clean state")}
{fig("shot_08_verify_log.png", 55, "B.4: verify-log on the genuine log: 18 records, no issues")}
{fig("shot_14_check_evidence.png", 100, "B.5: External evidence check: matching digest (INFO, exit 0) and mismatching digest (CRITICAL, exit 2)")}

<h1 class="chapter"><span class="num">APPENDIX C</span>SIEM Searches and Source Availability<span class="mk">QZAPCQZ</span></h1>
<h3>C.1 Missing-heartbeat detection (Splunk SPL template)</h3>
<pre class="code">index=plc_fim sourcetype=plc:fim:json event=HEARTBEAT earliest=-10m
| stats latest(_time) as last_seen by host monitored_root
| inputlookup append=true plc_expected_monitors.csv
| stats max(last_seen) as last_seen by host monitored_root
| where isnull(last_seen) OR now()-last_seen&gt;90
| eval status=if(isnull(last_seen),"MISSING","STALE")</pre>
<h3>C.2 Change triage</h3>
<pre class="code">index=plc_fim sourcetype=plc:fim:json event=HASH_MISMATCH
| spath
| table _time host path severity details.change_kind details.changed_fields{{}} details.authorization</pre>
<h3>C.3 Splunk parsing configuration (props.conf)</h3>
<pre class="code">[plc:fim:json]
SHOULD_LINEMERGE = false
LINE_BREAKER = ([\\r\\n]+)
TIME_PREFIX = "timestamp_utc"\\s*:\\s*"
TIME_FORMAT = %Y-%m-%dT%H:%M:%S.%3N%:z
KV_MODE = json</pre>
<h3>C.4 Source code and evidence</h3>
<p>The source code is published at <b>{esc(INFO['repository'])}</b>. The raw evidence used in Chapter 6 is included with the project: <code>docs/windows-run/*.txt</code> (captured CLI outputs), <code>benchmarks/windows-results/summary.json</code> and <code>scale_runs.csv</code> (benchmark data), and <code>logs/fim_alerts.jsonl</code> (signed alert log generated during testing). The figures were generated reproducibly by <code>deliverables/build/build_assets.py</code>.</p>
"""


# --------------------------------------------------------------------------- #
# Render
# --------------------------------------------------------------------------- #
def render(doc: str, pdf: Path):
    HTML_OUT.write_text(doc, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={tmp}", f"--print-to-pdf={pdf}", HTML_OUT.as_uri()],
                       check=True, capture_output=True, timeout=300)


def locate(pdf: Path, markers) -> dict:
    pages = {}
    with fitz.open(pdf) as d:
        for i, page in enumerate(d):
            text = page.get_text()
            for mk in re.findall(r"QZ\w+?QZ", text):
                pages.setdefault(mk, i + 1)
    return pages


def main():
    body, toc, figs, tabs, _ = process(CONTENT)
    pages = {}
    for _pass in (1, 2):
        doc = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{esc(INFO['title'])} — Final Report</title>"
               f"<style>{CSS}</style></head><body>{cover()}{front_matter(toc, figs, tabs, pages)}{body}{back_matter()}</body></html>")
        render(doc, OUT_PDF)
        new_pages = locate(OUT_PDF, None)
        if new_pages == pages:
            break
        pages = new_pages
    # third render only if numbers changed layout (TOC numbers have fixed width, so normally stable)
    if locate(OUT_PDF, None) != pages:
        print("warning: page numbers shifted between passes")
    with fitz.open(OUT_PDF) as d:
        print(f"Report written: {OUT_PDF}  ({d.page_count} pages)")


if __name__ == "__main__":
    main()
