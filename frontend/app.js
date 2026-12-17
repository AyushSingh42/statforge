"use strict";

const state = {
  fields: new Map(),
  qbPresets: new Map(),
  statNames: new Set(),
  chart: null,
  rowRequest: null,
  renderVersion: 0,
  formulaInput: null,
};

const el = (id) => document.getElementById(id);

// ---- tiny safe formula engine -------------------------------------------
// Grammar (matches backend/statforge/formula/grammar.py):
//   expression = term {(+|-) term}
//   term       = factor {(*|/) factor}
//   factor     = {+|-} primary
//   primary    = number | field | ( expression )
function tokenize(src) {
  const tokens = [];
  const re = /\s*([0-9]*\.?[0-9]+|[a-zA-Z_][a-zA-Z0-9_]*|[()+\-*/])/g;
  let pos = 0;
  let m;
  while ((m = re.exec(src)) !== null) {
    if (m.index !== pos) throw new Error(`Unexpected character at ${pos}`);
    tokens.push(m[1]);
    pos = re.lastIndex;
  }
  if (pos !== src.length) throw new Error("Unexpected character in formula");
  return tokens;
}

function compileFormula(src, allowed) {
  const tokens = tokenize(src.trim());
  let i = 0;
  const peek = () => tokens[i];
  const eat = () => tokens[i++];

  function parseExpression() {
    let node = parseTerm();
    while (peek() === "+" || peek() === "-") {
      const op = eat();
      const rhs = parseTerm();
      const left = node, right = rhs;
      node = op === "+" ? (r) => left(r) + right(r) : (r) => left(r) - right(r);
    }
    return node;
  }
  function parseTerm() {
    let node = parseFactor();
    while (peek() === "*" || peek() === "/") {
      const op = eat();
      const rhs = parseFactor();
      const left = node, right = rhs;
      node = op === "*" ? (r) => left(r) * right(r) : (r) => left(r) / right(r);
    }
    return node;
  }
  function parseFactor() {
    if (peek() === "+" || peek() === "-") {
      const op = eat();
      const operand = parseFactor();
      return op === "-" ? (r) => -operand(r) : operand;
    }
    return parsePrimary();
  }
  function parsePrimary() {
    const t = peek();
    if (t === undefined) throw new Error("Unexpected end of formula");
    if (t === "(") {
      eat();
      const node = parseExpression();
      if (eat() !== ")") throw new Error("Missing closing parenthesis");
      return node;
    }
    if (/^[0-9.]/.test(t)) {
      eat();
      const value = Number(t);
      return () => value;
    }
    if (/^[a-zA-Z_]/.test(t)) {
      eat();
      if (!allowed.has(t)) throw new Error(`Unknown field: ${t}`);
      return (r) => {
        const v = r[t];
        return v === null || v === undefined ? NaN : Number(v);
      };
    }
    throw new Error(`Unexpected token: ${t}`);
  }

  const fn = parseExpression();
  if (i !== tokens.length) throw new Error(`Unexpected token: ${peek()}`);
  return fn;
}

// ---- data ----------------------------------------------------------------
async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}

function loadRows() {
  const season = el("season").value;
  const position = el("position").value;
  const key = `${season}|${position}`;
  if (key === state.rowRequest?.key) return state.rowRequest.promise;
  const params = new URLSearchParams();
  if (season) params.set("season", season);
  if (position) params.set("position", position);
  const promise = getJSON(`/api/player-seasons?${params}`).catch((error) => {
    if (state.rowRequest?.promise === promise) state.rowRequest = null;
    throw error;
  });
  state.rowRequest = { key, promise };
  return promise;
}

// ---- rendering -----------------------------------------------------------
const PRESETS = [
  { label: "Passing yards", bar: "pass_yards", x: "pass_attempts", y: "pass_yards" },
  { label: "Rushing yards", bar: "rush_yards", x: "carries", y: "rush_yards" },
  { label: "Receiving yards", bar: "rec_yards", x: "targets", y: "rec_yards" },
  { label: "Yards / carry", bar: "rush_yards / carries", x: "carries", y: "rush_yards / carries" },
  { label: "Catch rate", bar: "receptions / targets", x: "targets", y: "receptions / targets" },
  {
    label: "QB Score",
    bar: "(pass_yards + 25*pass_td - 40*interceptions) / pass_attempts",
    x: "pass_attempts",
    y: "(pass_yards + 25*pass_td - 40*interceptions) / pass_attempts",
  },
];

const QB_SEASON_PRESETS = [
  ["Passing EPA", "passing_epa"],
  ["Passing EPA per attempt + sack", "passing_epa / (pass_attempts + sacks)"],
  ["CPOE", "passing_cpoe"],
  ["Completion %", "100 * completions / pass_attempts"],
  ["NFL passer rating", "passer_rating"],
  ["Adjusted net yards per attempt (ANY/A)",
    "(pass_yards + sack_yards_lost + 20 * pass_td - 45 * interceptions) / (pass_attempts + sacks)"],
].map(([label, expression]) => ({ label, expression, volume: "pass_attempts" }));

