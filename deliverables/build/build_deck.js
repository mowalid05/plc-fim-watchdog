// Builds deliverables/PLC_FIM_Watchdog_Presentation.pptx
// Run:  node build_deck.js      (from deliverables/build)
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa6");
const { applyTheme } = require("./apply_theme.js");

const ROOT = path.resolve(__dirname, "..");
const ASSETS = path.join(ROOT, "assets");
const OUT = path.join(ROOT, "PLC_FIM_Watchdog_Presentation.pptx");
const INFO = JSON.parse(fs.readFileSync(path.join(ROOT, "project_info.json"), "utf8"));

// ---------- palette (hex, used where scheme colours are not allowed: images, charts, shadows, borders)
const H = {
  NAVY: "0E1B2A", SLATE: "1E3448", STEEL: "3D5A73", MUTED: "6B7C8C", ICE: "EEF2F5", WHITE: "FFFFFF",
  AMBER: "F2A900", RED: "D64045", GREEN: "2E9E6B", CYAN: "2A9DB8", VIOLET: "8E5BD0", LINE: "D5DDE4",
};
const THEME = {
  name: "PLC FIM Hex",
  headFontFace: "Segoe UI Semibold",
  bodyFontFace: "Segoe UI",
  colors: {
    dk1: H.NAVY, lt1: H.WHITE, dk2: H.SLATE, lt2: H.ICE,
    accent1: H.AMBER, accent2: H.RED, accent3: H.GREEN, accent4: H.STEEL, accent5: H.CYAN, accent6: H.VIOLET,
    hlink: H.CYAN, folHlink: H.VIOLET,
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = INFO.title;
pres.subject = "Project 19 presentation";
pres.author = INFO.team.map((t) => t.name).join(", ");
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const S = pres.shapes;

// ---------- helpers: generated art
function hexPoints(cx, cy, r) {
  const p = [];
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 3) * i + Math.PI / 6;
    p.push(`${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`);
  }
  return p.join(" ");
}
async function hexPattern(file, w, h, stroke, maxOpacity, originRight) {
  const r = 46, dx = r * Math.sqrt(3), dy = r * 1.5;
  let polys = "";
  for (let row = -1; row * dy < h + r; row++) {
    for (let col = -1; col * dx < w + r; col++) {
      const cx = col * dx + (row % 2 ? dx / 2 : 0), cy = row * dy;
      const ox = originRight ? w : 0;
      const d = Math.hypot(cx - ox, cy) / Math.hypot(w, h);
      const op = Math.max(0, maxOpacity * (1 - d * 1.6));
      if (op > 0.01) polys += `<polygon points="${hexPoints(cx, cy, r - 3)}" fill="none" stroke="#${stroke}" stroke-width="2" opacity="${op.toFixed(3)}"/>`;
    }
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">${polys}</svg>`;
  await sharp(Buffer.from(svg)).png().toFile(file);
  return file;
}
const iconCache = {};
async function icon(name, hex, size = 256) {
  const key = name + hex;
  if (iconCache[key]) return iconCache[key];
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(fa[name], { color: "#" + hex, size }));
  const buf = await sharp(Buffer.from(svg)).resize(size, size).png().toBuffer();
  return (iconCache[key] = "image/png;base64," + buf.toString("base64"));
}
const sizes = {};
async function loadSizes() {
  for (const f of fs.readdirSync(ASSETS).filter((f) => f.endsWith(".png"))) {
    const m = await sharp(path.join(ASSETS, f)).metadata();
    sizes[f] = [m.width, m.height];
  }
}
// fit an asset into a box, centred; returns placed rect
function fitImage(slide, file, x, y, w, h, opts = {}) {
  const [iw, ih] = sizes[file];
  const s = Math.min(w / iw, h / ih);
  const pw = iw * s, ph = ih * s;
  const px = x + (opts.alignLeft ? 0 : (w - pw) / 2), py = y + (opts.alignTop ? 0 : (h - ph) / 2);
  if (opts.frame) {
    slide.addShape(S.ROUNDED_RECTANGLE, {
      x: px - 0.06, y: py - 0.06, w: pw + 0.12, h: ph + 0.12, rectRadius: 0.08,
      fill: { color: C.text1 }, line: { color: C.text1, width: 0 },
      shadow: { type: "outer", color: "000000", opacity: 0.25, blur: 8, offset: 3, angle: 90 },
      objectName: "frame " + file,
    });
  }
  slide.addImage({ path: path.join(ASSETS, file), x: px, y: py, w: pw, h: ph, altText: opts.alt || file, objectName: file });
  return { x: px, y: py, w: pw, h: ph };
}
function shadow() { return { type: "outer", color: "1E3448", opacity: 0.14, blur: 7, offset: 2, angle: 90 }; }

// hexagon badge (flat-top in PowerPoint): fill colour, optional icon or text
async function hexBadge(slide, x, y, w, fill, opt = {}) {
  const h = w * 0.866;
  slide.addShape(S.HEXAGON, { x, y, w, h, fill: { color: fill }, line: { color: opt.line || fill, width: opt.lineW || 0 }, objectName: opt.name || "hex" });
  if (opt.icon) {
    const s = w * (opt.iconScale || 0.46);
    slide.addImage({ data: await icon(opt.icon, opt.iconColor || "FFFFFF"), x: x + (w - s) / 2, y: y + (h - s) / 2, w: s, h: s, altText: opt.icon });
  }
  if (opt.text) {
    slide.addText(opt.text, { x, y, w, h, align: "center", valign: "middle", margin: 0, fontSize: opt.fontSize || 14, bold: true, color: opt.textColor || C.background1, isTextBox: true });
  }
}
function card(slide, x, y, w, h, opt = {}) {
  slide.addShape(S.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.1, fill: { color: opt.fill || C.background1 },
    line: { color: opt.line || H.LINE, width: opt.lineW ?? 0.75 }, shadow: opt.noShadow ? undefined : shadow(), objectName: opt.name || "card",
  });
  if (opt.accent) slide.addShape(S.RECTANGLE, { x: x + 0.18, y: y, w: 0.6, h: 0.06, fill: { color: opt.accent }, line: { color: opt.accent, width: 0 }, objectName: "card tab" });
}
function txt(slide, text, o) { slide.addText(text, Object.assign({ isTextBox: true, margin: 0, valign: "top", fontSize: 13, color: C.text1 }, o)); }

