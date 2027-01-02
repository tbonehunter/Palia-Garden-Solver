// app.js - Palia Garden Solver page logic
// Builds the form from /api/meta, sends jobs to the local server, polls for
// progress and draws the result. All checking of values happens on the
// server too; the checks here are only to give quicker feedback.
"use strict";

const GRID_SIZE = 9;        // plot editor is GRID_SIZE x GRID_SIZE plots
const MAX_PLOTS = 9;        // the most the game allows
const POLL_MS = 800;
const $ = (id) => document.getElementById(id);

let meta = null;            // crops, buffs, fertilisers from the server
let plotsOn = new Set();    // "r,c" keys of plots switched on in the editor
let shapeLocked = false;    // true when the shape comes from a planner code
let currentJob = null;
let pollTimer = null;

// Which server answers the page: the Flask app on a PC (default), or the
// PHP version on a web host, whose index.html has <html data-server="php">.
const PHP_SERVER = document.documentElement.dataset.server === "php";
const STOP_LABEL = "Stop and use best so far";

/** Address for a server request, in the form the current server expects. */
function url(action, id = "") {
  if (PHP_SERVER) return `api.php?action=${action}` + (id ? `&id=${encodeURIComponent(id)}` : "");
  if (action === "job") return `/api/job/${id}`;
  if (action === "stop") return `/api/job/${id}/stop`;
  return `/api/${action}`;
}

// ---------------------------------------------------------------- helpers
function el(tag, attrs = {}, text = "") {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else e.setAttribute(k, v);
  }
  if (text !== "") e.textContent = text;
  return e;
}

