"use strict";
// 集計JSON（data/）を読んでグラフを描く。個々の作品のデータは扱わない。

const DATA = "data/";
const KIND_ORDER = ["m", "w", "d", "q"];
const MAX_KW = 8;
const GENRE_TOP = 7;

const state = { site: null, kind: "m", level: "big_genre", kws: new Map(), cache: {}, index: null, meta: null };
const charts = {};

const $ = (s) => document.querySelector(s);
const css = (name) => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(name).trim();
const series = (i) => css(`--series-${i + 1}`);
const pct = (v, d = 1) => (v == null ? "–" : (v * 100).toFixed(d) + "%");

async function getJSON(path) {
  if (!state.cache[path]) {
    state.cache[path] = fetch(DATA + path, { cache: "no-cache" }).then((r) => {
      if (!r.ok) throw new Error(path + ": " + r.status);
      return r.json();
    });
  }
  return state.cache[path];
}

function chart(id) {
  if (!charts[id]) charts[id] = echarts.init(document.getElementById(id), null, { renderer: "svg" });
  return charts[id];
}

function baseOption(dates, yMax) {
  const text2 = css("--text-secondary");
  const grid = css("--grid");
  return {
    animation: false,
    textStyle: { fontFamily: "inherit", color: text2 },
    grid: { left: 48, right: 24, top: 40, bottom: 64 },
    xAxis: {
      type: "category", data: dates, boundaryGap: false,
      axisLine: { lineStyle: { color: grid } }, axisTick: { show: false },
      axisLabel: { color: text2, hideOverlap: true },
    },
    yAxis: {
      type: "value", min: 0, max: yMax,
      axisLabel: { color: text2, formatter: (v) => Math.round(v * 100) + "%" },
      splitLine: { lineStyle: { color: grid } },
    },
    tooltip: {
      trigger: "axis",
      backgroundColor: css("--surface-1"), borderColor: css("--border"),
      textStyle: { color: css("--text-primary"), fontSize: 12 },
      axisPointer: { type: "line", lineStyle: { color: text2 } },
      valueFormatter: (v) => pct(v),
    },
    legend: { top: 0, type: "scroll", textStyle: { color: css("--text-primary") }, icon: "roundRect" },
    dataZoom: [
      { type: "inside" },
      { type: "slider", height: 18, bottom: 12, borderColor: css("--border"), textStyle: { color: text2 } },
    ],
  };
}

function line(name, data, color) {
  return { name, type: "line", data, showSymbol: false, symbolSize: 8, connectNulls: false,
    lineStyle: { width: 2, color }, itemStyle: { color }, emphasis: { focus: "series" } };
}

