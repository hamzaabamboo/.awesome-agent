const S = window.SONG;
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...children) => { const node = Object.assign(document.createElement(tag), props); node.append(...children); return node; };
const fmt = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
const pretty = (s) => String(s).replace(/([A-G])#/g, "$1♯").replace(/([A-G])b/g, "$1♭").replace(/b(5|9|13)/g, "♭$1").replace(/#(5|9|11)/g, "♯$1");
const clamp = (x, low, high) => Math.max(low, Math.min(high, x));
const store = { get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
                set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };
const bpm = Math.round(S.tempo);
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const SLACK = 0.02;

let byPointer = false;
addEventListener("pointerdown", () => { byPointer = true; }, true);
addEventListener("keydown", () => { byPointer = false; }, true);
const letGo = (node) => { if (byPointer) node.blur(); };
const isOpen = (select) => { try { return select.matches(":open"); } catch { return document.activeElement === select; } };

const [songName, ...artist] = S.title.split(" / ");
document.title = S.title;
$("title").textContent = songName;
$("title").title = S.title;
if (artist.length) $("title").append(el("small", { textContent: artist.join(" / ") }));
if (S.library) { $("lib").href = S.library; $("lib").hidden = false; }

let current = "lead_sheet";
function buildViews() {
  for (const [key, label] of [["lead_sheet", "Lead sheet"], ["chart", "Chords"], ["full_score", "Full score"]]) {
    const button = el("button", { textContent: label, onclick: () => show(key) });
    button.dataset.key = key;
    $("views").append(button);
  }
  const parts = Object.keys(S.xml).filter((k) => k.startsWith("part:"));
  if (!parts.length) return;
  const select = el("select", { id: "parts", onchange: () => { show(select.value); letGo(select); } },
    el("option", { value: "", textContent: "Parts", disabled: true, hidden: true, selected: true }),
    ...parts.map((k) => el("option", { value: k, textContent: k.slice(5) })));
  select.setAttribute("aria-label", "Parts");
  $("views").append(select);
}
function show(key) {
  current = key;
  const part = key.startsWith("part:");
  const mark = (node, on) => on ? node.setAttribute("aria-current", "page") : node.removeAttribute("aria-current");
  $("views").querySelectorAll("button").forEach((b) => mark(b, b.dataset.key === key));
  if ($("parts")) { $("parts").value = part ? key : ""; mark($("parts"), part); }
  $("pane-chart").hidden = key !== "chart";
  $("pane-score").hidden = key === "chart";
  ownScroll();
  if (key !== "chart") { renderScore(key); return; }
  scrollTo(0, 0);
  fitChart();
  tick(lead().currentTime, lead().currentTime > 0);
}

function buildFiles() {
  const rows = new Map();
  for (const { label, href } of S.downloads || []) {
    const [, name, kind] = label.replace(/ part (?=\([^()]*\)$)/, " ").match(/^(.*) \(([^()]*)\)$/) || [null, label, "File"];
    if (!rows.has(name)) rows.set(name, []);
    rows.get(name).push(el("td", {}, el("a", { href, download: "", textContent: kind === "text" ? "Text" : kind })));
  }
  for (const [name, cells] of rows) $("file-list").append(el("tr", {}, el("th", { scope: "row", textContent: name }), ...cells));
  $("files").hidden = !rows.size;
}

const beats = S.beats;
function beatAt(t) {
  if (t <= beats[0]) return (t - beats[0]) / (beats[1] - beats[0]);
  for (let i = 0; i < beats.length - 1; i++) if (t < beats[i + 1]) return i + (t - beats[i]) / (beats[i + 1] - beats[i]);
  const n = beats.length - 1;
  return n + (t - beats[n]) / (beats[n] - beats[n - 1]);
}
function timeAtBeat(b) {
  const i = clamp(Math.floor(b), 0, beats.length - 2);
  return beats[i] + (b - i) * (beats[i + 1] - beats[i]);
}

let drawn = [];
function mapBars(xml, nodes) {
  const rests = xml.split("<measure ").slice(1).map((m) => Number(m.match(/<multiple-rest[^>]*>(\d+)</)?.[1] || 1));
  const timemap = tk.renderToTimemap({ includeMeasures: true });
  const starts = new Map(timemap.filter((e) => e.measureOn).map((e) => [e.measureOn, e.tstamp]));
  drawn = [];
  for (let bar = 0; bar < S.measures.length && drawn.length < nodes.length; bar += rests[bar]) {
    const last = S.measures[Math.min(bar + rests[bar], S.measures.length) - 1], node = nodes[drawn.length];
    drawn.push({ node, ms: starts.get(node.id), from: beatAt(S.measures[bar].start), to: beatAt(last.end) });
  }
  let endMs = timemap.at(-1).tstamp;
  for (const d of [...drawn].reverse()) { d.endMs = endMs; endMs = d.ms ?? endMs; }
}
const barAt = (beat) => drawn.findLast((d) => beat >= d.from) || drawn[0];
function audioTime(ms) {
  const d = drawn.findLast((x) => ms >= x.ms) || drawn[0];
  return timeAtBeat(d.from + (ms - d.ms) / (d.endMs - d.ms) * (d.to - d.from));
}

let tk = null, zoom = clamp(store.get("viewer-zoom", 45), 25, 95), playing = [], nowBar = null;
const topEdge = () => Math.max(0, document.querySelector("header").getBoundingClientRect().bottom);
const bottomEdge = () => document.querySelector("footer").getBoundingClientRect().top;
function renderScore(key, keepPlace = false) {
  const pane = $("pane-score");
  if (!tk) return;
  const place = keepPlace ? drawn.findIndex((d) => d.node.getBoundingClientRect().bottom > topEdge() + 40) : -1;
  const height = pane.offsetHeight;
  drawn = [];
  if (keepPlace) pane.style.minHeight = `${height}px`;
  else pane.replaceChildren(el("p", { className: "note", textContent: "Loading the score." }));
  requestAnimationFrame(() => setTimeout(() => {
    if (key !== current) return;
    ownScroll();
    tk.setOptions({ pageWidth: Math.round(Math.max(600, pane.clientWidth) * 100 / zoom), adjustPageHeight: true, scale: 40, footer: "none", header: "none",
                    breaks: "auto", pageMarginLeft: 60, pageMarginRight: 10, pageMarginTop: 40, pageMarginBottom: 0 });
    tk.loadData(S.xml[key]);
    pane.replaceChildren();
    for (let p = 1; p <= tk.getPageCount(); p++) pane.insertAdjacentHTML("beforeend", tk.renderToSVG(p));
    pane.style.minHeight = "";
    mapBars(S.xml[key], [...pane.querySelectorAll("g.measure")]);
    playing = []; nowBar = null;
    if (place > 0 && drawn[place]) scrollTo(0, scrollY + drawn[place].node.getBoundingClientRect().top - topEdge() - 20);
    else if (!keepPlace) scrollTo(0, 0);
    ownScroll();
    tick(lead().currentTime, !keepPlace && lead().currentTime > 0);
  }, 0));
}
$("pane-score").addEventListener("click", (e) => {
  const note = e.target.closest("g.note, g.chord");
  if (note) seek(audioTime(tk.getTimeForElement(note.id)));
});
function setZoom(value) {
  zoom = clamp(Math.round(value), 25, 95);
  store.set("viewer-zoom", zoom);
  $("size").textContent = `${Math.round(zoom / 45 * 100)}%`;
  $("pane-chart").style.setProperty("--size", (zoom / 45).toFixed(2));
  if ($("pane-score").hidden) fitChart(); else renderScore(current, true);
}

let reading = false, scrolling = false, ours = false, still = 0;
function settle() {
  clearTimeout(still);
  still = setTimeout(() => { scrolling = ours = false; }, 150);
}
function ownScroll() { ours = true; settle(); }
const lookAway = (e) => { if (!e.target.closest?.(".panel")) { reading = true; ours = false; } };
addEventListener("wheel", lookAway, { passive: true });
addEventListener("touchmove", lookAway, { passive: true });
addEventListener("scroll", () => { scrolling = true; if (!ours) reading = true; settle(); }, { passive: true });
function follow(node, jumped) {
  if (jumped) reading = ours = false;
  if (!node || (lead().paused && !jumped)) return;
  const top = topEdge(), room = bottomEdge() - top, box = node.getBoundingClientRect(), fits = box.height < room - 60;
  const seen = fits ? box.top >= top + 30 && box.bottom <= top + room - 10 : box.top >= top && box.top <= top + room * 0.3;
  if (seen) { if (!scrolling) reading = false; return; }
  if (reading || ours) return;
  ownScroll();
  scrollTo({ top: scrollY + box.top - top - (fits ? (room - box.height) / 2 : 40), behavior: calm.matches ? "auto" : "smooth" });
}
function highlight(t, jumped) {
  if (!drawn.length || $("pane-score").hidden) return;
  const beat = beatAt(t), bar = barAt(beat);
  const hit = bar.ms === undefined ? {} : tk.getElementsAtTime(Math.round(bar.ms + clamp((beat - bar.from) / (bar.to - bar.from), 0, 0.999) * (bar.endMs - bar.ms)));
  playing.forEach((node) => node.classList.remove("playing"));
  playing = [...(hit.notes || []), ...(hit.chords || [])].map((id) => document.getElementById(id)).filter(Boolean);
  playing.forEach((node) => node.classList.add("playing"));
  markBar(bar.node);
  follow(bar.node.querySelector("rect.nowbar") || bar.node, jumped);
}
function markBar(measure) {
  if (measure === nowBar) return;
  document.querySelectorAll("#pane-score rect.nowbar").forEach((r) => r.remove());
  nowBar = measure;
  const staves = [...measure.querySelectorAll("g.staff")].map((s) => s.getBBox());
  if (!staves.length) return;
  const x = Math.min(...staves.map((b) => b.x)), y = Math.min(...staves.map((b) => b.y));
  const box = { x, y, width: Math.max(...staves.map((b) => b.x + b.width)) - x, height: Math.max(...staves.map((b) => b.y + b.height)) - y };
  const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  rect.setAttribute("class", "nowbar");
  for (const side of ["x", "y", "width", "height"]) rect.setAttribute(side, box[side]);
  measure.insertBefore(rect, measure.firstChild);
}

const sections = S.chart.filter((b) => b.section).map((b) => ({ label: b.section, start: b.start }));
const cells = [];
let nowCell = null;
function buildChart() {
  const pane = $("pane-chart"), meters = [...new Set(S.measures.filter((m) => !m.pickup).map((m) => m.meter))];
  pane.append(el("p", { className: "key", textContent: `${S.keys.map(pretty).join(", ")}. ${bpm} BPM, ${meters.join(" and ")}, ${S.chart.length} bars.` }));
  let grid = null;
  S.chart.forEach((b, i) => {
    if (b.section || !grid) {
      grid = el("div", { className: "bars" });
      pane.append(el("section", {}, el("h2", {}, el("button", { textContent: b.section || "Start", title: "Play from here", onclick: () => { seek(b.start); playAll(); } })), grid));
    }
    const count = parseInt(S.measures[i]?.meter || "4", 10) || 4;
    const cell = el("button", { className: b.chords.length >= 3 ? "bar many" : "bar", title: `Bar ${b.bar}`, onclick: () => seek(b.start) });
    cell.style.gridTemplateColumns = `repeat(${count}, minmax(min-content, 1fr))`;
    cell.dataset.bar = b.bar;
    b.chords.forEach((c, k) => {
      const chord = el("span", { textContent: pretty(c.symbol) });
      chord.style.gridColumn = `${Math.floor(c.beat)} / ${Math.floor(b.chords[k + 1]?.beat ?? count + 1)}`;
      cell.append(chord);
    });
    if (!b.chords.length && b.held) cell.append(el("span", { className: "held", textContent: pretty(b.held) }));
    cell.setAttribute("aria-label", `Bar ${b.bar}: ${b.chords.map((c) => c.symbol).join(", ") || b.held || "no chord"}`);
    cells.push(cell);
    grid.append(cell);
  });
}
function fitChart() {
  const pane = $("pane-chart");
  if (pane.hidden) return;
  for (const columns of innerWidth > 640 ? [4, 2, 1] : [2, 1]) {
    pane.dataset.columns = columns;
    if (cells.every((c) => c.scrollWidth <= c.clientWidth)) return;
  }
}
function markCell(t, jumped) {
  if ($("pane-chart").hidden) return;
  const cell = cells[Math.max(0, S.chart.findLastIndex((b) => t >= b.start))];
  if (cell !== nowCell) {
    nowCell?.classList.remove("now");
    cell.classList.add("now");
    nowCell = cell;
  }
  follow(cell, jumped);
}

const mix = new Audio();
const stems = Object.fromEntries(Object.keys(S.media.stems).map((k) => [k, new Audio()]));
const everything = [mix, ...Object.values(stems)];
let useStems = false;
const active = () => useStems ? Object.values(stems) : [mix];
const lead = () => active()[0];
async function load(audio, src) {
  audio.src = location.protocol === "file:" ? src : URL.createObjectURL(await (await fetch(src)).blob());
}
let muted = 0;
const narrow = matchMedia("(max-width:960px)");
function nameOptions() {
  const changed = [narrow.matches && rate !== 100 ? `${rate}%` : "", muted ? `${muted} muted` : ""].filter(Boolean);
  $("options-label").textContent = changed.join(", ") || "Options";
}
function buildTracks() {
  const names = { vocals: "Vocals", other: "Other instruments", bass: "Bass", drums: "Drums" };
  const boxes = Object.keys(names).filter((k) => stems[k]).map((k) => [k, el("input", { type: "checkbox", checked: true })]);
  const apply = () => {
    const t = lead().currentTime, resume = !lead().paused;
    pauseAll();
    muted = boxes.filter(([, box]) => !box.checked).length;
    useStems = muted > 0;
    boxes.forEach(([k, box]) => { stems[k].muted = !box.checked; });
    nameOptions();
    everything.forEach((a) => { a.currentTime = t; });
    tick(t);
    if (resume) playAll(reading);
  };
  boxes.forEach(([k, box]) => { box.onchange = () => { apply(); letGo(box); }; $("tracks").append(el("label", {}, box, names[k])); });
  $("tracks").hidden = !boxes.length;
}

const RATES = Array.from({ length: 16 }, (_, i) => 50 + i * 5);
let rate = 100;
function setRate(percent) {
  rate = clamp(Math.round(percent / 5) * 5, RATES[0], RATES.at(-1));
  store.set("viewer-rate", rate / 100);
  everything.forEach((a) => { a.defaultPlaybackRate = a.playbackRate = rate / 100; a.preservesPitch = true; });
  $("speed").value = rate;
  nameOptions();
}
function buildSpeed() {
  $("speed").append(...RATES.map((r) => el("option", { value: r, textContent: `${r}% (${Math.round(bpm * r / 100)} BPM)` })));
  $("speed").onchange = () => { setRate(Number($("speed").value)); letGo($("speed")); };
  const place = () => {
    $("speed-slot").hidden = !narrow.matches;
    if (narrow.matches) $("speed-slot").append($("speed")); else $("loop").before($("speed"));
    nameOptions();
  };
  narrow.addEventListener("change", place);
  place();
}

let loop = null;
const sectionAt = (t) => Math.max(0, sections.findLastIndex((s) => t + SLACK >= s.start));
const sectionEnd = (i) => sections[i + 1]?.start ?? (mix.duration || Infinity);
function goSection(step) {
  if (!sections.length) return;
  const t = lead().currentTime, now = sectionAt(t);
  const restart = step < 0 && t - sections[now].start > 2;
  seek(sections[restart ? now : clamp(now + step, 0, sections.length - 1)].start);
}
function setLoop(index) {
  loop = index;
  $("loop").setAttribute("aria-pressed", String(loop !== null));
  $("loop").title = loop === null ? "Repeat the current section" : `Repeating ${sections[loop].label}`;
  paintTimeline(lead().currentTime);
}
const toggleLoop = () => setLoop(loop === null && sections.length ? sectionAt(lead().currentTime) : null);

function setPlaying(on) { $("play").classList.toggle("on", on); $("play").setAttribute("aria-label", on ? "Pause" : "Play"); }
function playAll(keepReading = false) {
  if ($("play").disabled) return;
  if (lead().ended) seek(0);
  const t = lead().currentTime;
  if (!keepReading) reading = false;
  active().forEach((a) => { if (a.currentTime !== t) a.currentTime = t; a.play(); });
  setPlaying(true);
}
function pauseAll() { everything.forEach((a) => a.pause()); setPlaying(false); }
function seek(t) {
  t = clamp(t, 0, (mix.duration || t + 1) - 0.05);
  if (loop !== null && (t < sections[loop].start - 0.05 || t > sectionEnd(loop) - 0.05)) setLoop(null);
  everything.forEach((a) => { a.currentTime = t; });
  tick(t, true);
}

function shortLabel(label) {
  return label.replace(/ \(.*\)/, "").replace("Pre-Chorus", "Pre").replace("Post-Chorus", "Post").replace("Last Chorus", "Last").replace("Chorus", "Ch")
    .replace("Interlude", "Int").replace("Verse", "V");
}
function buildTimeline() {
  $("timeline").querySelectorAll("button").forEach((b) => b.remove());
  sections.forEach((s, i) => {
    const button = el("button", { title: `${s.label}, ${fmt(s.start)}`, onclick: () => seek(s.start) });
    button.setAttribute("aria-label", s.label);
    button.style.width = `${(sectionEnd(i) - (i ? s.start : 0)) / mix.duration * 100}%`;
    $("head").before(button);
  });
  fitLabels();
}
function fitLabels() {
  $("timeline").querySelectorAll("button").forEach((b, i) => {
    for (const text of [sections[i].label, shortLabel(sections[i].label), ""]) {
      b.textContent = text;
      if (b.scrollWidth <= b.clientWidth) break;
    }
  });
}
function paintTimeline(t) {
  $("head").style.left = mix.duration ? `${Math.min(1, t / mix.duration) * 100}%` : "0";
  const now = sectionAt(t);
  $("timeline").querySelectorAll("button").forEach((b, i) => { b.classList.toggle("now", i === now); b.classList.toggle("looped", i === loop); });
  if ($("section").value !== String(now) && !isOpen($("section"))) $("section").value = now;
}

function tick(t = lead().currentTime, jumped = false) {
  if (loop !== null && !lead().paused && t >= sectionEnd(loop) - 0.03) { t = sections[loop].start; active().forEach((a) => { a.currentTime = t; }); }
  if (useStems && !jumped) active().forEach((a) => { if (Math.abs(a.currentTime - t) > 0.06) a.currentTime = t; });
  if (mix.duration) $("time").textContent = `${fmt(Math.min(t, mix.duration))} / ${fmt(mix.duration)}`;
  paintTimeline(t);
  highlight(t + SLACK, jumped);
  markCell(t + SLACK, jumped);
}
(function frame() { if (!lead().paused) tick(); requestAnimationFrame(frame); })();
everything.forEach((a) => a.addEventListener("timeupdate", () => { if (a === lead() && !a.paused) tick(); }));
everything.forEach((a) => a.addEventListener("ended", () => {
  if (a !== lead()) return;
  if (loop === null) { setPlaying(false); return; }
  seek(sections[loop].start);
  playAll();
}));
mix.addEventListener("loadedmetadata", () => { buildTimeline(); tick(); });
mix.addEventListener("error", () => { $("play").disabled = true; $("time").textContent = "Audio file missing"; });

$("play").onclick = () => (lead().paused ? playAll() : pauseAll());
$("previous").onclick = () => goSection(-1);
$("next").onclick = () => goSection(1);
$("loop").onclick = toggleLoop;
$("section").append(...sections.map((s, i) => el("option", { value: i, textContent: s.label })));
$("section").onchange = () => { seek(sections[Number($("section").value)].start); letGo($("section")); };
$("smaller").onclick = () => setZoom(zoom / 1.15);
$("larger").onclick = () => setZoom(zoom * 1.15);
new ResizeObserver(fitLabels).observe($("timeline"));
let width = innerWidth, resizing = 0;
addEventListener("resize", () => {
  if (innerWidth === width) return;
  width = innerWidth;
  clearTimeout(resizing);
  resizing = setTimeout(() => { if ($("pane-score").hidden) fitChart(); else renderScore(current, true); }, 200);
});

const menus = [...document.querySelectorAll("details.menu")];
document.addEventListener("click", (e) => {
  menus.forEach((m) => { if (!m.contains(e.target)) m.open = false; });
  const control = e.target.closest("button, summary");
  if (control) letGo(control);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { menus.filter((m) => m.open).forEach((m) => { m.open = false; m.querySelector("summary").focus(); }); return; }
  if (e.target.closest("select, input") || e.altKey || e.ctrlKey || e.metaKey) return;
  if ((e.key === " " || e.key === "Enter") && e.target.closest("button, a, summary")) return;
  const t = lead().currentTime;
  const keys = {
    " ": () => $("play").click(), ArrowLeft: () => seek(t - 5), ArrowRight: () => seek(t + 5), Home: () => seek(0),
    PageUp: () => goSection(-1), PageDown: () => goSection(1), l: toggleLoop, L: toggleLoop,
    "<": () => setRate(rate - 5), ",": () => setRate(rate - 5), ">": () => setRate(rate + 5), ".": () => setRate(rate + 5),
    "-": () => setZoom(zoom / 1.15), "=": () => setZoom(zoom * 1.15), "+": () => setZoom(zoom * 1.15),
  };
  if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
});

load(mix, S.media.mix);
for (const [k, src] of Object.entries(S.media.stems)) load(stems[k], src);
buildViews(); buildFiles(); buildChart(); buildTracks(); buildSpeed();
setRate(store.get("viewer-rate", 1) * 100);
setZoom(zoom);
show("lead_sheet");
const engine = el("script", { src: S.verovio || "verovio.js" });
engine.onload = () => {
  const start = () => { tk = new verovio.toolkit(); show(current); };
  if (verovio.module.calledRun) start(); else verovio.module.onRuntimeInitialized = start;
};
engine.onerror = () => { $("pane-score").replaceChildren(el("p", { className: "note", textContent: "The score can't be drawn because verovio.js is missing from this folder. Chords and audio still work." })); };
document.head.append(engine);