function buffChip(buff) {
  const name = meta.buffs.find((b) => b.key === buff)?.name || buff;
  return el("span", { class: `chip buff-${buff}` }, name);
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Server error ${res.status}`);
  return data;
}

function showError(msg) { $("form-error").textContent = msg || ""; }

// ---------------------------------------------------------- form building
function buildPlotGrid() {
  const grid = $("plot-grid");
  grid.innerHTML = "";
  for (let r = 0; r < GRID_SIZE; r++) {
    for (let c = 0; c < GRID_SIZE; c++) {
      const b = el("button", { type: "button", "data-key": `${r},${c}`,
                               "aria-label": `Plot row ${r + 1}, column ${c + 1}` });
      b.addEventListener("click", () => {
        if (shapeLocked) return;
        const k = b.dataset.key;
        if (plotsOn.has(k)) plotsOn.delete(k);
        else if (plotsOn.size < MAX_PLOTS) plotsOn.add(k);
        refreshPlotGrid();
      });
      grid.appendChild(b);
    }
  }
}

function refreshPlotGrid() {
  for (const b of $("plot-grid").children) b.classList.toggle("on", plotsOn.has(b.dataset.key));
  $("plot-grid").classList.toggle("locked", shapeLocked);
  const want = Number($("plots").value);
  const n = plotsOn.size;
  $("shape-count").textContent = shapeLocked
    ? `Shape from the planner code: ${n} plots.`
    : `${n} plot${n === 1 ? "" : "s"} placed` + (n !== want ? ` (you said ${want})` : "") + ".";
}

function setShape(shape) {
  plotsOn = new Set();
  shape.split("/").forEach((line, r) =>
    [...line].forEach((ch, c) => { if (ch === "#") plotsOn.add(`${r},${c}`); }));
  refreshPlotGrid();
}

function shapeString() {
  if (!plotsOn.size) return "";
  const pts = [...plotsOn].map((k) => k.split(",").map(Number));
  const r0 = Math.min(...pts.map((p) => p[0])), r1 = Math.max(...pts.map((p) => p[0]));
  const c0 = Math.min(...pts.map((p) => p[1])), c1 = Math.max(...pts.map((p) => p[1]));
  const rows = [];
  for (let r = r0; r <= r1; r++) {
    let line = "";
    for (let c = c0; c <= c1; c++) line += plotsOn.has(`${r},${c}`) ? "#" : ".";
    rows.push(line);
  }
  return rows.join("/");
}

function buildBigTable() {
  const body = $("big-table").querySelector("tbody");
  for (const crop of meta.bigs) {
    const tr = el("tr");
    tr.appendChild(el("td", {}, crop.key));
    tr.appendChild(el("td", {}, crop.name));
    tr.appendChild(el("td", {}, `${crop.size}x${crop.size}`));
    const tdBuff = el("td"); tdBuff.appendChild(buffChip(crop.buff)); tr.appendChild(tdBuff);
    const td = el("td");
    td.appendChild(el("input", { type: "number", min: "0", max: "25", value: "0",
                                 "data-big": crop.key, "aria-label": `How many ${crop.name}` }));
    tr.appendChild(td);
    body.appendChild(tr);
  }
}

function buildBuffTable() {
  const body = $("buff-table").querySelector("tbody");
  for (const b of meta.buffs) {
    const tr = el("tr");
    const tdName = el("td"); tdName.appendChild(buffChip(b.key)); tr.appendChild(tdName);
    const req = el("input", { type: "checkbox", "data-req": b.key, "aria-label": `${b.name} required` });
    const tdReq = el("td", { class: "center" }); tdReq.appendChild(req); tr.appendChild(tdReq);
    const sel = el("select", { "data-rank": b.key, "aria-label": `${b.name} rank` });
    sel.appendChild(el("option", { value: "" }, "not ranked"));
    for (let i = 1; i <= meta.buffs.length; i++) sel.appendChild(el("option", { value: String(i) }, String(i)));
    const tdRank = el("td"); tdRank.appendChild(sel); tr.appendChild(tdRank);
    req.addEventListener("change", refreshBuffTable);
    body.appendChild(tr);
  }
  // sensible defaults: water and weed required, harvest ranked first
  document.querySelector('[data-req="water"]').checked = true;
  document.querySelector('[data-req="weed"]').checked = true;
  document.querySelector('[data-rank="harvest"]').value = "1";
  refreshBuffTable();
}

function refreshBuffTable() {
  const reqBoxes = [...document.querySelectorAll("[data-req]")];
  const count = reqBoxes.filter((x) => x.checked).length;
  for (const box of reqBoxes) {
    box.disabled = !box.checked && count >= 2;
    const sel = document.querySelector(`[data-rank="${box.dataset.req}"]`);
    sel.disabled = box.checked;
    if (box.checked) sel.value = "";
  }
}

function buildCropTable() {
  const body = $("crop-table").querySelector("tbody");
  for (const crop of meta.singles) {
    const tr = el("tr");
    tr.appendChild(el("td", {}, crop.key));
    tr.appendChild(el("td", {}, crop.name));
    const tdBuff = el("td"); tdBuff.appendChild(buffChip(crop.buff)); tr.appendChild(tdBuff);
    const never = el("input", { type: "checkbox", "data-never": crop.key, "aria-label": `Never use ${crop.name}` });
    const once = el("input", { type: "checkbox", "data-once": crop.key, "aria-label": `Use ${crop.name} at least once` });
    never.addEventListener("change", () => { if (never.checked) once.checked = false; });
    once.addEventListener("change", () => { if (once.checked) never.checked = false; });
    for (const box of [never, once]) {
      const td = el("td", { class: "center" }); td.appendChild(box); tr.appendChild(td);
    }
    body.appendChild(tr);
  }
}

function buildCropChoice() {
  for (const c of meta.crop_choices) {
    $("crop-choice").appendChild(el("option", { value: c.key }, c.name.split(": ")[0]));
  }
  $("crop-choice").addEventListener("change", refreshCropChoiceHint);
  refreshCropChoiceHint();
}

function refreshCropChoiceHint() {
  const c = meta.crop_choices.find((x) => x.key === $("crop-choice").value);
  const desc = c.name.split(": ")[1];
  let text = desc.charAt(0).toUpperCase() + desc.slice(1) + ".";
  if (c.key === "cooking") {
    const names = meta.cooking_main.map((k) => meta.singles.find((s) => s.key === k)?.name.toLowerCase());
    text += ` Main cooking crops: ${names.join(", ")}.`;
  }
  $("crop-choice-hint").textContent = text + " You can still swap crops of the same buff in the planner.";
}

function buildFertSelect() {
  for (const f of meta.fertilisers) $("fill").appendChild(el("option", { value: f.key }, f.name));
  $("fill").value = "H";
  $("fill-on").addEventListener("change", () => { $("fill").disabled = !$("fill-on").checked; });
}

// ----------------------------------------------------- starting point modes
function startMode() {
  const start = document.querySelector('input[name="start"]:checked').value;
  return start === "new" ? "new" : document.querySelector('input[name="codemode"]:checked').value;
}

function refreshMode() {
  const mode = startMode();
  const fromCode = mode !== "new";
  $("code-box").hidden = !fromCode;
  $("shape-section").hidden = mode === "check" || mode === "keep";
  $("big-section").hidden = mode === "check";
  $("crop-section").hidden = mode === "check";
  $("output-section").hidden = mode === "check";
  for (const inp of document.querySelectorAll("[data-big]")) inp.disabled = mode === "keep";
  $("plots").disabled = fromCode;
  shapeLocked = fromCode;
  if (!fromCode) $("code-info").textContent = "";
  $("go").textContent = mode === "check" ? "Check layout" : "Design garden";
  refreshPlotGrid();
}

let decodeTimer = null;
function onCodeInput() {
  clearTimeout(decodeTimer);
  decodeTimer = setTimeout(loadCode, 400);
}

async function loadCode() {
  const code = $("code").value.trim();
  if (!code) { $("code-info").textContent = ""; return; }
  try {
    const info = await api(url("decode"), { code });
    setShape(info.shape);
    $("plots").value = info.plots;
    for (const inp of document.querySelectorAll("[data-big]")) inp.value = info.big[inp.dataset.big] || 0;
    $("level").value = info.level || "";
    $("star-seeds").checked = info.star_seeds !== false;
    const big = Object.entries(info.big).map(([k, n]) => `${n} ${k}`).join(", ") || "no trees or bushes";
    $("code-info").textContent = `Read OK: ${info.plots} plots, ${big}` +
      (info.level ? `, Gardening level ${info.level}` : "") + ".";
    showError("");
  } catch (e) {
    $("code-info").textContent = "";
    showError(e.message);
  }
}

// -------------------------------------------------------------- submitting
function collect() {
  const mode = startMode();
  const ranked = [...document.querySelectorAll("[data-rank]")]
    .filter((s) => s.value && !s.disabled)
    .map((s) => [Number(s.value), s.dataset.rank]);
  const ranks = ranked.map((r) => r[0]);
  if (new Set(ranks).size !== ranks.length) throw new Error("Give each ranked buff a different rank number.");
  ranked.sort((a, b) => a[0] - b[0]);
  const big = {};
  for (const inp of document.querySelectorAll("[data-big]")) if (Number(inp.value) > 0) big[inp.dataset.big] = Number(inp.value);
  return {
    mode,
    code: $("code").value.trim(),
    plots: Number($("plots").value),
    shape: shapeString(),
    big,
    cross_joins: $("cross-joins").checked,
    required: [...document.querySelectorAll("[data-req]")].filter((x) => x.checked).map((x) => x.dataset.req),
    ranked: ranked.map((r) => r[1]),
    exclude: [...document.querySelectorAll("[data-never]")].filter((x) => x.checked).map((x) => x.dataset.never),
    include: [...document.querySelectorAll("[data-once]")].filter((x) => x.checked).map((x) => x.dataset.once),
    fill: $("fill-on").checked ? $("fill").value : "",
    level: $("level").value,
    star_seeds: $("star-seeds").checked,
    time: $("time").value,
    crop_choice: $("crop-choice").value,
  };
}

async function onSubmit(ev) {
  ev.preventDefault();
  showError("");
  let payload;
  try { payload = collect(); } catch (e) { showError(e.message); return; }
  $("result").hidden = true;
  $("go").disabled = true;
  try {
    if (payload.mode === "check") {
      renderResult(await api(url("check"), payload), true);
      $("go").disabled = false;
    } else {
      showProgressPanel();  // at once, before the server has even replied
      const { job } = await api(url("solve"), payload);
      startPolling(job);
    }
  } catch (e) {
    $("progress").hidden = true;
    showError(e.message);
    $("go").disabled = false;
  }
}

function showProgressPanel() {
  $("progress").hidden = false;
  $("stop").disabled = true;  // enabled once the server has given a job id
  $("progress-text").textContent = "Starting the solver…";
  $("progress-bar").style.width = "0";
  $("progress").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function startPolling(job) {
  currentJob = job;
  $("stop").disabled = false;
  pollTimer = setInterval(poll, POLL_MS);
}

// Tie-break steps: their running score means nothing to the player.
const TIE_BREAKS = ["cooking balance", "crop value"];

function goalText(goal) {
  if (goal === "crops present") return "fitting in every crop";
  if (goal === "cooking balance") return "balancing the main cooking crops";
  if (goal === "crop value") return "choosing the best crop for each spot";
  const name = meta.buffs.find((b) => b.key === goal)?.name || goal;
  return `maximizing tiles that get ${name}`;
}

async function poll() {
  let job;
  try { job = await api(url("job", currentJob)); }
  catch (e) { finishPolling(); showError(e.message); return; }
  if (job.state === "waiting") { showWaiting(job); return; }
  $("stop").textContent = STOP_LABEL;
  const p = job.progress;
  $("progress-bar").style.width = `${Math.min(100, (100 * job.elapsed) / job.time_limit)}%`;
  $("progress-text").textContent = p
    ? `Step ${p.step} of ${p.steps}: ${goalText(p.goal)}.` +
      (TIE_BREAKS.includes(p.goal) ? "" : ` Best so far ${p.best}` +
        (p.bound != null ? ` (it can't go above ${p.bound})` : "") + ".") +
      ` ${Math.round(job.elapsed)} s of up to ${job.time_limit} s.`
    : `Searching… ${Math.round(job.elapsed)} s`;
  if (job.state === "done") { finishPolling(); renderResult(job.result, false); }
  else if (job.state === "error") { finishPolling(); showError(job.error); }
}

/** Web version only: this solve is waiting its turn in line. */
function showWaiting(job) {
  const place = job.position === 1 ? "next" : `number ${job.position}`;
  $("progress-bar").style.width = "0";
  $("progress-text").textContent =
    `The solver is busy. You're ${place} in line (about ${job.wait} s). ` +
    "Your solve will start automatically; please keep this page open.";
  $("stop").textContent = "Leave the line";
}

function finishPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
  currentJob = null;
  $("stop").textContent = STOP_LABEL;
  $("progress").hidden = true;
  $("go").disabled = false;
}