function qbSplitPresets() {
  return [...state.fields.values()]
    .filter((field) => field.name.endsWith("_epa") && state.fields.has(field.name.replace(/_epa$/, "_plays")))
    .flatMap((field) => {
      const volume = field.name.replace(/_epa$/, "_plays");
      return [
        { label: field.label, expression: field.name, volume, note: field.definition },
        { label: `${field.label} per play`, expression: `${field.name} / ${volume}`, volume,
          note: `${field.definition} Divided by the number of qualifying plays with EPA.` },
      ];
    });
}

function setupQbPresets() {
  const select = el("qb-preset");
  for (const [label, presets] of [["Season stats", QB_SEASON_PRESETS], ["Situational EPA", qbSplitPresets()]]) {
    const group = document.createElement("optgroup");
    group.label = label;
    for (const preset of presets) {
      state.qbPresets.set(preset.expression, preset);
      group.append(new Option(preset.label, preset.expression));
    }
    select.append(group);
  }
  select.addEventListener("change", () => {
    const preset = state.qbPresets.get(select.value);
    if (!preset) return;
    el("position").value = "QB";
    el("stat-y").value = preset.expression;
    el("stat-x").value = preset.volume;
    el("stat-y2").value = preset.expression;
    build();
  });
}

function statLabel(expression) {
  return state.qbPresets.get(expression)?.label ?? state.fields.get(expression)?.label ?? expression;
}

function chartStatus(expression, count, rows) {
  const preset = state.qbPresets.get(expression);
  if (count) return preset?.note ?? "";
  if (preset?.note && rows.some((row) => row.position === "QB") && rows.every((row) => row[preset.volume] == null)) {
    return "QB splits are unavailable for this selection. Build the local QB splits snapshot for this season.";
  }
  return "No players match these filters with a value for the selected metric.";
}

function setError(msg) {
  const e = el("error");
  if (msg) { e.textContent = msg; e.classList.remove("hidden"); }
  else { e.textContent = ""; e.classList.add("hidden"); }
}

function finite(v) { return typeof v === "number" && Number.isFinite(v); }
function round(v) { return Number(v.toFixed(3)); }

function destroyChart() {
  if (state.chart) { state.chart.destroy(); state.chart = null; }
}

function buildBar(rows, sourceRows) {
  const expr = el("stat-y").value.trim() || "pass_yards";
  const topN = Math.max(3, Math.min(50, Number(el("top-n").value) || 15));
  const f = compileFormula(expr, state.statNames);
  const volume = state.qbPresets.get(expr)?.volume;
  const points = rows
    .map((r) => ({ name: r.player_name, position: r.position, value: f(r), volume: r[volume] }))
    .filter((p) => finite(p.value))
    .sort((a, b) => b.value - a.value)
    .slice(0, topN);

  const label = statLabel(expr);
  el("chart-title").textContent = points.length ? `Top ${points.length}: ${label}` : label;
  el("chart-status").textContent = chartStatus(expr, points.length, sourceRows);
  destroyChart();
  state.chart = new Chart(el("chart"), {
    type: "bar",
    data: {
      labels: points.map((p) => p.name),
      datasets: [{ label, data: points.map((p) => p.value), backgroundColor: "#3b82f6" }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#95a3bd" }, grid: { color: "#28344f" } },
        y: { ticks: { color: "#e8edf6" }, grid: { display: false } },
      },
    },
  });

  const headers = ["Player", "Pos", label];
  if (volume) headers.push(volume === "pass_attempts" ? "Pass attempts" : "Qualifying plays");
  const tableRows = points.map((point) => {
    const cells = [point.name, point.position, round(point.value)];
    if (volume) cells.push(point.volume ?? "—");
    return cells;
  });
  renderTable(headers, tableRows, [false, false, true, true]);
}

function buildScatter(rows, sourceRows) {
  const exprX = el("stat-x").value.trim() || "targets";
  const exprY = el("stat-y2").value.trim() || "rec_yards";
  const fx = compileFormula(exprX, state.statNames);
  const fy = compileFormula(exprY, state.statNames);
  const points = rows
    .map((r) => ({ name: r.player_name, position: r.position, x: fx(r), y: fy(r) }))
    .filter((p) => finite(p.x) && finite(p.y));

  const xLabel = statLabel(exprX);
  const yLabel = statLabel(exprY);
  const title = `${yLabel} vs ${xLabel}`;
  el("chart-title").textContent = title;
  const xStatus = chartStatus(exprX, points.length, sourceRows);
  const yStatus = chartStatus(exprY, points.length, sourceRows);
  el("chart-status").textContent = [...new Set([xStatus, yStatus].filter(Boolean))].join(" ");
  destroyChart();
  state.chart = new Chart(el("chart"), {
    type: "scatter",
    data: {
      datasets: [{
        label: title,
        data: points.map((p) => ({ x: p.x, y: p.y, name: p.name })),
        backgroundColor: "#22c55e",
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (c) => `${c.raw.name}: (${round(c.raw.x)}, ${round(c.raw.y)})`,
          },
        },
      },
      scales: {
        x: { title: { display: true, text: xLabel, color: "#95a3bd" }, ticks: { color: "#95a3bd" }, grid: { color: "#28344f" } },
        y: { title: { display: true, text: yLabel, color: "#95a3bd" }, ticks: { color: "#95a3bd" }, grid: { color: "#28344f" } },
      },
    },
  });

  const sorted = points.slice().sort((a, b) => b.y - a.y).slice(0, 50);
  renderTable(["Player", "Pos", xLabel, yLabel],
    sorted.map((p) => [p.name, p.position, round(p.x), round(p.y)]), [false, false, true, true]);
}