function table(el, dates, cols) {
  const head = "<thead><tr><th>期間</th>" + cols.map((c) => `<th>${esc(c.name)}</th>`).join("") + "</tr></thead>";
  const rows = dates.map((d, i) => "<tr><td>" + d + "</td>" + cols.map((c) => `<td>${pct(c.data[i])}</td>`).join("") + "</tr>");
  el.innerHTML = "<table>" + head + "<tbody>" + rows.reverse().join("") + "</tbody></table>";
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

// ---- 各グラフ ----
async function drawGenre() {
  const g = await getJSON(`${state.site}/genre_${state.kind}.json`);
  const src = g[state.level];
  let names = Object.keys(src);
  let cols;
  if (names.length > GENRE_TOP + 1) {
    const top = names.slice(0, GENRE_TOP);
    const rest = names.slice(GENRE_TOP);
    const other = g.dates.map((_, i) => {
      let s = 0, any = false;
      for (const n of rest) if (src[n][i] != null) { s += src[n][i]; any = true; }
      return any ? Math.round(s * 1e4) / 1e4 : null;
    });
    cols = top.map((n) => ({ name: n, data: src[n] })).concat([{ name: "その他", data: other, other: true }]);
  } else {
    cols = names.map((n) => ({ name: n, data: src[n] }));
  }
  const surface = css("--surface-1");
  const opt = baseOption(g.dates, 1);
  opt.series = cols.map((c, i) => {
    const color = c.other ? css("--other") : series(i);
    return { name: c.name, type: "line", stack: "all", data: c.data, showSymbol: false,
      lineStyle: { width: 1, color: surface }, itemStyle: { color }, areaStyle: { color, opacity: 1 },
      emphasis: { focus: "series" } };
  });
  chart("chart-genre").setOption(opt, true);
  table($("#table-genre"), g.dates, cols);
}

async function drawKeywords() {
  const k = await getJSON(`${state.site}/keywords_${state.kind}.json`);
  const picker = $("#kw-picker");
  if (!k.top.length) {
    picker.innerHTML = "<span class='desc'>この期間のデータはまだありません。</span>";
    chart("chart-kw").clear();
    return;
  }
  // 選択中の語がこの期間にない場合は外す
  for (const w of [...state.kws.keys()]) if (!k.series[w]) state.kws.delete(w);
  if (!state.kws.size) k.top.slice(0, 5).forEach((t) => addKw(t.keyword));

  picker.innerHTML = "";
  for (const t of k.top) {
    const b = document.createElement("button");
    const on = state.kws.has(t.keyword);
    b.setAttribute("aria-pressed", on);
    if (on) b.style.setProperty("--sw", series(state.kws.get(t.keyword)));
    b.innerHTML = `<span class="dot"></span>${esc(t.keyword)}`;
    b.title = `全期間の平均 ${pct(t.mean)}`;
    b.onclick = () => {
      if (state.kws.has(t.keyword)) state.kws.delete(t.keyword);
      else if (state.kws.size < MAX_KW) addKw(t.keyword);
      drawKeywords();
    };
    picker.appendChild(b);
  }
  const opt = baseOption(k.dates);
  opt.series = [...state.kws.entries()].map(([w, slot]) => line(w, k.series[w], series(slot)));
  chart("chart-kw").setOption(opt, true);

  const rt = $("#table-rising");
  if (!k.rising.length) {
    rt.innerHTML = "<p class='desc'>比べられるだけの期間（24か月分）がまだありません。</p>";
    $("#rising-desc").textContent = "直近12か月の出現率の平均と、その前の12か月の平均の差が大きい語。";
  } else {
    const w = k.rising_window;
    $("#rising-desc").textContent =
      `直近12か月（${w.recent[0]}〜${w.recent[1]}）の出現率の平均と、その前の12か月（${w.prev[0]}〜${w.prev[1]}）の平均の差が大きい語。`;
    const max = Math.max(...k.rising.map((r) => r.diff));
    rt.innerHTML = "<table><thead><tr><th>キーワード</th><th>前の12か月</th><th>直近12か月</th><th>増えた幅</th></tr></thead><tbody>" +
      k.rising.map((r) => `<tr><td>${esc(r.keyword)}</td><td>${pct(r.prev)}</td><td>${pct(r.recent)}</td>` +
        `<td><span class="bar" style="width:${Math.max(2, (r.diff / max) * 80)}px"></span>+${(r.diff * 100).toFixed(1)}pt</td></tr>`).join("") +
      "</tbody></table>";
  }
}

function addKw(w) {
  const used = new Set(state.kws.values());
  for (let i = 0; i < MAX_KW; i++) if (!used.has(i)) { state.kws.set(w, i); return; }
}

async function drawFlags() {
  const f = await getJSON(`${state.site}/flags_${state.kind}.json`);
  const cols = ["tensei", "tenni"].map((k) => ({ name: f.labels[k], data: f.flags[k] }));
  const opt = baseOption(f.dates);
  opt.series = cols.map((c, i) => line(c.name, c.data, series(i)));
  chart("chart-flags").setOption(opt, true);
  table($("#table-flags"), f.dates, cols);
}

function drawMissing() {
  const m = state.meta.kinds[state.kind];
  const opt = baseOption(m.dates);
  opt.legend.show = false;
  opt.grid.top = 16;
  opt.series = [line("取得できない作品の割合", m.missing_by_period, css("--text-secondary"))];
  chart("chart-missing").setOption(opt, true);
  const latest = m.missing_by_period[m.missing_by_period.length - 1];
  const note = `ジャンル・キーワードは集計時点の作品情報で数えています。取得できない作品の割合：全期間 ${pct(m.missing_rate)}（最新の回 ${pct(latest)}）。`;
  document.querySelectorAll(".js-note").forEach((el) => (el.textContent = note));
}

async function drawAll() {
  state.meta = await getJSON(`${state.site}/meta.json`);
  const kinds = KIND_ORDER.filter((k) => state.meta.kinds[k]);
  if (!kinds.includes(state.kind)) state.kind = kinds[0];
  const seg = $("#kind");
  seg.innerHTML = "";
  for (const k of KIND_ORDER) {
    const info = state.meta.kinds[k];
    const b = document.createElement("button");
    b.textContent = info ? info.label : { m: "月間", w: "週間", d: "日間", q: "四半期" }[k];
    b.disabled = !info;
    b.setAttribute("aria-pressed", k === state.kind);
    b.onclick = () => { state.kind = k; drawAll(); };
    seg.appendChild(b);
  }
  const info = state.meta.kinds[state.kind];
  $("#updated").textContent = `${info.label}：${info.first}〜${info.last}（${info.periods}回分）・データ最終日 ${state.meta.latest}`;
  if (state.meta.source) $("#source").textContent = state.meta.source;
  drawMissing();
  await Promise.all([drawGenre(), drawKeywords(), drawFlags()]);
}

async function main() {
  state.index = await getJSON("index.json");
  const sel = $("#site");
  for (const s of state.index.sites) sel.add(new Option(s.label, s.site));
  sel.parentElement.hidden = state.index.sites.length < 2;
  state.site = state.index.sites[0]?.site;
  sel.onchange = () => { state.site = sel.value; state.kws.clear(); drawAll(); };
  document.querySelectorAll("#genre-level button").forEach((b) => {
    b.onclick = () => {
      state.level = b.dataset.v;
      document.querySelectorAll("#genre-level button").forEach((x) => x.setAttribute("aria-pressed", x === b));
      drawGenre();
    };
  });
  if (!state.site) { $("#updated").textContent = "データを準備中です。"; return; }
  await drawAll();
  window.addEventListener("resize", () => Object.values(charts).forEach((c) => c.resize()));
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawAll);
}

main().catch((e) => { console.error(e); $("#updated").textContent = "データを読み込めませんでした。"; });