async function onStop() {
  if (!currentJob) return;
  const leaving = $("stop").textContent !== STOP_LABEL;
  $("stop").disabled = true;
  $("progress-text").textContent = leaving ? "Leaving the line…"
    : "Stopping and keeping the best layout so far…";
  await api(url("stop", currentJob), {}).catch(() => {});
}

// --------------------------------------------------------------- results
function renderResult(r, isCheck) {
  $("result").hidden = false;
  $("result-title").textContent = isCheck ? "Your layout"
    : r.status === "STOPPED" ? `Best layout found before stopping (${r.seconds} s)`
    : `Best layout found (${r.seconds} s)`;
  drawGarden(r);
  drawLegend(r);
  drawCoverage(r);
  const touch = $("touching");
  touch.hidden = !r.touching.length;
  touch.textContent = r.touching.length
    ? "Identical crops touching (they don't buff each other): " +
      r.touching.map(([a, b]) => `row ${a[0] + 1} col ${a[1] + 1} / row ${b[0] + 1} col ${b[1] + 1}`).join("; ")
    : "";
  const fill = $("fill-msg");
  fill.hidden = !r.fill;
  fill.textContent = r.fill ? fillText(r.fill) : "";
  const missing = $("missing");
  missing.hidden = !(r.missing && r.missing.length);
  missing.textContent = missing.hidden ? ""
    : `No room for: ${r.missing.join(", ")}. The garden is too small for every crop alongside the buffs.`;
  $("ranking-box").hidden = !r.ranking.length;
  $("ranking").innerHTML = "";
  for (const g of r.ranking) {
    const label = rankingLabel(g, r.crop_choice);
    $("ranking").appendChild(el("li", {}, `${label} — ${g.proven ? "best possible" : "best found (not proven)"}`));
  }
  $("out-code").value = r.code || "";
  $("open-planner").hidden = !r.link;
  if (r.link) $("open-planner").href = r.link;
  $("copy").disabled = !r.code;
  $("copy-msg").textContent = "";
  $("out-note").textContent = r.code ? (r.note ? `Note: ${r.note}` : "") : r.note;
  $("result").scrollIntoView({ behavior: "smooth", block: "start" });
}