function renderTable(headers, rows, numeric) {
  const table = el("data-table");
  table.replaceChildren();
  function appendRow(section, values, tag) {
    const row = section.insertRow();
    values.forEach((value, index) => {
      const cell = document.createElement(tag);
      cell.textContent = value;
      if (numeric[index]) cell.className = "num";
      row.append(cell);
    });
  }
  appendRow(table.createTHead(), headers, "th");
  const body = table.createTBody();
  for (const row of rows) appendRow(body, row, "td");
}

async function build() {
  const version = ++state.renderVersion;
  setError(null);
  try {
    const sourceRows = await loadRows();
    if (version !== state.renderVersion) return;
    const minGames = Math.max(0, Number(el("min-games").value) || 0);
    const minAttempts = Math.max(0, Number(el("min-attempts").value) || 0);
    const rows = sourceRows.filter((row) => (row.games ?? 0) >= minGames &&
      (row.pass_attempts ?? 0) >= minAttempts);
    if (el("chart-type").value === "scatter") buildScatter(rows, sourceRows);
    else buildBar(rows, sourceRows);
  } catch (err) {
    if (version !== state.renderVersion) return;
    destroyChart();
    el("chart-title").textContent = "Chart";
    el("chart-status").textContent = "";
    el("data-table").replaceChildren();
    setError(err.message || String(err));
  }
}

function syncChartType() {
  const scatter = el("chart-type").value === "scatter";
  el("scatter-controls").classList.toggle("hidden", !scatter);
  el("bar-controls").classList.toggle("hidden", scatter);
}

function focusedFormulaInput() {
  if (state.formulaInput && !state.formulaInput.closest(".hidden")) return state.formulaInput;
  return el("chart-type").value === "scatter" ? el("stat-y2") : el("stat-y");
}

function insertField(name) {
  const input = focusedFormulaInput();
  const start = input.selectionStart;
  const end = input.selectionEnd;
  if (start === end && state.statNames.has(input.value.trim())) input.value = name;
  else input.setRangeText(name, start, end, "end");
  input.focus();
  input.dispatchEvent(new Event("input"));
}

async function init() {
  syncChartType();

  // Data-source note + attribution.
  try {
    const h = await getJSON("/health");
    el("source-note").textContent = `Data source: ${h.data_source} · v${h.version}`;
    el("attribution").textContent = h.data_source === "nflverse"
      ? "Player stats, play-by-play, and schedules from nflverse (CC BY 4.0)."
      : `Player data from the ${h.data_source} source.`;
  } catch (_) {}

  const [seasons, fields] = await Promise.all([getJSON("/api/seasons"), getJSON("/api/fields")]);
  const seasonSel = el("season");
  seasonSel.innerHTML = seasons.map((s) => `<option value="${s}">${s}</option>`).join("");
  seasonSel.value = String(seasons[seasons.length - 1]);

  state.fields = new Map(fields.stats.map((field) => [field.name, field]));
  state.statNames = new Set(fields.stats.map((f) => f.name));
  setupQbPresets();
  for (const field of fields.stats) {
    const button = document.createElement("button");
    button.className = "chip";
    button.type = "button";
    button.dataset.name = field.name;
    button.title = field.definition;
    button.textContent = field.name;
    el("field-chips").append(button);
  }
  el("field-chips").addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (btn) insertField(btn.dataset.name);
  });

  el("preset-buttons").innerHTML = PRESETS
    .map((p, i) => `<button class="pill" type="button" data-i="${i}">${p.label}</button>`)
    .join("");
  el("preset-buttons").addEventListener("click", (e) => {
    const btn = e.target.closest(".pill");
    if (!btn) return;
    const p = PRESETS[Number(btn.dataset.i)];
    el("qb-preset").value = "";
    el("stat-y").value = p.bar;
    el("stat-x").value = p.x;
    el("stat-y2").value = p.y;
    build();
  });

  // Rebuild on any change.
  const formulaInputs = ["stat-y", "stat-x", "stat-y2"];
  ["season", "position", "chart-type", "min-games", "min-attempts", "top-n", ...formulaInputs]
    .forEach((id) => {
      const node = el(id);
      const ev = node.tagName === "SELECT" ? "change" : "input";
      if (formulaInputs.includes(id)) node.addEventListener("focus", () => { state.formulaInput = node; });
      node.addEventListener(ev, () => {
        if (id === "chart-type") syncChartType();
        if (formulaInputs.includes(id)) el("qb-preset").value = "";
        build();
      });
    });

  build();
}

window.addEventListener("DOMContentLoaded", () => {
  init().catch((error) => setError(error.message || String(error)));
});