// ---------- layouts
const FOOT = "PLC FIM Watchdog  ·  " + INFO.project_number;
async function defineLayouts() {
  const lightPat = await hexPattern(path.join(ASSETS, "deck_hex_light.png"), 900, 520, H.STEEL, 0.28, true);
  const darkPat = await hexPattern(path.join(ASSETS, "deck_hex_dark.png"), 1400, 1000, H.AMBER, 0.32, true);
  pres.defineSlideMaster({
    title: "HEX_TITLE", background: { color: C.text1 },
    objects: [
      { image: { path: darkPat, x: 4.3, y: 0, w: 9.03, h: 6.45 } },
      { placeholder: { options: { name: "title", type: "title", align: "left", x: 0.7, y: 2.0, w: 7.6, h: 1.9, fontSize: 38, bold: true, color: C.background1, valign: "bottom", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 4.05, w: 7.4, h: 0.9, fontSize: 16, color: "C9D4DE", valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "HEX_DARK", background: { color: C.text1 },
    objects: [
      { image: { path: darkPat, x: 6.3, y: 0, w: 7.03, h: 5.02 } },
      { placeholder: { options: { name: "title", type: "title", align: "left", x: 0.6, y: 0.55, w: 10.5, h: 0.85, fontSize: 30, bold: true, color: C.background1, valign: "middle", margin: 0 }, text: "" } },
      { text: { text: FOOT, options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 9, color: "8FA1B3", margin: 0 } } },
    ],
    slideNumber: { x: 12.25, y: 7.0, w: 0.5, h: 0.3, fontSize: 9, color: "8FA1B3", align: "right" },
  });
  pres.defineSlideMaster({
    title: "HEX_CONTENT", background: { color: C.background1 },
    objects: [
      { image: { path: lightPat, x: 9.6, y: 0, w: 3.73, h: 2.15 } },
      { placeholder: { options: { name: "title", type: "title", align: "left", x: 0.6, y: 0.6, w: 10.8, h: 0.8, fontSize: 28, bold: true, color: C.text1, valign: "middle", margin: 0 }, text: "" } },
      { line: { x: 0.6, y: 6.92, w: 12.13, h: 0, line: { color: H.LINE, width: 0.75 } } },
      { text: { text: FOOT, options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 9, color: H.MUTED, margin: 0 } } },
    ],
    slideNumber: { x: 12.25, y: 7.0, w: 0.5, h: 0.3, fontSize: 9, color: H.MUTED, align: "right" },
  });
}

// section chip above title: small amber hexagon with number + label
function chip(slide, num, label, dark) {
  slide.addShape(S.HEXAGON, { x: 0.6, y: 0.28, w: 0.36, h: 0.31, fill: { color: C.accent1 }, line: { color: C.accent1, width: 0 }, objectName: "section hex" });
  txt(slide, String(num).padStart(2, "0"), { x: 0.6, y: 0.28, w: 0.36, h: 0.31, fontSize: 9, bold: true, align: "center", valign: "middle", color: C.text1 });
  txt(slide, label.toUpperCase(), { x: 1.05, y: 0.28, w: 8, h: 0.31, fontSize: 11, bold: true, charSpacing: 3, valign: "middle", color: dark ? C.accent1 : C.accent4 });
}
let currentSection = null;
function section(title) { pres.addSection({ title }); currentSection = title; }
function newSlide(master, num, label, title) {
  const s = pres.addSlide({ masterName: master, sectionTitle: currentSection });
  if (num !== null) chip(s, num, label, master !== "HEX_CONTENT");
  if (title) s.addText(title, { placeholder: "title" });
  return s;
}

// ======================================================================
async function build() {
  await loadSizes();
  await defineLayouts();

  // ---------------- 1. Title
  section("Title");
  {
    const s = pres.addSlide({ masterName: "HEX_TITLE", sectionTitle: currentSection });
    txt(s, (INFO.project_number + (INFO.course ? "  ·  " + INFO.course : "")).toUpperCase(), { x: 0.7, y: 1.45, w: 7.6, h: 0.35, fontSize: 12, bold: true, charSpacing: 3, color: C.accent1 });
    s.addText("PLC Project File Integrity Monitoring (FIM) Watchdog", { placeholder: "title" });
    s.addText(INFO.subtitle, { placeholder: "body" });
    // honeycomb
    const w = 1.45, h = w * 0.866, cx = 10.0, cy = 2.75;
    const cells = [
      [0, 0, C.accent1, "FaShieldHalved", H.NAVY], [0, -1, C.text2, "FaMicrochip"], [0.75, -0.5, C.accent4, "FaFileCode"],
      [0.75, 0.5, C.text2, "FaFingerprint"], [0, 1, C.accent4, "FaKey"], [-0.75, 0.5, C.text2, "FaBell"], [-0.75, -0.5, C.accent4, "FaLaptopCode"],
    ];
    for (const [ox, oy, fill, ic, icCol] of cells) {
      await hexBadge(s, cx + ox * w, cy + oy * h, w, fill, { icon: ic, iconColor: icCol || "FFFFFF", iconScale: 0.42, line: H.NAVY, lineW: 3, name: "honeycomb " + ic });
    }
    // team
    txt(s, "TEAM", { x: 0.7, y: 5.25, w: 2, h: 0.3, fontSize: 10, bold: true, charSpacing: 3, color: C.accent1 });
    INFO.team.forEach((m, i) => {
      txt(s, [{ text: m.name, options: { bold: true, color: C.background1, breakLine: true } }, { text: m.id, options: { color: "8FA1B3", fontSize: 11 } }],
        { x: 0.7 + i * 3.45, y: 5.6, w: 3.35, h: 0.65, fontSize: 12.5 });
    });
    txt(s, `Supervisor: ${INFO.supervisor}   ·   ${INFO.faculty}, ${INFO.university}   ·   ${INFO.date}`, { x: 0.7, y: 6.6, w: 12, h: 0.35, fontSize: 11, color: "8FA1B3" });
    s.addNotes(`Opening (about 1 minute).
Good morning. Our project is number 19: a File Integrity Monitoring watchdog for PLC project files.
In one sentence: we built a tool that sits on an OT engineering workstation, fingerprints every PLC project file with SHA-256, keeps those fingerprints in a cryptographically signed baseline, and raises severity-ranked alerts the moment a file is modified, added or deleted, either while it is watching in real time or when we audit offline.
Introduce the team members and who will present which part. Suggested split: member 1 introduction to requirements (slides 2-11), member 2 design and implementation (slides 12-21), member 3 testing, results and conclusion (slides 22-30).
Everything you will see today, the screenshots, the numbers and the charts, comes from real runs of the code on Windows 11, and it matches the written report.`);
  }

  // ---------------- 2. Agenda
  {
    const s = newSlide("HEX_CONTENT", null, null, "Agenda");
    const items = [
      ["Introduction & background", "FaIndustry"], ["Problem & motivation", "FaTriangleExclamation"], ["Aim & objectives", "FaBullseye"],
      ["Literature review", "FaBook"], ["System requirements", "FaListCheck"], ["Analysis & design", "FaSitemap"],
      ["Architecture & diagrams", "FaLayerGroup"], ["Implementation & technologies", "FaLaptopCode"], ["Testing & evaluation", "FaFlask"],
      ["Results & discussion", "FaChartLine"], ["Conclusion & future work", "FaRocket"], ["References", "FaBookOpen"],
    ];
    const colW = 3.95;
    for (let i = 0; i < items.length; i++) {
      const col = Math.floor(i / 4), row = i % 4;
      const x = 0.6 + col * (colW + 0.15), y = 1.75 + row * 1.2;
      card(s, x, y, colW, 1.0, { name: "agenda card " + (i + 1) });
      await hexBadge(s, x + 0.2, y + 0.18, 0.74, i % 2 ? C.accent4 : C.text2, { icon: items[i][1] === "FaBookOpen" ? "FaBook" : items[i][1], iconScale: 0.42 });
      txt(s, String(i + 1).padStart(2, "0"), { x: x + 1.1, y: y + 0.17, w: 1, h: 0.3, fontSize: 11, bold: true, color: C.accent1 });
      txt(s, items[i][0], { x: x + 1.1, y: y + 0.45, w: colW - 1.25, h: 0.4, fontSize: 15, bold: true });
    }
    s.addNotes(`Agenda (about 30 seconds).
We follow the structure required for the submission: we start with the background and the problem, then our aim and seven objectives, related work, the requirements, the design and architecture, how we implemented it, how we tested it, the measured results and what they mean, and finally the conclusion, future work and references.
The PDF report follows exactly the same structure in chapters 1 to 7, so any number you see on a slide can be found in the report.`);
  }

  // ---------------- 3. Background
  section("Introduction & Background");
  {
    const s = newSlide("HEX_CONTENT", 1, "Introduction & background", "PLC logic is born on a Windows PC, not on the PLC");
    const steps = [
      ["FaLaptopCode", "Workstation (EWS)", "Windows PC with Studio 5000, TIA Portal or CODESYS", C.text2],
      ["FaFileCode", "PLC project files", ".st  .L5X  .ACD  .ap17  .project + I/O, tags, config", C.accent4],
      ["FaArrowRight", "Download", "Engineer pushes compiled logic to the controller", C.accent5],
      ["FaMicrochip", "PLC", "Executes the scan: read inputs → logic → outputs", C.text2],
      ["FaIndustry", "Physical process", "Boilers, conveyors, pumps, safety interlocks", C.accent2],
    ];
    const w = 1.5, gap = (12.13 - 5 * 2.2) / 4;
    for (let i = 0; i < steps.length; i++) {
      const x = 0.6 + i * (2.2 + gap);
      await hexBadge(s, x + 0.35, 1.8, w, steps[i][3], { icon: steps[i][0], iconScale: 0.42 });
      txt(s, steps[i][1], { x, y: 3.25, w: 2.2, h: 0.4, fontSize: 15, bold: true, align: "center" });
      txt(s, steps[i][2], { x, y: 3.65, w: 2.2, h: 0.8, fontSize: 11.5, align: "center", color: C.accent4 });
      if (i < 4) s.addShape(S.CHEVRON, { x: x + 2.2 + gap / 2 - 0.12, y: 2.35, w: 0.24, h: 0.32, fill: { color: C.accent1 }, line: { color: C.accent1, width: 0 }, objectName: "flow chevron" });
    }
    card(s, 0.6, 4.75, 12.13, 1.85, { fill: C.background2, line: C.background2, noShadow: true, name: "key point" });
    await hexBadge(s, 0.9, 5.15, 1.0, C.accent1, { icon: "FaCircleExclamation", iconColor: H.NAVY });
    txt(s, "Whoever controls the project files on the workstation controls what the PLC will run next.", { x: 2.2, y: 4.95, w: 10.3, h: 0.5, fontSize: 17, bold: true, valign: "middle" });
    txt(s, "NIST SP 800-82 Rev. 3 names engineering workstations and control-logic integrity as key OT concerns [1]; IEC 62443-3-3 SR 3.4 requires the capability to detect unauthorised changes to software and information [20].",
      { x: 2.2, y: 5.6, w: 10.3, h: 0.9, fontSize: 13, color: C.text2 });
    s.addNotes(`Background (about 1.5 minutes).
Industrial control systems run physical processes: power, water, oil and gas, manufacturing. The heart of each one is the PLC, the Programmable Logic Controller, which repeats a scan cycle: read inputs, execute the logic, drive outputs.
The key point for our project is that the PLC program is not written on the PLC. It is written and stored on an engineering workstation, an ordinary Windows PC running vendor software such as Rockwell Studio 5000, Siemens TIA Portal or CODESYS. From there the engineer downloads it to the controller.
So the files on that PC are effectively the source of truth for what the controller will run next. If somebody changes them, the next routine download carries the change into the plant.
Standards agree: NIST SP 800-82 Rev. 3 points to engineering workstations and logic integrity, and IEC 62443-3-3 requirement SR 3.4 asks for the ability to detect unauthorised changes to software and information. That requirement is exactly what our tool provides at file level.`);
  }

  // ---------------- 4. What we monitor
  {
    const s = newSlide("HEX_CONTENT", 1, "Introduction & background", "What we monitor: the mock engineering directory");
    const classes = [
      ["PLC logic", "CRITICAL", C.accent2, ".st .scl .il .ld .fbd .sfc  ·  .L5X .L5K .ACD  ·  .ap17–19 .zap  ·  .project .pro .rss .mer …", "FaFileCode"],
      ["Configuration · tags · I/O", "HIGH", C.accent1, ".xml .json .csv .ini .cfg .yaml .yml", "FaGears"],
      ["Any other file", "HIGH / WARNING if added", C.accent4, "e.g. .txt — still hashed, still alerted", "FaFilePen"],
      ["Ignored (editor/OS noise)", "never alerted", C.accent3, "~$*  .~*  .#*  *.tmp *.swp *.bak *~ *.lock  Thumbs.db  desktop.ini", "FaCircleCheck"],
    ];
    for (let i = 0; i < classes.length; i++) {
      const y = 1.7 + i * 1.22;
      card(s, 0.6, y, 7.2, 1.05, { name: "class card" });
      await hexBadge(s, 0.8, y + 0.17, 0.82, classes[i][2], { icon: classes[i][4], iconScale: 0.42, iconColor: i === 1 ? H.NAVY : "FFFFFF" });
      txt(s, classes[i][0], { x: 1.85, y: y + 0.14, w: 3.4, h: 0.35, fontSize: 15, bold: true });
      s.addShape(S.ROUNDED_RECTANGLE, { x: 5.35, y: y + 0.14, w: 2.25, h: 0.34, rectRadius: 0.17, fill: { color: classes[i][2] }, line: { color: classes[i][2], width: 0 }, objectName: "severity pill" });
      txt(s, classes[i][1], { x: 5.35, y: y + 0.14, w: 2.25, h: 0.34, fontSize: 10.5, bold: true, align: "center", valign: "middle", color: i === 1 ? C.text1 : C.background1 });
      txt(s, classes[i][3], { x: 1.85, y: y + 0.55, w: 5.8, h: 0.45, fontSize: 11, color: C.accent4, fontFace: "Consolas" });
    }
    // tree
    s.addShape(S.ROUNDED_RECTANGLE, { x: 8.2, y: 1.7, w: 4.53, h: 4.75, rectRadius: 0.1, fill: { color: C.text1 }, line: { color: C.text1, width: 0 }, shadow: shadow(), objectName: "tree panel" });
    const tree = [
      ["PLC_Projects/", H.AMBER, true], ["├─ Line1_Conveyor/", "C9D4DE", true], ["│  ├─ main_program.st", "FF8A8E"], ["│  ├─ safety_interlocks.st", "FF8A8E"],
      ["│  ├─ Line1_Conveyor.L5X", "FF8A8E"], ["│  └─ io_map.csv", H.AMBER], ["└─ Boiler_Control/", "C9D4DE", true], ["   ├─ boiler_logic.st", "FF8A8E"],
      ["   ├─ controller_config.json", H.AMBER], ["   └─ hmi_tags.xml", H.AMBER],
    ];
    txt(s, tree.map((t, i) => ({ text: t[0], options: { color: t[1], bold: !!t[2], breakLine: i < tree.length - 1 } })), { x: 8.45, y: 1.95, w: 4.1, h: 3.4, fontSize: 13, fontFace: "Consolas", paraSpaceAfter: 3 });
    txt(s, [{ text: "MAX_PRESSURE : REAL := 12.5;", options: { color: "7FD1E3", breakLine: true } }, { text: "(* bar - trip point, DO NOT RAISE *)", options: { color: "8FA1B3" } }],
      { x: 8.45, y: 5.45, w: 4.1, h: 0.8, fontSize: 11, fontFace: "Consolas" });
    s.addNotes(`What we monitor (about 1 minute). This is objective O1.
We built a realistic mock engineering directory with two plant areas. Line1_Conveyor has an IEC 61131-3 Structured Text main program, a safety-interlock function block, a Rockwell L5X export and an I/O map. Boiler_Control has burner logic with a pressure trip point, a controller configuration in JSON and HMI tags in XML.
The tool knows that not all files are equally dangerous. Anything that encodes logic (Structured Text, L5X, ACD, TIA Portal, CODESYS projects and so on) is CRITICAL when changed. Configuration, tags and I/O maps are HIGH. Any other file is still hashed and still alerted. Only well-known editor and operating-system temporary files are ignored, so normal editing does not flood the analyst.
At the bottom right is a line from boiler_logic.st: the maximum pressure trip point of 12.5 bar. Raising that one number is exactly the kind of small, dangerous change an attacker would make.`);
  }

  // ---------------- 5. Problem statement
  section("Problem & Motivation");
  {
    const s = newSlide("HEX_CONTENT", 2, "Problem statement", "The problem: silent changes to logic at rest");
    s.addShape(S.ROUNDED_RECTANGLE, { x: 0.6, y: 1.65, w: 12.13, h: 1.45, rectRadius: 0.12, fill: { color: C.text1 }, line: { color: C.text1, width: 0 }, objectName: "question banner" });
    await hexBadge(s, 0.95, 1.92, 1.04, C.accent1, { icon: "FaQuestion", iconColor: H.NAVY });
    txt(s, "“Has any PLC project file on this workstation changed since it was last approved — and if so, what, when, and how severe is it?”",
      { x: 2.3, y: 1.75, w: 10.2, h: 1.25, fontSize: 19, italic: true, valign: "middle", color: C.background1 });
    const probs = [
      ["FaUserSecret", C.accent2, "Tampering at rest", "An attacker or insider on the EWS raises a trip set-point, bypasses an interlock, injects a rogue block or deletes configuration. The next legitimate download carries it to the PLC."],
      ["FaMagnifyingGlass", C.accent1, "Generic tools are OT-blind", "Classic FIM tools do not know that .st or .L5X encodes safety-critical logic. Commercial OT change-management suites are expensive and vendor-specific."],
      ["FaBug", C.accent4, "The checker can be attacked too", "If the attacker can edit the reference hashes or the alert log, a naïve monitor reports “clean” — the worst possible outcome."],
    ];
    for (let i = 0; i < 3; i++) {
      const x = 0.6 + i * 4.11;
      card(s, x, 3.45, 3.91, 3.15, { accent: probs[i][1], name: "problem card" });
      await hexBadge(s, x + 0.25, 3.75, 0.85, probs[i][1], { icon: probs[i][0], iconColor: i === 1 ? H.NAVY : "FFFFFF" });
      txt(s, probs[i][2], { x: x + 1.25, y: 3.8, w: 2.5, h: 0.75, fontSize: 16, bold: true, valign: "middle" });
      txt(s, probs[i][3], { x: x + 0.25, y: 4.75, w: 3.45, h: 1.75, fontSize: 12.5, color: C.text2 });
    }
    s.addNotes(`Problem statement (about 1.5 minutes).
The question we want to answer is on the banner: has any PLC project file changed since it was last approved, and if it has, what changed, when, and how severe is it?
There are three parts to the problem.
First, tampering at rest. An attacker who reaches the workstation, or an insider, can edit the files directly: raise a trip set-point, bypass an interlock, add a rogue logic block or delete configuration. Often a legitimate engineer then downloads the project without noticing.
Second, existing tools. Generic file-integrity tools such as Tripwire or AIDE treat every file the same; they do not know that a Structured Text file is safety-critical. Vendor OT change-management products do know, but they are commercial, licensed per asset and tied to one vendor.
Third, and this is the part most student projects ignore: the checker itself can be attacked. If the attacker can also rewrite the list of reference hashes, or delete the alert from the log, the monitor will happily report clean. A false clean is the most dangerous result for an integrity control, so our design has to protect its own data.`);
  }

  // ---------------- 6. Motivation timeline
  {
    const s = newSlide("HEX_CONTENT", 2, "Motivation", "Logic manipulation is a proven attack path");
    const ev = [
      ["2010", "Stuxnet", "Infected Siemens Step 7 project files and engineering software to inject code into S7 PLCs driving centrifuges — while hiding it from operators [3], [4].", C.accent2],
      ["2015", "Ukraine grid", "Attackers inside the control environment operated breakers and damaged OT assets at scale [7].", C.accent1],
      ["2017", "TRITON / TRISIS", "Reached Triconex safety controllers through an engineering workstation and tried to reprogram the safety system [5], [6].", C.accent2],
      ["2022", "INCONTROLLER", "State-sponsored toolkit targeting multiple PLC families and their engineering protocols [27].", C.accent1],
    ];
    s.addShape(S.LINE, { x: 0.9, y: 2.55, w: 11.5, h: 0, line: { color: H.STEEL, width: 2.5 }, objectName: "timeline" });
    for (let i = 0; i < ev.length; i++) {
      const x = 0.6 + i * 3.1;
      await hexBadge(s, x + 0.95, 2.05, 1.15, ev[i][3], { text: ev[i][0], fontSize: 17, textColor: i % 2 ? C.text1 : C.background1 });
      txt(s, ev[i][1], { x, y: 3.2, w: 3.0, h: 0.4, fontSize: 17, bold: true, align: "center" });
      txt(s, ev[i][2], { x: x + 0.1, y: 3.65, w: 2.8, h: 1.5, fontSize: 12, align: "center", color: C.text2 });
    }
    card(s, 0.6, 5.35, 12.13, 1.3, { fill: C.background2, line: C.background2, noShadow: true, name: "mitre band" });
    txt(s, "MITRE ATT&CK for ICS [8]", { x: 0.85, y: 5.45, w: 4, h: 0.35, fontSize: 12, bold: true, color: C.accent4, charSpacing: 1 });
    const tech = [["T0873", "Project File Infection"], ["T0889", "Modify Program"], ["T0843", "Program Download"], ["T0809", "Data Destruction"], ["T0872", "Indicator Removal"], ["T0881", "Service Stop"]];
    tech.forEach((t, i) => {
      const x = 0.85 + i * 1.98;
      s.addShape(S.ROUNDED_RECTANGLE, { x, y: 5.88, w: 1.86, h: 0.6, rectRadius: 0.08, fill: { color: C.background1 }, line: { color: H.LINE, width: 0.75 }, objectName: "technique chip" });
      txt(s, [{ text: t[0], options: { bold: true, color: C.accent2, breakLine: true } }, { text: t[1], options: { fontSize: 10, color: C.text2 } }], { x, y: 5.9, w: 1.86, h: 0.56, fontSize: 12, align: "center", valign: "middle" });
    });
    s.addNotes(`Motivation (about 1.5 minutes).
This is not a theoretical threat.
Stuxnet in 2010 is the classic example: it infected Step 7 project files and the engineering software itself so that malicious code was injected into the PLCs controlling uranium centrifuges, and it hid the change from operators.
In Ukraine in 2015 attackers who reached the control environment operated breakers and caused outages.
TRITON in 2017 went through an engineering workstation to reprogram a Triconex safety instrumented system, the last line of defence in a plant.
INCONTROLLER in 2022 was a toolkit built to target several PLC families at once.
MITRE ATT&CK for ICS gives these behaviours names: Project File Infection T0873, Modify Program T0889 and Program Download T0843 are what we detect directly. Data Destruction T0809 corresponds to deleted files, and Indicator Removal T0872 and Service Stop T0881 are attacks on the monitor itself, which our signed log and heartbeat address.
The common thread is that a change to engineering files comes before the physical impact. That window is where workstation-side integrity monitoring adds value.`);
  }

  // ---------------- 7. Aim & objectives
  section("Aim & Objectives");
  {
    const s = newSlide("HEX_CONTENT", 3, "Aim & objectives", "Aim and seven objectives");
    s.addShape(S.ROUNDED_RECTANGLE, { x: 0.6, y: 1.6, w: 12.13, h: 1.05, rectRadius: 0.1, fill: { color: C.text1 }, line: { color: C.text1, width: 0 }, objectName: "aim banner" });
    await hexBadge(s, 0.85, 1.75, 0.86, C.accent1, { icon: "FaBullseye", iconColor: H.NAVY });
    txt(s, [{ text: "AIM  ", options: { bold: true, color: C.accent1 } }, { text: "Design, implement and evaluate a FIM watchdog that detects unauthorised modifications to PLC files on an engineering workstation, raises severity-ranked alerts, and protects its own reference data and evidence against tampering.", options: { color: C.background1 } }],
      { x: 1.95, y: 1.65, w: 10.6, h: 0.95, fontSize: 14, valign: "middle" });
    const obj = [
      ["Mock engineering directory with realistic PLC project files", "FaFolderOpen"],
      ["SHA-256 fingerprint of every file in a baseline manifest", "FaFingerprint"],
      ["HMAC-SHA256-signed manifest; fail closed when trust is lost", "FaKey"],
      ["Detect modify / add / delete offline and in real time (watchdog)", "FaEye"],
      ["Severity classification + tamper-evident JSON alerts for a SIEM", "FaBell"],
      ["Approved re-baseline workflow: ticket, approver, history, compare", "FaCodeBranch"],
      ["Verify: tamper offline, confirm CRITICAL alerts; test & benchmark", "FaFlask"],
    ];
    for (let i = 0; i < obj.length; i++) {
      const col = i < 4 ? 0 : 1, row = i < 4 ? i : i - 4;
      const x = 0.6 + col * 6.17, y = 2.95 + row * 0.95;
      await hexBadge(s, x, y, 0.82, col ? C.accent4 : C.text2, { text: "O" + (i + 1), fontSize: 14 });
      txt(s, obj[i][0], { x: x + 1.0, y: y, w: 4.95, h: 0.71, fontSize: 14, valign: "middle" });
    }
    card(s, 6.77, 5.85, 5.96, 0.85, { fill: C.background2, line: C.background2, noShadow: true, name: "status note" });
    txt(s, [{ text: "All seven objectives were met ", options: { bold: true, color: C.accent3 } }, { text: "— evidence on slides 20–26.", options: { color: C.text2 } }], { x: 7.0, y: 5.85, w: 5.6, h: 0.85, fontSize: 14, valign: "middle" });
    s.addNotes(`Aim and objectives (about 1.5 minutes).
Our aim: design, implement and evaluate a file integrity monitoring watchdog that detects unauthorised modifications to PLC files on an engineering workstation, ranks alerts by severity, and protects its own reference data and evidence.
Seven objectives:
O1: a realistic mock engineering directory. O2: compute SHA-256 for every file and store it in a baseline manifest. O3: sign that manifest with HMAC-SHA256 and fail closed, meaning we refuse to say clean when we cannot trust the baseline. O4: detect modifications, additions and deletions both offline and in real time with the Python watchdog library. O5: classify severity, with CRITICAL for PLC logic, and write structured tamper-evident JSON alerts for a SIEM. O6: an approved change workflow, because engineers do legitimately change projects. O7: prove it by modifying files offline, confirming critical alerts, and then testing and benchmarking.
O1 to O4 are the four steps in the original assignment. O5 to O7 are what turn it from a script into a defensible security control. All seven were met, and we will show the evidence for each.`);
  }

  // ---------------- 8. Literature
  section("Literature Review");
  {
    const s = newSlide("HEX_CONTENT", 4, "Literature review", "What the literature and standards tell us");
    const lit = [
      ["FaUserSecret", C.accent2, "Threats to PLC logic", "ICS security relies on isolation and trust in the engineering tool chain [9]; malicious logic can be tiny and hard to spot — “ladder logic bombs” [10]."],
      ["FaFingerprint", C.accent4, "Hashing & MACs", "SHA-256 (FIPS 180-4) is collision-resistant [11], [26]. A hash list alone can be rewritten — HMAC with a secret key makes it authentic [12], [13]."],
      ["FaMagnifyingGlass", C.text2, "Host FIM tools", "Tripwire defined the signature-database model [14]; AIDE [15] and Wazuh FIM [16] follow it. General-purpose: no notion of PLC criticality."],
      ["FaIndustry", C.accent1, "OT change management", "Vendor suites (e.g. FactoryTalk AssetCentre) version and compare projects [21] — powerful, but commercial and vendor-specific."],
      ["FaLink", C.accent5, "Tamper-evident logging", "Authenticate each log entry and chain it to the previous one [17]; forward-secure variants [18]; log management guidance in SP 800-92 [19]."],
      ["FaScaleBalanced", C.accent6, "Standards", "NIST SP 800-82r3: integrity checks + change management [1]; IEC 62443-3-3 SR 3.4 [20]; MITRE ATT&CK for ICS vocabulary [8]."],
    ];
    for (let i = 0; i < lit.length; i++) {
      const col = i % 3, row = Math.floor(i / 3);
      const x = 0.6 + col * 4.11, y = 1.65 + row * 2.6;
      card(s, x, y, 3.91, 2.4, { accent: lit[i][1], name: "literature card" });
      await hexBadge(s, x + 0.22, y + 0.28, 0.74, lit[i][1], { icon: lit[i][0], iconColor: lit[i][1] === C.accent1 ? H.NAVY : "FFFFFF", iconScale: 0.44 });
      txt(s, lit[i][2], { x: x + 1.1, y: y + 0.28, w: 2.7, h: 0.64, fontSize: 15, bold: true, valign: "middle" });
      txt(s, lit[i][3], { x: x + 0.22, y: y + 1.05, w: 3.5, h: 1.3, fontSize: 11.5, color: C.text2 });
    }
    s.addNotes(`Literature review (about 2 minutes).
Six strands of related work.
Threats: McLaughlin and colleagues show that ICS security historically relies on network isolation and trusting the engineering tools. Govil and colleagues showed "ladder logic bombs": malicious logic that is small and hard to spot by reading the code. So detection must not depend on a human noticing the change.
Cryptography: SHA-256 from FIPS 180-4 gives a fingerprint where one changed byte gives a completely different digest. But a list of hashes can simply be recomputed by the attacker, so we need HMAC, RFC 2104 and FIPS 198-1, which needs a secret key to produce a valid tag.
Host FIM: Tripwire by Kim and Spafford in 1994 introduced the model we follow: a database of signatures, then compare. AIDE and Wazuh are modern open-source versions. They are good but generic.
OT change management: vendor products like Rockwell FactoryTalk AssetCentre do project versioning and compare, but they are commercial and vendor-specific.
Secure logging: Schneier and Kelsey proposed authenticating every log entry and chaining it to the previous one. We use the same idea for our alert log.
Standards: NIST SP 800-82, IEC 62443-3-3 SR 3.4 and MITRE ATT&CK for ICS frame the requirements and the vocabulary.`);
  }

  // ---------------- 9. Comparison & gap
  {
    const s = newSlide("HEX_CONTENT", 4, "Literature review", "Comparison and research gap");
    const Y = "✔", N = "✘";
    const hdr = ["Capability", "Tripwire / AIDE", "Wazuh FIM", "Vendor OT suite", "This project"];
    const rows = [
      ["Real-time detection", N + " scheduled", "Optional", "Varies", Y + " events + 30 s reconcile"],
      ["PLC-aware severity", N, "Manual rules", Y + " own formats", Y + " IEC 61131-3, Rockwell, Siemens, CODESYS"],
      ["Authenticated baseline", "Signed DB", "Server DB", "Product DB", Y + " HMAC-SHA256, fail closed"],
      ["Tamper-evident alert log", N, "Pipeline", "Audit trail", Y + " per-record HMAC + chain"],
      ["Approved change workflow", "Manual", N, Y, Y + " ticket, approver, history, diff"],
      ["Semantic change context", N, "Text diff", "Logic compare", Y + " ST tokens / JSON fields"],
      ["Cost / openness", "Open", "Open", "Commercial", "Open, 1 dependency"],
    ];
    const head = hdr.map((t, i) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: i === 4 ? C.accent1 : C.text1 }, ...(i === 4 ? { color: C.text1 } : {}) } }));
    const body = rows.map((r, ri) => r.map((t, ci) => ({
      text: t, options: {
        bold: ci === 0 || ci === 4, fill: { color: ci === 4 ? "FFF6DB" : ri % 2 ? C.background1 : C.background2 },
        color: t.startsWith(N) ? C.accent2 : t.startsWith(Y) ? (ci === 4 ? C.text1 : C.accent3) : C.text1,
      },
    })));
    s.addTable([head, ...body], { x: 0.6, y: 1.6, w: 12.13, colW: [2.45, 1.85, 1.6, 1.85, 4.38], fontSize: 12, rowH: 0.42, valign: "middle", border: { type: "solid", pt: 0.75, color: H.LINE }, margin: [3, 6, 3, 6], objectName: "comparison table" });
    s.addShape(S.ROUNDED_RECTANGLE, { x: 0.6, y: 5.3, w: 12.13, h: 1.4, rectRadius: 0.1, fill: { color: C.text1 }, line: { color: C.text1, width: 0 }, objectName: "gap banner" });
    await hexBadge(s, 0.85, 5.5, 1.1, C.accent1, { icon: "FaBullseye", iconColor: H.NAVY });
    txt(s, [{ text: "RESEARCH GAP  ", options: { bold: true, color: C.accent1, breakLine: true } },
      { text: "No lightweight, open tool combines OT-aware severity, real-time + offline detection, a fail-closed authenticated baseline with approvals, and tamper-evident SIEM-ready evidence — small enough to study, audit and deploy in a lab or small plant.", options: { color: C.background1 } }],
      { x: 2.2, y: 5.38, w: 10.35, h: 1.25, fontSize: 13.5, valign: "middle" });
    s.addNotes(`Comparison and research gap (about 1.5 minutes).
This table compares our project with the three families of existing solutions, using the same rows as Table 2.1 in the report.
Tripwire and AIDE run scheduled scans, so there is a gap between runs, and they have no idea which files are PLC logic. Wazuh can do real-time monitoring but severity for PLC files would be manual rules, and the integrity of the evidence depends on the log pipeline. Vendor OT suites have the domain knowledge but are commercial and vendor-specific.
Our project, in the highlighted column, combines all rows: real-time native events backed by a 30-second reconciliation, built-in severity for IEC 61131-3, Rockwell, Siemens and CODESYS file types, an HMAC-signed fail-closed baseline, a per-record HMAC chain on the alert log, an approval workflow with history and compare, change context for Structured Text and JSON, and it is open source with only one third-party dependency.
So the gap we fill is not a new algorithm. It is the combination of these properties in something small enough to read, audit and deploy.`);
  }

  // ---------------- 10. Functional requirements
  section("System Requirements");
  {
    const s = newSlide("HEX_CONTENT", 5, "System requirements", "Functional requirements (15)");
    const groups = [
      ["FaFingerprint", C.text2, "Hash & baseline", [["FR-01", "SHA-256 of every file, 64 KiB streaming"], ["FR-02", "Manifest: path, digest, size, mtime, ID"], ["FR-03", "HMAC-SHA256 signature; refuse unauthenticated"]]],
      ["FaEye", C.accent4, "Detection", [["FR-04", "Offline verify, exit codes 0 / 1 / 2"], ["FR-05", "Real-time watch on native FS events"], ["FR-06", "Startup audit + periodic reconcile"], ["FR-07", "Severity: logic CRITICAL, config HIGH …"]]],
      ["FaFileShield", C.accent5, "Evidence", [["FR-08", "Structured JSON alert per line"], ["FR-09", "Per-record HMAC chain + verify-log"], ["FR-13", "Heartbeat so a SIEM sees a dead monitor"]]],
      ["FaCodeBranch", C.accent6, "Change management", [["FR-10", "Rebaseline needs ticket + approver"], ["FR-11", "Compare two signed baselines"], ["FR-15", "Check external evidence digests"]]],
      ["FaGears", C.accent3, "Robustness & demo", [["FR-12", "Ignore temp files, de-duplicate events"], ["FR-14", "Reversible attack simulation"]]],
    ];
    const pos = [[0.6, 1.6], [4.71, 1.6], [8.82, 1.6], [0.6, 4.3], [4.71, 4.3]];
    for (let i = 0; i < groups.length; i++) {
      const [x, y] = pos[i], h = i === 1 ? 2.5 : 2.4;
      card(s, x, y, 3.91, h, { name: "FR group" });
      await hexBadge(s, x + 0.2, y + 0.2, 0.62, groups[i][1], { icon: groups[i][0], iconScale: 0.44 });
      txt(s, groups[i][2], { x: x + 0.95, y: y + 0.2, w: 2.8, h: 0.54, fontSize: 15, bold: true, valign: "middle" });
      txt(s, groups[i][3].map((r, k) => [{ text: r[0] + "  ", options: { bold: true, color: C.accent4 } }, { text: r[1], options: { breakLine: k < groups[i][3].length - 1 } }]).flat(),
        { x: x + 0.2, y: y + 0.9, w: 3.55, h: h - 1.0, fontSize: 11.5, paraSpaceAfter: 5 });
    }
    card(s, 8.82, 4.3, 3.91, 2.4, { fill: C.text1, line: C.text1, name: "priority card" });
    txt(s, "MoSCoW priority", { x: 9.05, y: 4.45, w: 3.5, h: 0.4, fontSize: 13, bold: true, color: C.accent1 });
    const pr = [["9", "Must"], ["5", "Should"], ["1", "Could"]];
    pr.forEach((p, k) => {
      txt(s, p[0], { x: 9.05 + k * 1.2, y: 4.95, w: 1.1, h: 0.9, fontSize: 40, bold: true, color: C.background1, align: "center" });
      txt(s, p[1], { x: 9.05 + k * 1.2, y: 5.85, w: 1.1, h: 0.35, fontSize: 12, color: "C9D4DE", align: "center" });
    });
    txt(s, "All 15 verified — see traceability (report §6.7)", { x: 9.05, y: 6.25, w: 3.5, h: 0.35, fontSize: 10.5, color: C.accent3 });
    s.addNotes(`Functional requirements (about 1.5 minutes).
We specified 15 functional requirements, grouped here by theme; the full table with wording and priority is Table 3.2 in the report.
Hash and baseline: hash every file with SHA-256 in 64 KiB chunks, store path, digest, size and modification time with a unique baseline ID, and sign it with HMAC; refuse to compare against an unsigned or invalid manifest.
Detection: offline verify with exit codes 0 clean, 1 warnings, 2 critical, so scripts and schedulers can act on it; real-time watch using native file-system events; a startup audit to catch changes made while the monitor was off and a periodic reconciliation; and the severity rules.
Evidence: one JSON alert per line, each record authenticated and chained, plus a heartbeat so a SIEM can notice when the monitor is killed.
Change management: re-baselining needs a ticket and an approver, we can compare two signed versions, and check digests collected externally.
Robustness: ignore temporary files and duplicate events, and a reversible attack simulation for the demo.
Using MoSCoW, 9 are Must, 5 Should and 1 Could. All 15 were verified; the traceability matrix in section 6.7 maps each to a test or screenshot.`);
  }

  // ---------------- 11. Non-functional
  {
    const s = newSlide("HEX_CONTENT", 5, "System requirements", "Non-functional requirements — target vs. measured");
    const nfr = [
      ["FaLock", "Security", "Fail closed on bad key, manifest, root or scan error", "Met · TC-09/12/13/19/20", C.accent3],
      ["FaGaugeHigh", "Performance", "Real-time ≈2 s; 1,000 files < 2 s", "1.53 s median · 0.72 s", C.accent1],
      ["FaHeartPulse", "Resources", "Idle CPU < 5 % of one core", "0.78 % (native)", C.accent3],
      ["FaCircleCheck", "Reliability", "0 false alerts on benign ops", "0 / 5 per backend", C.accent3],
      ["FaTerminal", "Usability", "One CLI, colour output, 1 dependency", "7 commands · watchdog only", C.accent4],
      ["FaWindows", "Portability", "Python 3.10+, Windows & Linux", "Win 11 + friend's Linux run", C.accent4],
      ["FaPlug", "Interoperability", "JSON lines for Splunk / Elastic / Wazuh", "Partially — no live SIEM", C.accent1],
      ["FaGears", "Maintainability", "Modular code, regression tests", "36 automated tests", C.accent3],
    ];
    for (let i = 0; i < nfr.length; i++) {
      const col = i % 4, row = Math.floor(i / 4);
      const x = 0.6 + col * 3.07, y = 1.6 + row * 2.62;
      card(s, x, y, 2.91, 2.45, { name: "NFR card" });
      await hexBadge(s, x + 0.2, y + 0.2, 0.62, C.text2, { icon: nfr[i][0], iconScale: 0.44 });
      txt(s, [{ text: `NFR-0${i + 1}`, options: { fontSize: 10, bold: true, color: C.accent4, breakLine: true } }, { text: nfr[i][1], options: { fontSize: 15, bold: true } }], { x: x + 0.95, y: y + 0.18, w: 1.9, h: 0.62, valign: "middle" });
      txt(s, nfr[i][2], { x: x + 0.2, y: y + 0.95, w: 2.55, h: 0.75, fontSize: 11.5, color: C.text2 });
      s.addShape(S.ROUNDED_RECTANGLE, { x: x + 0.2, y: y + 1.78, w: 2.51, h: 0.48, rectRadius: 0.08, fill: { color: nfr[i][4] }, line: { color: nfr[i][4], width: 0 }, objectName: "measured pill" });
      txt(s, nfr[i][3], { x: x + 0.2, y: y + 1.78, w: 2.51, h: 0.48, fontSize: 11, bold: true, align: "center", valign: "middle", color: nfr[i][4] === C.accent1 ? C.text1 : C.background1 });
    }
    s.addNotes(`Non-functional requirements (about 1.5 minutes).
Eight quality requirements, each with a measurable target. The coloured bar at the bottom of each card is what we actually measured.
Security: fail closed. Missing key, invalid key, tampered or malformed manifest, wrong root folder or a scan error must give a CRITICAL alert and never "clean". Verified by several tests.
Performance: we targeted detection within about 2 seconds on Windows and auditing 1,000 files in under 2 seconds. We measured a 1.53-second median for real-time detection and 0.72 seconds for 1,000 files.
Resources: idle CPU below 5 percent of one core; we measured 0.78 percent with the native backend.
Reliability: zero false alerts on benign operations such as touching a file or creating temp files: 0 out of 5 for each backend.
Usability: one CLI with seven commands and only one third-party library. Portability: tested on Windows 11 here and on Linux by our teammate.
Interoperability is honestly marked partial: the output is SIEM-ready JSON and we wrote Splunk configuration, but we did not have a live Splunk server to test against.
Maintainability: modular code and 36 automated tests.`);
  }

  // ---------------- 12. Use cases
  section("System Analysis & Design");
  {
    const s = newSlide("HEX_CONTENT", 6, "System analysis", "Actors and use cases");
    fitImage(s, "diag_usecase.png", 0.6, 1.55, 7.6, 5.2, { alt: "Use-case diagram" });
    const uc = [
      ["UC-1", "Create baseline", "Engineer hashes a known-good tree → signed manifest"],
      ["UC-2", "Verify integrity", "Authenticate → scan → compare → exit 0 / 1 / 2"],
      ["UC-3", "Monitor in real time", "Subscribe → startup audit → events, reconcile, heartbeat"],
      ["UC-4", "Approve change", "Ticket + approver → archive old → new ID with parent"],
      ["UC-5", "Verify evidence", "verify-log recomputes every record HMAC and the chain"],
    ];
    uc.forEach((u, i) => {
      const y = 1.6 + i * 1.03;
      card(s, 8.5, y, 4.23, 0.9, { name: "use case card" });
      txt(s, u[0], { x: 8.65, y: y + 0.1, w: 0.75, h: 0.7, fontSize: 12, bold: true, color: C.accent1, valign: "middle" });
      txt(s, [{ text: u[1], options: { bold: true, breakLine: true } }, { text: u[2], options: { fontSize: 10.5, color: C.text2 } }], { x: 9.4, y: y + 0.08, w: 3.25, h: 0.76, fontSize: 13, valign: "middle" });
    });
    s.addNotes(`Use cases (about 1.5 minutes).
On the left is the use-case diagram. We have three legitimate actors: the OT engineer, the change approver and the SOC analyst; and we model the attacker as an actor too, whose use cases, shown in red, must be detected by the system.
UC-1 Create baseline: the engineer runs baseline on a known-good project; the key is created if it does not exist, every file is hashed, and the manifest is signed and written atomically.
UC-2 Verify: authenticate the manifest first, then scan and compare, and return exit code 0, 1 or 2.
UC-3 Monitor: the important detail is the order: subscribe to file events first, then do the startup audit, so nothing that happens during the audit is missed.
UC-4 Approve change: the approver provides a ticket and their name; the old manifest goes to history and the new one records its parent ID, so there is a chain of approved versions.
UC-5 Verify evidence: verify-log recomputes every record's HMAC and checks the sequence so the analyst knows the log has not been edited.`);
  }

  // ---------------- 13. Threat model
  {
    const s = newSlide("HEX_CONTENT", 6, "System analysis", "Threat model: every attack mapped to a detection");
    fitImage(s, "diag_threats.png", 0.6, 1.55, 8.2, 5.25, { alt: "Threat to control mapping" });
    card(s, 9.05, 1.6, 3.68, 2.6, { accent: C.accent2, name: "adversary can" });
    txt(s, "The adversary CAN", { x: 9.25, y: 1.78, w: 3.3, h: 0.35, fontSize: 14, bold: true, color: C.accent2 });
    txt(s, [
      { text: "read & write PLC project files", options: { bullet: true, breakLine: true } },
      { text: "edit the local manifest and log", options: { bullet: true, breakLine: true } },
      { text: "replay an older signed baseline", options: { bullet: true, breakLine: true } },
      { text: "stop the monitoring process", options: { bullet: true } },
    ], { x: 9.25, y: 2.2, w: 3.35, h: 1.9, fontSize: 12, paraSpaceAfter: 4 });
    card(s, 9.05, 4.4, 3.68, 2.35, { accent: C.accent3, name: "adversary cannot" });
    txt(s, "The adversary CANNOT", { x: 9.25, y: 4.58, w: 3.3, h: 0.35, fontSize: 14, bold: true, color: C.accent3 });
    txt(s, [
      { text: "read the HMAC key (OS ACLs; TPM/HSM in production)", options: { bullet: true, breakLine: true } },
      { text: "replace the monitoring code with admin rights", options: { bullet: true } },
    ], { x: 9.25, y: 5.0, w: 3.35, h: 1.6, fontSize: 12, paraSpaceAfter: 4 });
    s.addNotes(`Threat model (about 1.5 minutes).
A security tool is only meaningful against a stated adversary. Ours can read and write the PLC files with normal user rights, can edit our manifest and our log files, can replay an older but validly signed baseline, and can stop our process.
They cannot read the HMAC key, which is protected by operating-system permissions and in production should be in a TPM or HSM, and they do not have full administrator control to replace our code. If they did, no host-based tool could be trusted; that is a limitation we state openly.
The diagram maps each attack to a control: modifying, adding or deleting files is caught by hashing and comparison; editing the manifest is caught by the HMAC; editing or deleting log lines is caught by the per-record HMAC and the sequence chain; replaying an old baseline is caught by pinning the expected baseline ID; and stopping the monitor is caught by the SIEM noticing missing heartbeats.`);
  }

  // ---------------- 14. Detection logic & severity
  {
    const s = newSlide("HEX_CONTENT", 6, "System design", "Detection logic and severity model");
    fitImage(s, "diag_decision.png", 0.6, 1.5, 7.4, 4.0, { alt: "Detection decision logic" });
    const ev = [
      ["HASH_MISMATCH", "CRITICAL / HIGH", "Content of a baselined file changed"], ["FILE_ADDED", "CRITICAL / WARNING", "Not in baseline (CRITICAL for logic)"],
      ["FILE_DELETED", "CRITICAL", "Baselined file missing"], ["BASELINE_TAMPERED", "CRITICAL", "Manifest HMAC invalid — refuse"],
      ["RESTORED", "INFO", "Back to baseline content"], ["HEARTBEAT", "INFO", "Liveness every 30 s"],
    ];
    const sev = (t) => (t.startsWith("CRITICAL") ? C.accent2 : t === "INFO" ? C.accent3 : C.accent1);
    s.addTable([
      [{ text: "Event", options: { bold: true, color: C.background1, fill: { color: C.text1 } } }, { text: "Severity", options: { bold: true, color: C.background1, fill: { color: C.text1 } } }, { text: "Meaning", options: { bold: true, color: C.background1, fill: { color: C.text1 } } }],
      ...ev.map((e, i) => [{ text: e[0], options: { bold: true, fontFace: "Consolas", fontSize: 10.5, fill: { color: i % 2 ? C.background1 : C.background2 } } }, { text: e[1], options: { bold: true, color: sev(e[1]), fill: { color: i % 2 ? C.background1 : C.background2 } } }, { text: e[2], options: { fill: { color: i % 2 ? C.background1 : C.background2 } } }]),
    ], { x: 8.2, y: 1.55, w: 4.53, colW: [1.7, 1.18, 1.65], fontSize: 10, rowH: 0.5, valign: "middle", border: { type: "solid", pt: 0.5, color: H.LINE }, margin: [2, 4, 2, 4], objectName: "event table" });
    const prin = [["Raw hash is authoritative", "Any byte change alerts; semantic analysis only adds context"], ["Policy can only raise severity", "A signed per-file override can never hide a change"], ["Fail closed", "Untrusted baseline → CRITICAL, never “clean”"]];
    prin.forEach((p, i) => {
      const x = 0.6 + i * 2.5;
      card(s, x, 5.65, 2.38, 1.1, { fill: C.background2, line: C.background2, noShadow: true, name: "principle" });
      txt(s, [{ text: p[0], options: { bold: true, breakLine: true } }, { text: p[1], options: { fontSize: 10, color: C.text2 } }], { x: x + 0.15, y: 5.7, w: 2.1, h: 1.0, fontSize: 12, valign: "middle" });
    });
    txt(s, [{ text: "Change context  ", options: { bold: true, color: C.accent4, breakLine: true } }, { text: "ST files: token hash → st_tokens_unchanged (comments only) vs. st_tokens_changed. JSON: changed field names.", options: { color: C.text2 } }],
      { x: 8.2, y: 5.65, w: 4.53, h: 1.1, fontSize: 11, valign: "middle" });
    s.addNotes(`Detection logic (about 2 minutes).
The flowchart is the heart of the comparator. For each path we ask: is it in the baseline? If not and it exists now, it is FILE_ADDED: CRITICAL if it has a logic extension, otherwise a WARNING. If it is in the baseline but missing now, it is FILE_DELETED, always CRITICAL. If both exist and the hashes differ, it is HASH_MISMATCH: CRITICAL for logic, HIGH for anything else. Equal hashes mean no alert.
Three design principles sit under this. First, the raw hash is authoritative: any byte change gives an alert. The extra analysis, tokens for Structured Text and field names for JSON, only adds context; it can never suppress an alert. For example, if only comments changed in an ST file, the alert still fires but says st_tokens_unchanged, which tells the analyst it is probably harmless. Second, a signed policy can raise a file's severity but never lower it. Third, fail closed: if the manifest's HMAC is wrong we raise BASELINE_TAMPERED and refuse to compare at all.
On the right are the main events. RESTORED is useful during an incident: it tells you the file went back to its approved content.`);
  }

  // ---------------- 15. Architecture
  section("Architecture & Diagrams");
  {
    const s = newSlide("HEX_CONTENT", 7, "Architecture", "System architecture");
    fitImage(s, "diag_architecture.png", 0.6, 1.5, 9.1, 5.3, { alt: "System architecture" });
    const comps = [
      ["FaEye", "Event Monitor", "watchdog → ReadDirectoryChangesW on Windows [22], [23]"],
      ["FaRotate", "Reconciler", "startup audit, 30 s full scan, overflow recovery"],
      ["FaFingerprint", "Hasher + Comparator", "stable SHA-256, decision logic, severity"],
      ["FaKey", "Baseline Manager", "HMAC sign / verify, approvals, history"],
      ["FaFileShield", "Alert Sink", "colour console + signed JSONL → SIEM"],
    ];
    for (let i = 0; i < comps.length; i++) {
      const y = 1.55 + i * 1.04;
      await hexBadge(s, 9.95, y + 0.05, 0.7, i % 2 ? C.accent4 : C.text2, { icon: comps[i][0], iconScale: 0.44 });
      txt(s, [{ text: comps[i][1], options: { bold: true, breakLine: true } }, { text: comps[i][2], options: { fontSize: 10.5, color: C.text2 } }], { x: 10.8, y, w: 1.95, h: 0.9, fontSize: 13, valign: "middle" });
    }
    s.addNotes(`Architecture (about 2 minutes).
On the left of the diagram is the monitored root on the engineering workstation, holding the PLC projects. The FIM watchdog has five components.
The Event Monitor uses the watchdog library; on Windows that library uses the ReadDirectoryChangesW API, so the operating system tells us when something changes instead of us polling.
The Reconciler does the startup audit and a full scan every 30 seconds, which covers any event the operating system might drop or overflow.
The Hasher and Comparator compute a stable SHA-256 and apply the decision logic and severity we just saw.
The Baseline Manager signs and verifies the manifest with HMAC, handles approvals and keeps the history.
The Alert Sink writes coloured console output for the operator and a signed JSON-lines log that a Splunk Universal Forwarder can ship to the SOC.
Critically, the security state, meaning the key, the manifest, the history and the logs, is kept outside the monitored folder, so our own writes never trigger our own alerts and the attacker who can write the project folder does not automatically get our key.`);
  }

  // ---------------- 16. Watch flow + lifecycle
  {
    const s = newSlide("HEX_CONTENT", 7, "Diagrams", "Real-time process and baseline lifecycle");
    fitImage(s, "diag_watch_flow.png", 0.6, 1.5, 4.6, 5.3, { alt: "Watch-mode flow" });
    fitImage(s, "diag_lifecycle.png", 5.5, 1.55, 7.23, 2.2, { alt: "Baseline lifecycle" });
    const pts = [
      ["Subscribe before audit", "closes the race where a change during the startup audit would be missed", "FaLink"],
      ["0.5 s debounce", "editors fire several events per save; we hash once after they settle", "FaHourglassHalf"],
      ["30 s reconcile + heartbeat", "catches dropped events; heartbeat proves the monitor is alive", "FaHeartPulse"],
      ["Approved rebaseline only", "ticket + approver; old manifest archived; parent_id chain", "FaUserShield"],
    ];
    for (let i = 0; i < pts.length; i++) {
      const col = i % 2, row = Math.floor(i / 2);
      const x = 5.5 + col * 3.67, y = 4.0 + row * 1.42;
      card(s, x, y, 3.56, 1.3, { name: "flow point" });
      await hexBadge(s, x + 0.15, y + 0.2, 0.62, C.accent1, { icon: pts[i][2], iconColor: H.NAVY, iconScale: 0.44 });
      txt(s, [{ text: pts[i][0], options: { bold: true, breakLine: true } }, { text: pts[i][1], options: { fontSize: 10.5, color: C.text2 } }], { x: x + 0.9, y: y + 0.1, w: 2.55, h: 1.1, fontSize: 13, valign: "middle" });
    }
    s.addNotes(`Watch process and lifecycle (about 2 minutes).
Left: the watch flow. First we load and authenticate the baseline; if that fails we stop with a CRITICAL. Then we subscribe the observer before running the startup audit. That order matters: if we audited first and subscribed afterwards, a change made in between would be missed. The audit detects anything changed while the monitor was switched off.
The main loop does three things: it processes file events after a 0.5-second debounce, because an editor saving a file often fires several events and we only want to hash once the file is stable; it reconciles with a full scan every 30 seconds; and it emits a heartbeat every 30 seconds so the SIEM can detect a dead monitor. If the manifest itself changes while we are running, we raise BASELINE_CHANGED.
Top right: the baseline lifecycle. Baseline is created once. After that, the only way to change it is rebaseline with a ticket and an approver, and only if the current baseline still verifies. The old one is archived in history, and the new one records parent_id, so we get an auditable chain of approved versions that compare can diff.`);
  }

  // ---------------- 17. Security design
  {
    const s = newSlide("HEX_CONTENT", 7, "Security design", "Defending the defender");
    const cards4 = [
      ["FaKey", C.text2, "Authenticated baseline", "HMAC-SHA256 over the canonical manifest with a 256-bit key; constant-time compare_digest."],
      ["FaLock", C.accent2, "Fail closed + schema", "Bad key, bad HMAC, bad schema or wrong root_path → CRITICAL, no comparison."],
      ["FaRotate", C.accent6, "Rollback pin", "--expected-baseline-id rejects a replayed older (validly signed) manifest."],
      ["FaFileShield", C.accent5, "Safe reading", "Reject symlinks / reparse points; size + mtime + inode stable before and after hashing; retry locks."],
    ];
    for (let i = 0; i < 4; i++) {
      const x = 0.6 + i * 3.07;
      card(s, x, 1.6, 2.91, 2.55, { accent: cards4[i][1], name: "security card" });
      await hexBadge(s, x + 0.2, 1.85, 0.7, cards4[i][1], { icon: cards4[i][0], iconScale: 0.44 });
      txt(s, cards4[i][2], { x: x + 1.0, y: 1.85, w: 1.85, h: 0.62, fontSize: 13.5, bold: true, valign: "middle" });
      txt(s, cards4[i][3], { x: x + 0.2, y: 2.65, w: 2.55, h: 1.45, fontSize: 11.5, color: C.text2 });
    }
    txt(s, "Tamper-evident alert log", { x: 0.6, y: 4.35, w: 6, h: 0.4, fontSize: 16, bold: true });
    txt(s, "K_log = HMAC(K, “plc-fim/log-auth/v1”)   ·   record_hmac = HMAC(K_log, record incl. session_id, sequence, previous_hmac)", { x: 0.6, y: 4.75, w: 12.13, h: 0.35, fontSize: 11.5, color: C.accent4, fontFace: "Consolas" });
    fitImage(s, "diag_logchain.png", 0.6, 5.15, 12.13, 1.65, { alt: "Signed log chain" });
    s.addNotes(`Security design (about 2 minutes). This is what makes the tool trustworthy rather than just a hash script.
One: the baseline is authenticated with HMAC-SHA256 using a random 256-bit key. We serialise the manifest canonically, with sorted keys and no whitespace, so the same content always gives the same tag, and we compare tags in constant time to avoid timing leaks.
Two: fail closed. If the key is missing or wrong, the HMAC does not match, the schema is invalid, or the manifest was made for a different folder, we raise CRITICAL and refuse to compare. Note that schema validation happens only after authentication, so we never parse attacker-controlled structure as trusted.
Three: rollback. An attacker could copy back an older manifest that is still validly signed, for example from before a security fix. Passing --expected-baseline-id, taken from an independent record such as the SOC inventory, catches that.
Four: safe reading. We refuse symbolic links and Windows reparse points, and we only accept a hash if size, modification time and inode are identical before and after reading, so we never hash a half-written file.
At the bottom: the log. We derive a separate log key from the main key, for domain separation. Every record carries a session ID, a sequence number and the previous record's HMAC, and its own HMAC. Editing, deleting or reordering any line breaks the chain, and verify-log reports it.`);
  }

  // ---------------- 18. Tech stack + stats
  section("Implementation & Technologies");
  {
    const s = newSlide("HEX_CONTENT", 8, "Implementation", "Technologies and code base");
    const tech = [
      ["FaPython", "Python 3.14", "≥ 3.10 supported; implementation language", C.text2],
      ["FaEye", "watchdog 7.1.1", "only third-party dependency; native FS events [22]", C.accent4],
      ["FaFingerprint", "hashlib · hmac · secrets", "SHA-256, HMAC-SHA256, key generation (stdlib)", C.text2],
      ["FaTerminal", "argparse · json · threading", "CLI, JSON lines, debounce timers (stdlib)", C.accent4],
      ["FaFlask", "unittest · tracemalloc", "36 tests and benchmark memory measurement", C.text2],
      ["FaChartLine", "Splunk templates", "props.conf, inputs, dashboard, SPL searches [24]", C.accent4],
      ["FaGithub", "Git / GitHub", "version control and publication", C.text2],
    ];
    for (let i = 0; i < tech.length; i++) {
      const y = 1.6 + i * 0.73;
      await hexBadge(s, 0.6, y, 0.66, tech[i][3], { icon: tech[i][0], iconScale: 0.46 });
      txt(s, [{ text: tech[i][1] + "   ", options: { bold: true } }, { text: tech[i][2], options: { color: C.text2, fontSize: 11.5 } }], { x: 1.45, y, w: 5.6, h: 0.57, fontSize: 14, valign: "middle" });
    }
    const stats = [["702", "lines · fim_watchdog.py", "CLI + core engine"], ["202", "lines · fim_support.py", "validation, ST lexer, log HMAC"], ["36", "automated tests", "7 original + 29 hardening"], ["7", "CLI commands", "baseline → check-evidence"]];
    stats.forEach((st, i) => {
      const col = i % 2, row = Math.floor(i / 2);
      const x = 7.4 + col * 2.7, y = 1.6 + row * 2.6;
      card(s, x, y, 2.55, 2.4, { fill: i % 3 === 0 ? C.text1 : C.text2, line: i % 3 === 0 ? C.text1 : C.text2, name: "stat card" });
      txt(s, st[0], { x, y: y + 0.25, w: 2.55, h: 1.0, fontSize: 54, bold: true, align: "center", color: C.accent1 });
      txt(s, st[1], { x: x + 0.1, y: y + 1.3, w: 2.35, h: 0.4, fontSize: 12.5, bold: true, align: "center", color: C.background1 });
      txt(s, st[2], { x: x + 0.1, y: y + 1.7, w: 2.35, h: 0.5, fontSize: 10.5, align: "center", color: "C9D4DE" });
    });
    s.addNotes(`Technologies (about 1.5 minutes).
We deliberately kept the stack small, because a security tool that is easy to read is easier to trust.
Python 3, tested with 3.14 on Windows; the code supports 3.10 and newer. The only third-party library is watchdog, which wraps the native file-change APIs of each operating system. Everything security-related comes from the standard library: hashlib for SHA-256, hmac for signing, secrets for generating the key. argparse gives us the command-line interface, json the data format, and threading the debounce timers. unittest runs our 36 tests and tracemalloc measures memory in the benchmark. For the SIEM we supply Splunk configuration templates, and the project is on GitHub.
On the right: the core engine is 702 lines, the hardening helpers 202 lines; there are 36 automated tests and 7 CLI commands.
Our teammate's v2 update added the hardening module: manifest version 2, the signed log chain, approvals and history, the change context and the evidence check, plus 29 new tests.`);
  }

  // ---------------- 19. CLI + baseline screenshot
  {
    const s = newSlide("HEX_CONTENT", 8, "Implementation", "One CLI, seven commands, scriptable exit codes");
    const cmds = [
      ["baseline", "enrol known-good tree (never overwrites)", "0 / 2"], ["rebaseline", "--ticket --approver; archive previous", "0 / 2"],
      ["verify", "offline audit [--expected-baseline-id]", "0 · 1 · 2"], ["watch", "real time [--backend native|reconcile]", "0 / 2"],
      ["compare", "diff two signed baselines", "0 / 2"], ["verify-log", "check record HMACs + sequence chain", "0 / 2"], ["check-evidence", "compare external export digests", "0 / 2"],
    ];
    s.addTable([
      ["Command", "Purpose", "Exit"].map((t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text1 } } })),
      ...cmds.map((c, i) => [
        { text: c[0], options: { bold: true, fontFace: "Consolas", color: C.accent4, fill: { color: i % 2 ? C.background1 : C.background2 } } },
        { text: c[1], options: { fill: { color: i % 2 ? C.background1 : C.background2 } } },
        { text: c[2], options: { align: "center", fill: { color: i % 2 ? C.background1 : C.background2 } } }]),
    ], { x: 0.6, y: 1.6, w: 5.9, colW: [1.6, 3.5, 0.8], fontSize: 11.5, rowH: 0.47, valign: "middle", border: { type: "solid", pt: 0.5, color: H.LINE }, margin: [2, 5, 2, 5], objectName: "cli table" });
    txt(s, "Exit codes: 0 = clean · 1 = non-critical deviations · 2 = critical / trust failure — so schedulers, scripts and CI can act on them.", { x: 0.6, y: 5.55, w: 5.9, h: 0.9, fontSize: 12, color: C.text2 });
    fitImage(s, "shot_01_baseline.png", 6.85, 1.65, 5.85, 2.4, { frame: true, alt: "baseline command output" });
    fitImage(s, "shot_02_verify_clean.png", 6.85, 4.45, 5.85, 1.3, { frame: true, alt: "clean verify output" });
    txt(s, "Real output · Windows 11 · 8 Dec 2026", { x: 6.85, y: 6.2, w: 5.85, h: 0.3, fontSize: 10, italic: true, align: "right", color: C.accent4 });
    s.addNotes(`The CLI (about 1.5 minutes).
Everything is one command, fim_watchdog.py, with seven sub-commands. baseline enrols a known-good project and refuses to overwrite an existing baseline. rebaseline is the only way to replace it and needs a ticket and approver. verify is the offline audit. watch is real-time monitoring, with a native event backend or a pure reconcile backend. compare diffs two signed baselines, verify-log checks the alert log chain, and check-evidence compares digests that were collected from exported files elsewhere.
The exit codes are designed for automation: 0 clean, 1 non-critical deviations, 2 critical or a trust failure. A scheduled task or a CI job can react to exit 2 without parsing text.
On the right are real outputs from our Windows run: the baseline being created, with the file count and the baseline ID, and the first verify returning Integrity OK with exit code 0. All screenshots in this deck are rendered from the captured output in the docs/windows-run folder.`);
  }

  // ---------------- 20. Offline demo
  section("Testing & Evaluation");
  {
    const s = newSlide("HEX_CONTENT", 9, "Functional demo · objective O7", "Offline tampering → critical alerts");
    fitImage(s, "shot_03_tamper.png", 0.6, 1.6, 4.4, 1.3, { frame: true, alt: "demo_tamper output", alignLeft: true });
    fitImage(s, "shot_04_verify_tampered.png", 0.6, 3.15, 8.4, 3.6, { frame: true, alt: "verify after tampering", alignLeft: true });
    txt(s, [{ text: "demo_tamper.py tamper", options: { bold: true, fontFace: "Consolas", breakLine: true } }, { text: "comment in 2 logic files · whitespace in JSON · delete io_map.csv · inject fim_demo.st", options: { color: C.text2, fontSize: 11 } }],
      { x: 5.25, y: 1.6, w: 3.75, h: 1.3, fontSize: 12.5, valign: "middle" });
    const st = [["5 / 5", "changes detected", C.text1], ["4", "CRITICAL", C.accent2], ["1", "HIGH", C.accent1], ["exit 2", "then restore → exit 0", C.accent3]];
    for (let i = 0; i < st.length; i++) {
      const y = 1.6 + i * 1.3;
      await hexBadge(s, 9.35, y, 1.25, st[i][2], { text: st[i][0], fontSize: st[i][0].length > 3 ? 15 : 24, textColor: st[i][2] === C.accent1 ? C.text1 : C.background1 });
      txt(s, st[i][1], { x: 10.75, y, w: 2.0, h: 1.08, fontSize: 14, bold: true, valign: "middle" });
    }
    s.addNotes(`Offline demonstration, which is objective O7 and step 4 of the assignment (about 2 minutes).
With the monitor stopped, we created the baseline and verified it clean. Then demo_tamper.py tamper made five deliberately small changes: it appended a comment to boiler_logic.st and to safety_interlocks.st, added whitespace to controller_config.json, deleted io_map.csv, and injected a new logic file called fim_demo.st.
These changes are intentionally tiny and harmless. That is the point: if we catch a one-character comment, we will certainly catch a changed set-point.
Running verify again detected all five: four CRITICAL (the two modified logic files, the injected logic file and the deleted file) and one HIGH (the JSON configuration). Each alert shows the baseline SHA-256 and the current one, and the command exited with code 2. After demo_tamper.py restore, verify returned Integrity OK with exit code 0 again.
If the doctor asks why the deleted CSV is CRITICAL and not HIGH: deletion is always CRITICAL in our model, because removing an I/O map or config can break the process, and it matches MITRE T0809 Data Destruction.`);
  }

  // ---------------- 21. Real-time
  {
    const s = newSlide("HEX_CONTENT", 9, "Real-time detection", "Real-time watch: alerts as it happens");
    fitImage(s, "shot_07_watch_realtime.png", 0.6, 1.6, 8.6, 4.9, { frame: true, alt: "watch real-time output", alignLeft: true });
    const st = [["10/10", "trials detected (native)", C.text1], ["1.53 s", "median latency", C.accent1], ["0/5", "false alerts on benign ops", C.accent3], ["INFO", "RESTORED after restore", C.accent4]];
    for (let i = 0; i < st.length; i++) {
      const y = 1.6 + i * 1.3;
      await hexBadge(s, 9.55, y, 1.25, st[i][2], { text: st[i][0], fontSize: 16, textColor: st[i][2] === C.accent1 ? C.text1 : C.background1 });
      txt(s, st[i][1], { x: 10.95, y, w: 1.8, h: 1.08, fontSize: 13, bold: true, valign: "middle" });
    }
    s.addNotes(`Real-time detection (about 1.5 minutes).
Here we started watch, with a 5-second heartbeat for the demo, and ran the same tamper and restore from a second terminal.
All five deviations appeared in the watch window as they happened, with the same severities as offline. When we restored, each one was reported as INFO RESTORED, including the removal of the injected file, so the analyst can see the incident is over. Heartbeats appear at the configured interval.
In the benchmark, the native backend detected 10 of 10 modifications with a median latency of 1.53 seconds, and produced zero false alerts across five benign operations such as touching a file or creating editor temp files. We will explain on the discussion slide why it is 1.5 seconds and not faster on Windows.`);
  }

  // ---------------- 22. Testing stats
  {
    const s = newSlide("HEX_CONTENT", 9, "Testing", "36 automated tests — 35 pass, 1 skipped, 0 fail");
    s.addChart(pres.charts.DOUGHNUT, [{ name: "Tests", labels: ["Passed", "Skipped"], values: [35, 1] }], {
      x: 0.6, y: 1.55, w: 4.2, h: 4.2, holeSize: 64, chartColors: [H.GREEN, H.AMBER], showLegend: true, legendPos: "b", legendFontSize: 12, legendFontFace: "+mn-lt",
      showValue: true, showPercent: false, dataLabelColor: "FFFFFF", dataLabelFontSize: 14, dataLabelFontFace: "+mn-lt", dataLabelFontBold: true,
      showTitle: false, objectName: "test result doughnut", altText: "35 passed, 1 skipped",
    });
    txt(s, "36", { x: 1.7, y: 2.95, w: 2.0, h: 0.8, fontSize: 40, bold: true, align: "center" });
    txt(s, [{ text: "Ran 36 tests in 12.128s", options: { breakLine: true } }, { text: "OK (skipped=1)", options: { color: C.accent3, bold: true } }], { x: 0.6, y: 5.95, w: 4.2, h: 0.7, fontSize: 13, fontFace: "Consolas", align: "center" });
    const levels = [
      ["FaFlask", "Unit & integration", "temp copies of the mock project; every event type, severity, fail-closed path"],
      ["FaTerminal", "System (CLI end-to-end)", "real commands: baseline, verify, watch, tamper, restore"],
      ["FaUserSecret", "Security (attack the tool)", "edit manifest, edit log, unapproved overwrite, old-baseline replay"],
      ["FaGaugeHigh", "Performance", "100 → 10,000 files, 10 latency trials per backend, CPU & memory"],
    ];
    for (let i = 0; i < levels.length; i++) {
      const y = 1.6 + i * 1.02;
      card(s, 5.2, y, 7.53, 0.9, { name: "test level" });
      await hexBadge(s, 5.35, y + 0.13, 0.72, C.text2, { icon: levels[i][0], iconScale: 0.44 });
      txt(s, [{ text: levels[i][1] + "   ", options: { bold: true } }, { text: levels[i][2], options: { color: C.text2, fontSize: 11.5 } }], { x: 6.25, y, w: 6.35, h: 0.9, fontSize: 14, valign: "middle" });
    }
    card(s, 5.2, 5.75, 7.53, 1.0, { fill: "FFF6DB", line: "FFF6DB", noShadow: true, name: "skip note" });
    txt(s, [{ text: "Skipped: ", options: { bold: true } }, { text: "symlink rejection test — creating a symlink needs admin rights on Windows. Not executed: live Splunk ingestion (no SIEM available).", options: { color: C.text2 } }],
      { x: 5.4, y: 5.75, w: 7.2, h: 1.0, fontSize: 12, valign: "middle" });
    s.addNotes(`Testing (about 2 minutes).
We tested at four levels. Unit and integration tests run on temporary copies of the mock project and cover every event type, every severity rule and every fail-closed path. System tests drive the real CLI end to end. Security tests attack the tool itself: editing the manifest, editing the log, trying to overwrite the baseline without approval, and replaying an older signed baseline. Performance tests measure scalability, latency, false alerts, CPU and memory.
The automated suite has 36 tests: the 7 original v1 tests and 29 hardening tests added in v2. On Windows 11, 35 passed, 1 was skipped, 0 failed, in about 12 seconds.
The one skipped test creates a symbolic link to check that we reject it, and Windows only allows creating symlinks as administrator. The rejection code itself is implemented. Our teammate's Linux run covers it.
We are also honest about one thing we could not execute: live ingestion into Splunk, because we had no SIEM server. The report's validation matrix, Table 6.2, lists 28 scenarios with the evidence and result for each.`);
  }

  // ---------------- 23. Security tests
  {
    const s = newSlide("HEX_CONTENT", 9, "Security tests", "Attacking the watchdog itself");
    const shots = [
      ["shot_10_manifest_tampered.png", "Edit the manifest → BASELINE_TAMPERED, refuse to compare", C.accent2],
      ["shot_11_log_tampered.png", "Edit one log record → verify-log exits 2", C.accent2],
      ["shot_12_unapproved_rebaseline.png", "Overwrite without ticket/approver → rejected", C.accent1],
      ["shot_13_rebaseline_compare.png", "Approved change → compare: st_tokens_unchanged", C.accent3],
    ];
    shots.forEach((sh, i) => {
      const col = i % 2, row = Math.floor(i / 2);
      const x = 0.6 + col * 6.17, y = 1.55 + row * 2.68;
      s.addShape(S.HEXAGON, { x, y: y + 0.02, w: 0.36, h: 0.31, fill: { color: sh[2] }, line: { color: sh[2], width: 0 }, objectName: "result hex" });
      txt(s, sh[1], { x: x + 0.48, y, w: 5.5, h: 0.36, fontSize: 13, bold: true, valign: "middle" });
      fitImage(s, sh[0], x + 0.05, y + 0.5, 5.85, 1.95, { frame: true, alt: sh[1], alignLeft: true });
    });
    s.addNotes(`Security tests against the tool (about 2 minutes).
Top left: we edited one hash inside manifest.json by hand. The HMAC no longer matched, so the tool raised BASELINE_TAMPERED as CRITICAL and refused to compare at all, rather than trusting the edited hash.
Top right: we edited a single field in one alert record in the JSONL log. verify-log recomputed the HMACs, flagged that record, and exited with code 2. A note for questions: after one record is altered, later records may also be reported because the chain link to the previous HMAC no longer matches. That is expected; the first reported issue is the tampered record.
Bottom left: trying to run baseline again over an existing baseline, or rebaseline without ticket and approver, is rejected.
Bottom right: an approved change under ticket CHG-2026-014 where we only appended a comment to main_program.st. compare reported exactly one modified file, with change_kind st_tokens_unchanged, which correctly tells the reviewer that only comments or formatting changed, not logic.
We also tested replaying an older signed baseline with --expected-baseline-id, and the external-evidence check, which returned a match for correct digests and a mismatch for altered ones.`);
  }

  // ---------------- 24. Performance (native charts)
  section("Results & Discussion");
  {
    const s = newSlide("HEX_CONTENT", 10, "Results", "Performance on Windows 11");
    s.addChart(pres.charts.BAR, [
      { name: "Baseline (s)", labels: ["100 files", "1,000 files", "10,000 files"], values: [0.083, 0.759, 7.921] },
      { name: "Verify (s)", labels: ["100 files", "1,000 files", "10,000 files"], values: [0.087, 0.717, 6.807] },
    ], {
      x: 0.6, y: 1.55, w: 5.9, h: 4.0, barDir: "col", barGapWidthPct: 60, chartColors: [H.STEEL, H.AMBER],
      showTitle: true, title: "Audit time vs. number of files (median of 3)", titleFontSize: 13, titleColor: H.NAVY, titleFontFace: "+mn-lt",
      showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 10, dataLabelColor: H.NAVY, dataLabelFormatCode: "0.00", dataLabelFontFace: "+mn-lt",
      catAxisLabelColor: H.MUTED, valAxisLabelColor: H.MUTED, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 11, valAxisLabelFontSize: 10,
      valGridLine: { color: "E3E8ED", size: 0.5 }, catGridLine: { style: "none" }, showLegend: true, legendPos: "b", legendFontSize: 11, legendFontFace: "+mn-lt",
      valAxisTitle: "seconds", showValAxisTitle: true, valAxisTitleFontSize: 10, valAxisTitleColor: H.MUTED, objectName: "scalability chart",
    });
    const trials = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"];
    s.addChart(pres.charts.BAR, [
      { name: "Native (watchdog)", labels: trials, values: [1522, 1521, 1563, 1561, 1531, 1526, 1538, 1563, 1537, 124] },
      { name: "Reconcile 0.2 s", labels: trials, values: [166, 226, 196, 185, 130, 262, 223, 192, 134, 124] },
    ], {
      x: 6.83, y: 1.55, w: 5.9, h: 4.0, barDir: "col", barGapWidthPct: 40, chartColors: [H.STEEL, H.CYAN],
      showTitle: true, title: "Detection latency per trial (ms)", titleFontSize: 13, titleColor: H.NAVY, titleFontFace: "+mn-lt",
      catAxisLabelColor: H.MUTED, valAxisLabelColor: H.MUTED, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
      valGridLine: { color: "E3E8ED", size: 0.5 }, catGridLine: { style: "none" }, showLegend: true, legendPos: "b", legendFontSize: 11, legendFontFace: "+mn-lt",
      catAxisTitle: "trial", showCatAxisTitle: true, catAxisTitleFontSize: 10, catAxisTitleColor: H.MUTED, objectName: "latency chart",
    });
    const st = [["≈0.7 ms", "per file — linear scaling"], ["12.3 MiB", "peak Python alloc @ 10k files"], ["1.53 s vs 0.19 s", "median: native vs reconcile"], ["0.78 % vs 2.34 %", "idle CPU of one core"]];
    st.forEach((t, i) => {
      const x = 0.6 + i * 3.07;
      card(s, x, 5.75, 2.91, 1.0, { fill: i < 2 ? C.background2 : C.text1, line: i < 2 ? C.background2 : C.text1, noShadow: true, name: "result stat" });
      txt(s, [{ text: t[0], options: { bold: true, fontSize: 17, color: i < 2 ? C.text1 : C.accent1, breakLine: true } }, { text: t[1], options: { fontSize: 10.5, color: i < 2 ? C.text2 : "C9D4DE" } }], { x: x + 0.15, y: 5.75, w: 2.65, h: 1.0, align: "center", valign: "middle" });
    });
    s.addNotes(`Performance results (about 2 minutes). Both charts are the actual Windows benchmark numbers from benchmarks/windows-results/summary.json.
Left: audit time. Baseline and verify of 100, 1,000 and 10,000 synthetic 1 KiB files, median of three runs. 1,000 files verify in 0.72 seconds and 10,000 in 6.8 seconds. That is roughly 0.7 milliseconds per file including file-system overhead, so it scales linearly. Peak Python memory at 10,000 files was 12.3 MiB. A real PLC project folder has tens to hundreds of files, so a full audit takes well under a second.
Right: detection latency for ten modify trials with each backend. The native backend, in dark blue, is consistently about 1.5 seconds. The reconcile-only backend, which scans every 0.2 seconds, is about 190 milliseconds median, but it uses three times more idle CPU: 2.34 percent versus 0.78 percent. That is the classic trade-off: event-driven is cheaper, polling is faster here. Both detected 10 of 10 with zero false alerts.
Notice trial 10 for native: 124 milliseconds. That is not a mistake; I explain it on the next slide.`);
  }

  // ---------------- 25. Discussion
  {
    const s = newSlide("HEX_CONTENT", 10, "Discussion", "What the results mean — and what they don't");
    card(s, 0.6, 1.6, 6.6, 5.15, { accent: C.accent1, name: "latency finding" });
    await hexBadge(s, 0.85, 1.9, 0.8, C.accent1, { icon: "FaMagnifyingGlass", iconColor: H.NAVY });
    txt(s, "Latency finding: why ≈1.5 s on Windows?", { x: 1.85, y: 1.9, w: 5.2, h: 0.7, fontSize: 16, bold: true, valign: "middle" });
    const seg = [["≈1.0 s", "watchdog 7.x on Windows batches ReadDirectoryChangesW events for its 1-second emitter timeout", H.STEEL], ["+0.5 s", "our debounce, so the editor finishes writing before we hash", H.AMBER]];
    s.addShape(S.RECTANGLE, { x: 0.9, y: 2.85, w: 3.9, h: 0.5, fill: { color: C.accent4 }, line: { color: C.accent4, width: 0 }, objectName: "latency bar 1" });
    s.addShape(S.RECTANGLE, { x: 4.8, y: 2.85, w: 1.95, h: 0.5, fill: { color: C.accent1 }, line: { color: C.accent1, width: 0 }, objectName: "latency bar 2" });
    txt(s, "OS → watchdog ≈1.0 s", { x: 0.9, y: 2.85, w: 3.9, h: 0.5, fontSize: 12, bold: true, color: C.background1, align: "center", valign: "middle" });
    txt(s, "debounce 0.5 s", { x: 4.8, y: 2.85, w: 1.95, h: 0.5, fontSize: 12, bold: true, color: C.text1, align: "center", valign: "middle" });
    txt(s, seg.map((x, i) => [{ text: x[0] + "  ", options: { bold: true } }, { text: x[1], options: { color: C.text2, breakLine: i < seg.length - 1 } }]).flat(), { x: 0.9, y: 3.5, w: 6.1, h: 1.2, fontSize: 12, paraSpaceAfter: 4 });
    txt(s, [{ text: "Trial 10 = 124 ms ", options: { bold: true } }, { text: "— the change happened just before the 30 s periodic reconciliation, which caught it first. Defence in depth working as designed.", options: { color: C.text2 } }], { x: 0.9, y: 4.75, w: 6.1, h: 0.85, fontSize: 12 });
    txt(s, [{ text: "Fix (future work): ", options: { bold: true, color: C.accent3 } }, { text: "Observer(timeout=0.2) + configurable debounce, then re-measure.", options: { color: C.text2 } }], { x: 0.9, y: 5.7, w: 6.1, h: 0.85, fontSize: 12 });
    card(s, 7.45, 1.6, 5.28, 5.15, { accent: C.accent2, name: "limitations" });
    await hexBadge(s, 7.7, 1.9, 0.8, C.accent2, { icon: "FaTriangleExclamation" });
    txt(s, "Limitations (honest)", { x: 8.7, y: 1.9, w: 3.9, h: 0.7, fontSize: 16, bold: true, valign: "middle" });
    txt(s, [
      { text: "Symmetric HMAC key on the same host — an admin-level attacker could steal it.", options: { bullet: true, breakLine: true } },
      { text: "Approver/ticket are free text, not bound to identity.", options: { bullet: true, breakLine: true } },
      { text: "Change + revert faster than detection may only show as RESTORED pair.", options: { bullet: true, breakLine: true } },
      { text: "Vendor binary projects are hashed, not parsed (no rung-level diff).", options: { bullet: true, breakLine: true } },
      { text: "Lab only: mock files, no real PLC, no live SIEM.", options: { bullet: true } },
    ], { x: 7.7, y: 2.8, w: 4.85, h: 3.8, fontSize: 12.5, paraSpaceAfter: 8 });
    s.addNotes(`Discussion (about 2.5 minutes). This is the slide where we show we understand our own results.
The latency finding. The native backend took about 1.5 seconds, which is slower than our 0.5-second debounce would suggest. We instrumented the raw events and found that they arrive about 1 second after the write. The reason is inside watchdog 7.x on Windows: its emitter reads ReadDirectoryChangesW buffers and batches them for a 1-second timeout before handing them to us. 1 second plus our 0.5-second debounce gives about 1.5 seconds. It is still inside our 2-second target. The fix is to construct the observer with a smaller timeout, such as 0.2 seconds, and to make the debounce configurable; we list that as future work and would re-measure.
Trial 10 at 124 milliseconds: the change happened just before the 30-second periodic reconciliation, so the reconciler caught it before the native event arrived. That shows the two detection paths backing each other up.
Limitations, stated honestly: the HMAC key is symmetric and stored on the same host, so an administrator-level attacker could steal it; that is why off-host anchoring and asymmetric signatures are in future work. The approver field is free text, not tied to a real identity. A change that is made and reverted faster than detection would show up only as a detection and restore pair, or not at all if it is faster than the event path. Vendor binary formats are hashed but not parsed. And the evaluation is in a lab with mock files, no real PLC and no live SIEM.`);
  }

  // ---------------- 26. Conclusion (dark)
  section("Conclusion & Future Work");
  {
    const s = newSlide("HEX_DARK", 11, "Conclusion", "Conclusion: every objective met, with evidence");
    const obj = [
      ["O1", "Mock engineering directory", "2 plant areas, ST / L5X / CSV / JSON / XML"],
      ["O2", "SHA-256 baseline manifest", "stable 64 KiB streaming hash, manifest v2"],
      ["O3", "HMAC-signed, fail closed", "BASELINE_TAMPERED on any edit"],
      ["O4", "Offline + real-time detection", "5/5 offline · 10/10 real time · 0 false alerts"],
      ["O5", "Severity + signed JSON alerts", "4 CRITICAL + 1 HIGH · verify-log chain"],
      ["O6", "Approved change workflow", "ticket, approver, history, compare"],
      ["O7", "Verified & evaluated", "35/36 tests pass · 1.53 s median · 0.72 s / 1k files"],
    ];
    for (let i = 0; i < obj.length; i++) {
      const col = i < 4 ? 0 : 1, row = i < 4 ? i : i - 4;
      const x = 0.6 + col * 6.2, y = 1.75 + row * 1.2;
      await hexBadge(s, x, y, 0.9, C.accent1, { text: obj[i][0], fontSize: 15, textColor: C.text1 });
      txt(s, [{ text: obj[i][1] + "  ", options: { bold: true, color: C.background1, breakLine: true } }, { text: obj[i][2], options: { color: "C9D4DE", fontSize: 12 } }], { x: x + 1.1, y: y - 0.04, w: 4.9, h: 0.85, fontSize: 15, valign: "middle" });
      s.addImage({ data: await icon("FaCircleCheck", H.GREEN), x: x + 5.55, y: y + 0.2, w: 0.38, h: 0.38, altText: "met" });
    }
    s.addShape(S.ROUNDED_RECTANGLE, { x: 6.8, y: 5.45, w: 5.93, h: 1.3, rectRadius: 0.1, fill: { color: C.text2 }, line: { color: C.accent1, width: 1.25 }, objectName: "takeaway" });
    txt(s, [{ text: "Take-away  ", options: { bold: true, color: C.accent1, breakLine: true } }, { text: "A small, auditable tool can give an engineering workstation trustworthy, OT-aware integrity monitoring — including protection of its own evidence.", options: { color: C.background1 } }],
      { x: 7.0, y: 5.5, w: 5.6, h: 1.2, fontSize: 13, valign: "middle" });
    s.addNotes(`Conclusion (about 1.5 minutes).
We delivered a working file integrity monitoring watchdog for PLC project files, and every objective is met with evidence.
O1, a realistic mock engineering directory. O2, SHA-256 fingerprints in a baseline manifest. O3, the manifest is HMAC-signed and the tool fails closed: any edit gives BASELINE_TAMPERED. O4, detection offline and in real time: 5 of 5 offline changes, 10 of 10 real-time trials, zero false alerts. O5, severity-ranked, structured, signed JSON alerts: 4 CRITICAL and 1 HIGH in the demo, and the log chain verifies. O6, the approved change workflow with ticket, approver, history and compare. O7, the evaluation: 35 of 36 tests passed with one skipped for privilege reasons, a 1.53-second median real-time latency, and 0.72 seconds to audit 1,000 files.
Our take-away: you do not need an expensive product to get trustworthy, OT-aware integrity monitoring on an engineering workstation, as long as the tool also protects its own evidence.`);
  }

  // ---------------- 27. Future work
  {
    const s = newSlide("HEX_CONTENT", 11, "Future work", "Future work");
    const fw = [
      ["FaBolt", "Lower native latency", "Observer(timeout=0.2), per-site debounce; re-measure"],
      ["FaFileSignature", "Asymmetric signatures", "Ed25519: workstations verify, approval server signs"],
      ["FaServer", "Off-host anchoring", "publish baseline IDs + log checkpoints to WORM / SIEM"],
      ["FaFileCode", "Vendor-aware diffing", "parse L5X/XML: rungs, tags, set-points changed"],
      ["FaMicrochip", "Controller correlation", "compare with PLC program checksums & download logs"],
      ["FaWindows", "Production deployment", "Windows service, NTFS ACLs, live Splunk, event 4663 [25]"],
      ["FaUserShield", "Identity-bound approvals", "integrate with an authenticated MOC system"],
    ];
    for (let i = 0; i < fw.length; i++) {
      const col = i % 4, row = Math.floor(i / 4);
      const x = 0.6 + col * 3.07 + (row === 1 ? 1.535 : 0), y = 1.65 + row * 2.65;
      card(s, x, y, 2.91, 2.45, { name: "future card" });
      await hexBadge(s, x + 0.95, y + 0.22, 1.0, [C.text2, C.accent4, C.accent5, C.accent6][i % 4], { icon: fa[fw[i][0]] ? fw[i][0] : "FaFileShield", iconScale: 0.42 });
      txt(s, fw[i][1], { x: x + 0.15, y: y + 1.17, w: 2.61, h: 0.4, fontSize: 14, bold: true, align: "center" });
      txt(s, fw[i][2], { x: x + 0.2, y: y + 1.58, w: 2.51, h: 0.8, fontSize: 11, align: "center", color: C.text2 });
    }
    s.addNotes(`Future work (about 1.5 minutes).
Seven directions, each tied to a limitation or finding.
Lower native latency: pass a smaller emitter timeout to the watchdog observer and make debounce configurable, then re-measure. Asymmetric signatures with Ed25519: workstations would only hold the public key, so even stealing it would not let an attacker sign a new baseline; the private key would live on an approval server or HSM. Off-host anchoring: periodically publish baseline IDs and log checkpoints to an append-only remote store, so deleting an entire log session is detectable. Vendor-aware diffing: parse L5X and XML exports to show exactly which rungs, tags or set-points changed. Controller-side correlation: compare against program checksums read from the PLC and vendor download logs. Production deployment as a Windows service with NTFS permissions, live Splunk validation, and Windows security event 4663 to attribute a change to a user and process. Finally, tie approvals to a real authenticated change-management system.`);
  }

  // ---------------- 28-29. References
  section("References");
  const refs = [
    "K. Stouffer et al., “Guide to Operational Technology (OT) Security,” NIST SP 800-82 Rev. 3, 2023.",
    "IEC 61131-3:2013, Programmable controllers — Part 3: Programming languages.",
    "N. Falliere, L. O. Murchu, E. Chien, “W32.Stuxnet Dossier,” Symantec, 2011.",
    "R. Langner, “Stuxnet: Dissecting a cyberwarfare weapon,” IEEE Security & Privacy, 9(3), 2011.",
    "B. Johnson et al., “Attackers deploy new ICS attack framework ‘TRITON’…,” FireEye, 2017.",
    "Dragos Inc., “TRISIS Malware: Analysis of Safety System Targeted Malware,” 2017.",
    "R. M. Lee, M. J. Assante, T. Conway, “Analysis of the Cyber Attack on the Ukrainian Power Grid,” E-ISAC/SANS, 2016.",
    "MITRE, “MITRE ATT&CK for Industrial Control Systems,” attack.mitre.org/matrices/ics.",
    "S. McLaughlin et al., “The cybersecurity landscape in industrial control systems,” Proc. IEEE, 2016.",
    "N. Govil, A. Agrawal, N. O. Tippenhauer, “On ladder logic bombs in industrial control systems,” CyberICPS 2017.",
    "NIST, “Secure Hash Standard (SHS),” FIPS PUB 180-4, 2015.",
    "H. Krawczyk, M. Bellare, R. Canetti, “HMAC: Keyed-Hashing for Message Authentication,” RFC 2104, 1997.",
    "NIST, “The Keyed-Hash Message Authentication Code (HMAC),” FIPS PUB 198-1, 2008.",
    "G. H. Kim, E. H. Spafford, “The design and implementation of Tripwire,” ACM CCS ’94, 1994.",
    "AIDE Project, “Advanced Intrusion Detection Environment,” aide.github.io.",
    "Wazuh Inc., “File integrity monitoring,” Wazuh documentation.",
    "B. Schneier, J. Kelsey, “Secure audit logs to support computer forensics,” ACM TISSEC, 2(2), 1999.",
    "D. Ma, G. Tsudik, “A new approach to secure logging,” ACM Trans. Storage, 5(1), 2009.",
    "K. Kent, M. Souppaya, “Guide to Computer Security Log Management,” NIST SP 800-92, 2006.",
    "IEC 62443-3-3:2013, System security requirements and security levels.",
    "Rockwell Automation, “FactoryTalk AssetCentre,” product documentation.",
    "watchdog: Python API and shell utilities to monitor file system events, v7.1.1, GitHub.",
    "Microsoft, “ReadDirectoryChangesW function (winbase.h),” Microsoft Learn.",
    "Splunk Inc., “Monitor files and directories with inputs.conf,” Splunk docs.",
    "Microsoft, “4663(S): An attempt was made to access an object,” Microsoft Learn.",
    "Q. Dang, “Recommendation for Applications Using Approved Hash Algorithms,” NIST SP 800-107r1, 2012.",
    "Mandiant, “INCONTROLLER: New state-sponsored cyber attack tools target multiple ICS,” 2022.",
  ];
  const refPages = [refs.slice(0, 14), refs.slice(14)];
  refPages.forEach((page, p) => {
    const s = newSlide("HEX_CONTENT", 12, "References", `References (${p + 1}/2)`);
    const off = p * 14;
    const half = Math.ceil(page.length / 2);
    [page.slice(0, half), page.slice(half)].forEach((colRefs, c) => {
      txt(s, colRefs.map((r, k) => [{ text: `[${off + c * half + k + 1}]  `, options: { bold: true, color: C.accent4 } }, { text: r, options: { breakLine: k < colRefs.length - 1 } }]).flat(),
        { x: 0.6 + c * 6.2, y: 1.6, w: 5.95, h: 5.15, fontSize: 11.5, paraSpaceAfter: 9, color: C.text1 });
    });
    s.addNotes(p === 0 ? `References (do not read them aloud). The numbering matches the IEEE-style reference list in the report exactly; full details, including DOIs and access dates, are in the report's bibliography. Key ones: [1] NIST SP 800-82, [8] MITRE ATT&CK for ICS, [11] FIPS 180-4 for SHA-256, [12] RFC 2104 for HMAC, [14] Tripwire, [17] Schneier and Kelsey for secure logs, [20] IEC 62443-3-3.` :
      `References continued. [22] and [23] document the watchdog library and the Windows ReadDirectoryChangesW API behind our latency finding; [24] and [25] support the Splunk and Windows event 4663 integration; [27] is the INCONTROLLER report used in the motivation timeline.`);
  });

  // ---------------- 30. Thank you
  {
    const s = pres.addSlide({ masterName: "HEX_TITLE", sectionTitle: currentSection });
    txt(s, "THANK YOU", { x: 0.7, y: 1.45, w: 7.6, h: 0.35, fontSize: 12, bold: true, charSpacing: 3, color: C.accent1 });
    s.addText("Questions & discussion", { placeholder: "title" });
    s.addText("Live demo available: baseline → tamper → verify → watch → restore → verify-log", { placeholder: "body" });
    await hexBadge(s, 9.3, 2.0, 2.9, C.accent1, { icon: "FaShieldHalved", iconColor: H.NAVY, iconScale: 0.45, line: H.NAVY, lineW: 4, name: "closing hex" });
    txt(s, [{ text: "Repository  ", options: { bold: true, color: C.accent1 } }, { text: INFO.repository, options: { color: C.background1 } }], { x: 0.7, y: 5.45, w: 8, h: 0.4, fontSize: 13 });
    txt(s, INFO.team.map((m) => m.name).join("   ·   "), { x: 0.7, y: 5.95, w: 11.9, h: 0.4, fontSize: 12.5, color: "C9D4DE" });
    s.addNotes(`Closing. Thank the supervisor and invite questions.
If time allows, offer the live demo; it takes about 3 minutes: activate the venv, run baseline (or verify if it exists), demo_tamper.py tamper, verify (show exit code 2), then watch in one terminal while running tamper and restore in another, and finally verify-log.
Likely questions and short answers:
Why SHA-256 and not MD5? MD5 and SHA-1 have practical collision attacks; SHA-256 is NIST-approved and fast enough, about 0.7 ms per file.
Why HMAC and not just hashes? Because the attacker who edits a file can also recompute and replace its hash; HMAC needs the secret key.
What if the attacker steals the key? Then they can forge the baseline; that is why we keep it outside the project folder with OS permissions and propose Ed25519 plus off-host anchoring.
What if they kill the monitor? The SIEM sees missing heartbeats, and the startup audit catches anything changed while it was down.
Why not block the change? Safety: a monitor must never stop an engineer responding to a process upset. We detect and provide evidence.`);
  }

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
}

build().catch((e) => { console.error(e); process.exit(1); });