/** e.g. "Needs 23 Harvest Boost for 100% Harvest Boost (marked H on the garden)." */
function fillText(f) {
  const goal = f.buff ? `100% ${f.buff}` : "every crop";
  return f.count
    ? `Needs ${f.count} ${f.name} for ${goal} (marked ${f.key} on the garden and included in the planner code).`
    : `No ${f.name} needed: the crops already give ${goal}.`;
}

function rankingLabel(g, choice) {
  const buff = meta.buffs.find((b) => b.key === g.goal);
  if (buff) return `${buff.name} tiles: ${g.value}`;
  if (g.goal === "crops present") return `Different crops in the garden: ${g.value}`;
  if (g.goal === "cooking balance") return `Fewest of any main cooking crop: ${g.value}`;
  const name = meta.crop_choices.find((c) => c.key === choice)?.name.split(": ")[0] || choice;
  return `Crop choice: ${name}`;
}

function drawGarden(r) {
  const g = $("garden");
  g.innerHTML = "";
  const cols = r.cells[0].length;
  g.style.gridTemplateColumns = `repeat(${cols}, auto)`;
  const [r0, c0] = r.origin;
  r.cells.forEach((row, i) => row.forEach((cell, j) => {
    const cls = ["tile"];
    if ((c0 + j) % 3 === 0 && j > 0) cls.push("gap-left");
    if ((r0 + i) % 3 === 0 && i > 0) cls.push("gap-top");
    if (!cell) { cls.push("empty"); g.appendChild(el("div", { class: cls.join(" ") })); return; }
    cls.push(`buff-${cell.buff}`);
    if (cell.size > 1) {
      cls.push("big");
      // outline the tree or bush: a border wherever the next tile isn't part of it
      const same = (di, dj) => r.cells[i + di]?.[j + dj]?.group === cell.group;
      if (!same(-1, 0)) cls.push("edge-t");
      if (!same(1, 0)) cls.push("edge-b");
      if (!same(0, -1)) cls.push("edge-l");
      if (!same(0, 1)) cls.push("edge-r");
    }
    const name = [...meta.singles, ...meta.bigs].find((c) => c.key === cell.key)?.name || cell.key;
    const text = cell.size === 1 || cell.anchor ? cell.key : "";
    const fert = meta.fertilisers.find((f) => f.key === cell.fert);
    const tile = el("div", { class: cls.join(" "),
      title: `${name}${fert ? ` with ${fert.name}` : ""} (row ${r0 + i + 1}, col ${c0 + j + 1})` }, text);
    if (fert) tile.appendChild(el("span", { class: "fert" }, fert.key));
    g.appendChild(tile);
  }));
}

function drawLegend(r) {
  const body = $("legend").querySelector("tbody");
  body.innerHTML = "";
  for (const item of r.legend) {
    const tr = el("tr");
    tr.appendChild(el("td", {}, item.key));
    tr.appendChild(el("td", {}, item.name));
    const td = el("td"); td.appendChild(buffChip(item.buff)); tr.appendChild(td);
    tr.appendChild(el("td", {}, `x${item.count}`));
    if (r.show_uses) tr.appendChild(el("td", { class: "use" }, USE_TEXT[item.use] || ""));
    body.appendChild(tr);
  }
  $("value-msg").textContent = r.value
    ? `Single-tile crops: about ${r.value.toLocaleString()} gold per day` +
      (r.show_uses ? ", processed as shown (star quality; the planner code includes it)." : ".")
    : "";
}

const USE_TEXT = { raw: "sell raw", preserve: "Preserve Jar", seed: "Seed Collector" };

function drawCoverage(r) {
  const box = $("coverage");
  box.innerHTML = "";
  for (const c of r.coverage) {
    const pct = c.total ? Math.round((100 * c.got) / c.total) : 0;
    const row = el("div", { class: "cov" + (c.shown ? "" : " dim") });
    row.appendChild(buffChip(c.buff));
    const bar = el("div", { class: "bar" });
    const fill = el("div"); fill.style.width = `${pct}%`; bar.appendChild(fill);
    row.appendChild(bar);
    row.appendChild(el("span", {}, `${c.got}/${c.total} tiles (${pct}%)`));
    box.appendChild(row);
    if (c.shown && c.gaps.length) {
      const det = el("details");
      const crops = `${c.gaps.length} crop${c.gaps.length === 1 ? "" : "s"}`;
      const tiles = c.total - c.got;
      det.appendChild(el("summary", {}, `${crops} without ${c.name} (${tiles} tile${tiles === 1 ? "" : "s"})`));
      const ul = el("ul");
      for (const gap of c.gaps) ul.appendChild(el("li", {}, gap));
      det.appendChild(ul);
      box.appendChild(det);
    }
  }
}

async function onCopy() {
  const text = $("out-code").value;
  try { await navigator.clipboard.writeText(text); }
  catch { $("out-code").select(); document.execCommand("copy"); }
  $("copy-msg").textContent = "Copied. In the Garden Planner, click Load, then From Clipboard, then Paste Code " +
    "(or press Ctrl+V in its code box if that button does nothing).";
}

async function onQuit() {
  await api(url("quit"), {}).catch(() => {});
  document.querySelector("header").hidden = true;
  document.querySelector("main").hidden = true;
  $("update-footer").hidden = true;
  $("goodbye").hidden = false;
}

// ---------------------------------------------------------- update check
// PC version only: ask GitHub for the newest release and show a banner if it
// is newer than this one. Every failure (offline, rate limit, odd reply) is
// ignored, so the check can never get in the way of the solver.
const RELEASES_API = "https://api.github.com/repos/tbonehunter/Palia-Garden-Solver/releases/latest";
const RELEASES_URL_START = "https://github.com/tbonehunter/Palia-Garden-Solver/";
const UPDATE_CHECK_EVERY_MS = 24 * 60 * 60 * 1000;
const UPDATE_TIMEOUT_MS = 8000;
const OPT_OUT_KEY = "paliaNoUpdateCheck";   // "1" when the footer box is ticked
const LAST_CHECK_KEY = "paliaLastUpdateCheck";  // {time, tag, url}
const DISMISSED_KEY = "paliaDismissedUpdate";   // tag of the release dismissed

function store(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key);
    if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
  } catch { /* storage blocked: behave as if nothing is saved */ }
  return null;
}

/** "v0.3.10" -> [0, 3, 10]; null if it isn't a dotted number. */
function parseVersion(tag) {
  const parts = String(tag).trim().replace(/^v/i, "").split(".").map(Number);
  return parts.length && parts.every(Number.isInteger) ? parts : null;
}

function isNewer(tag, current) {
  const a = parseVersion(tag), b = parseVersion(current);
  if (!a || !b) return false;
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const d = (a[i] || 0) - (b[i] || 0);
    if (d) return d > 0;
  }
  return false;
}

async function latestRelease() {
  try {
    const saved = JSON.parse(store(LAST_CHECK_KEY) || "null");
    if (saved && Date.now() - saved.time < UPDATE_CHECK_EVERY_MS) return saved;
  } catch { /* unreadable: fetch afresh */ }
  const res = await fetch(RELEASES_API, {
    headers: { Accept: "application/vnd.github+json" },
    signal: AbortSignal.timeout(UPDATE_TIMEOUT_MS),
  });
  if (!res.ok) return null;
  const data = await res.json();
  const latest = { time: Date.now(), tag: data.tag_name, url: data.html_url };
  store(LAST_CHECK_KEY, JSON.stringify(latest));
  return latest;
}

async function checkForUpdates() {
  if (store(OPT_OUT_KEY) === "1") return;
  const latest = await latestRelease();
  if (!latest || !isNewer(latest.tag, meta.version)) return;
  if (store(DISMISSED_KEY) === latest.tag) return;
  if (!String(latest.url).startsWith(RELEASES_URL_START)) return;
  $("update-text").textContent = `Version ${String(latest.tag).replace(/^v/i, "")} is available ` +
    `(you have ${meta.version}).`;
  $("update-link").href = latest.url;
  $("update-dismiss").onclick = () => { store(DISMISSED_KEY, latest.tag); $("update-banner").hidden = true; };
  $("update-banner").hidden = false;
}

function setUpUpdateCheck() {
  // The web version is always current, and PALIA_NO_UPDATE_CHECK switches it off.
  if (PHP_SERVER || meta.update_check === false) return;
  const box = $("no-update-check");
  box.checked = store(OPT_OUT_KEY) === "1";
  box.addEventListener("change", () => {
    store(OPT_OUT_KEY, box.checked ? "1" : null);
    if (box.checked) $("update-banner").hidden = true;
    else checkForUpdates().catch(() => {});
  });
  $("update-footer").hidden = false;
  checkForUpdates().catch(() => {});
}

/** A web host may cap solve time; show the cap and keep the field inside it. */
function applyServerTimeLimit() {
  if (!meta.max_time) return;
  const field = $("time");
  field.max = meta.max_time;
  if (Number(field.value) > meta.max_time) field.value = meta.max_time;
  const note = $("time-cap");
  if (note) {
    note.textContent = `This server allows up to ${meta.max_time} seconds per solve.` +
      (meta.usage_percent != null ? ` Today's capacity used: ${meta.usage_percent}%.` : "");
  }
}

// ------------------------------------------------------------------- start
async function init() {
  meta = await api(url("meta"));
  applyServerTimeLimit();
  buildPlotGrid();
  setShape("###/###/###");
  buildBigTable();
  buildBuffTable();
  buildCropTable();
  buildFertSelect();
  buildCropChoice();
  for (const r of document.querySelectorAll('input[name="start"], input[name="codemode"]')) r.addEventListener("change", refreshMode);
  $("plots").addEventListener("input", refreshPlotGrid);
  $("code").addEventListener("input", onCodeInput);
  $("form").addEventListener("submit", onSubmit);
  $("stop").addEventListener("click", onStop);
  $("copy").addEventListener("click", onCopy);
  if ($("quit")) $("quit").addEventListener("click", onQuit);
  refreshMode();
  setUpUpdateCheck();
}

init().catch((e) => showError(`Couldn't load the page: ${e.message}`));
