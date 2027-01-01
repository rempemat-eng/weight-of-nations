/* The Weight of Nations: map, globe, bubble chart, table and country profiles.

   Data: everything is read from data/ (written by scripts/, never by hand; see MAINTAINING.md).
     countries.json, world.json, flags.json   loaded before anything is drawn
     regions/, trade.json, timezones.json, estimates.json, indicators.json   loaded afterwards, each by its own section

   How the file hangs together:
     state     the one record of what is on screen; set...() functions change it and call refresh()
     snap()    one year's figures for every country; the only place figures are derived
     LENS      one entry per indicator; nothing else lists the indicators

   Sections, in order (search for the name between dashes):
     small helpers | numbers and words | data access | the indicators | map | globe | highlighting | tooltip |
     regions within a country | fun facts | style | more indicators | estimates | time zones | fresh figures | trade | legend | small charts |
     panel | table | bubbles | sources dialog | state changes | search | go */
(function () {
"use strict";

/* ---------- small helpers ---------- */
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const SVGNS = "http://www.w3.org/2000/svg";
function fill(e, attrs, kids) {
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") e.setAttribute("class", v);
    else if (k === "text") e.textContent = v;
    else if (k === "style") e.style.cssText = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(4)) { if (kid == null || kid === false) continue; e.append(kid.nodeType ? kid : document.createTextNode(String(kid))); }
  return e;
}
const h = (tag, attrs, ...kids) => fill(document.createElement(tag), attrs, kids);
const sv = (tag, attrs, ...kids) => fill(document.createElementNS(SVGNS, tag), attrs, kids);
function linkBtn(label, fn, title) {
  const e = h("span", {class: "linkish", role: "button", tabindex: "0", title}, label);
  e.addEventListener("click", fn);
  e.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(ev); } });
  return e;
}

/* ---------- numbers and words ---------- */
const nf = (v, d = 0) => v.toLocaleString("en-GB", {maximumFractionDigits: d, minimumFractionDigits: d});
function sig(v, n = 3, trim) {
  if (!v) return "0";
  const p = Math.floor(Math.log10(Math.abs(v))), d = Math.max(0, n - 1 - p);
  return Number(v.toFixed(d)).toLocaleString("en-GB", {maximumFractionDigits: d, minimumFractionDigits: trim ? 0 : d});
}
const fmtPop = (v, long) => v >= 1e9 ? sig(v / 1e9) + (long ? " billion" : "B") : v >= 1e6 ? sig(v / 1e6) + (long ? " million" : "M") : v >= 1e4 ? (long ? nf(v) : sig(v / 1e3) + "k") : nf(v);
const fmtUSD = (v, long) => "$" + (v >= 1e12 ? sig(v / 1e12) + (long ? " trillion" : "T") : v >= 1e9 ? sig(v / 1e9) + (long ? " billion" : "B") : v >= 1e6 ? sig(v / 1e6) + (long ? " million" : "M") : nf(v));
const fmtPc = v => "$" + nf(Number(v.toPrecision(3)));
const two = v => Number(v.toPrecision(2));
const estUSD = v => { v = two(v); const b = v >= 1e9, x = v / (b ? 1e9 : 1e6); return "$" + nf(x, x < 10 && x % 1 ? 1 : 0) + (b ? "B" : "M"); };
const estPc = v => "$" + nf(two(v));
const span2 = (a, f) => `${f(a[0])} to ${f(a[1])}`;
const fmtTick = v => v >= 10000 ? "$" + Number((v / 1000).toPrecision(3)) + "k" : fmtPc(v);
const fmtShare = p => p < 0.001 ? "<0.001%" : (p >= 1 ? sig(p, 3) : sig(p, 2)) + "%";
const fmtX = r => (r >= 10 ? sig(r, 2) : r >= 2 ? r.toFixed(1) : r >= 0.1 ? r.toFixed(2) : sig(r, 2)) + "×";
const fmtGr = v => (v > 0.04 ? "+" : v < -0.04 ? "−" : "") + Math.abs(v).toFixed(1) + "%";
const ordinal = n => { const s = ["th", "st", "nd", "rd"], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };
const norm = s => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
const fmtDate = iso => { const d = new Date(iso + "T00:00:00Z"); return isNaN(d) ? iso : d.toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric", timeZone: "UTC"}); };

const SHARE = [0.01, 0.05, 0.25, 1, 3, 10], PCB = [1 / 8, 1 / 4, 1 / 2, 1, 2, 4, 8], GRB = [-6, -3, 0, 3, 6];
const state = {ds: "wb", i: -1, lens: "pop", sel: null, base: "world", dir: "top", view: "map", sort: null, tab: "overview", note: false, reg: null, rsort: "pc", tflow: "x", tz: false};
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
/* Borders that show on any colour: a dark line around light fills and a light line around dark ones.
   tint() sets a shape's fill and, through the CSS variables --e and --es, the matching border and the
   stronger outline used when the shape is hovered or selected. */
const lightFill = new Map();
function isLight(v) {
  if (!lightFill.has(v)) {
    const txt = getComputedStyle(document.documentElement).getPropertyValue(v.slice(4, -1)).trim(), ok = /^oklch\(\s*([\d.]+)/.exec(txt), c = ok ? null : d3.color(txt);
    lightFill.set(v, (ok ? +ok[1] : c ? d3.lab(c).l / 100 : .5) > .6);
  }
  return lightFill.get(v);
}
const tint = (el, fill) => { const light = isLight(fill); el.style.fill = fill; el.style.setProperty("--e", light ? "var(--edge-d)" : "var(--edge-l)"); el.style.setProperty("--es", light ? "var(--mark-d)" : "var(--mark-l)"); };
const stacked = matchMedia("(max-width: 980px)");
const framed = (() => { try { return window.top !== window.self; } catch (e) { return true; } })();

Promise.all(["data/countries.json", "data/world.json", "data/flags.json"].map(u => fetch(u).then(r => { if (!r.ok) throw new Error(u + " " + r.status); return r.json(); })))
  .then(([countries, topo, flags]) => {
    const boot = saved => start(countries, topo, flags, saved || {});
    if (window.claude?.hot?.ready) window.claude.hot.ready(boot); else boot(window.claude?.hot?.data);
  })
  .catch(err => { $("#insight .lead").textContent = "The atlas data did not load."; $("#insight .sub").textContent = "Reload the page to try again. (" + err.message + ")"; });

if (!framed && "serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
  const link = h("link", {rel: "manifest", href: "manifest.webmanifest"}); document.head.append(link);
  window.addEventListener("load", () => { navigator.serviceWorker.register("sw.js").catch(() => {}); });
}

function start(countries, topo, FLAGS, saved) {
  const W = countries[0], ALL = countries.slice(1), byIso = new Map(ALL.map(c => [c.iso, c]));
  const PLACES = ALL.filter(c => !c.union);
  for (const c of PLACES) c.search = norm([c.name, c.official, c.capital, c.iso, c.iso2].filter(Boolean).join("|"));
  const HY = W.hist.years;
  const growth = (gdp, years, hy) => gdp.map((v, j) => j === 0 || v == null || gdp[j - 1] == null || (hy && (hy[j] || hy[j - 1])) ? null : (Math.pow(v / gdp[j - 1], 1 / (years[j] - years[j - 1])) - 1) * 100);
  for (const c of ALL) if (c.h) c.h.gr = growth(c.h.gdp, HY, c.h.hy);
  const DS = {
    wb: {id: "wb", years: d3.range(W.years[0], W.years[1] + 1), wPop: W.pop, wGdp: W.gdp, wGr: W.gr, wPpp: W.ppp || null, tol: 5, ser: c => c.pop ? c : null, units: "current US$"},
    mp: {id: "mp", years: HY, wPop: W.hist.pop, wGdp: W.hist.gdp, wGr: growth(W.hist.gdp, HY), tol: 0, ser: c => c.h || null, units: "2011 $ at purchasing power"}
  };
  if (saved.ds && DS[saved.ds]) state.ds = saved.ds;
  let D = DS[state.ds];
  const nearest = (years, y) => { let b = 0; years.forEach((v, j) => { if (Math.abs(v - y) < Math.abs(years[b] - y)) b = j; }); return b; };
  state.i = Number.isFinite(saved.year) ? nearest(D.years, saved.year) : D.years.length - 1;
  if (saved.sel && byIso.has(saved.sel) && !(byIso.get(saved.sel).union && state.ds === "wb")) state.sel = saved.sel;
  if (["map", "globe", "bubbles", "table"].includes(saved.view)) state.view = saved.view;
  try { state.style = saved.style || localStorage.getItem("won-style") || "modern"; } catch (e) { state.style = saved.style || "modern"; }
  if (state.style !== "antique") state.style = "modern";
  window.claude?.hot?.snapshot?.(() => ({ds: state.ds, year: D.years[state.i], lens: state.lens, sel: state.sel, view: state.view, style: state.style}));
  $("#tagline").textContent = `Where the world's people live and where its output is made, country by country, ${HY[0]} to ${W.years[1]}`;

  /* ---------- data access ---------- */
  function at(d, s, key, i) {
    const arr = s[key]; if (!arr) return null;
    if (arr[i] != null) { const y = (s.hy && s.hy[i]) || d.years[i]; return {v: arr[i], y, old: y !== d.years[i], j: i}; }
    if (key === "gr" || !d.tol) return null;
    for (let k = 1; k <= d.tol && i - k >= 0; k++) if (arr[i - k] != null) return {v: arr[i - k], y: d.years[i - k], old: true, j: i - k};
    return null;
  }
  const snaps = {wb: new Map(), mp: new Map()}; let EST = null, MORE = null;
  function snap(i = state.i, d = D) {
    const cache = snaps[d.id]; if (cache.has(i)) return cache.get(i);
    const wPc = j => d.wGdp[j] * 1e6 / d.wPop[j], m = new Map(), ents = [], through = [];
    for (const c of ALL) {
      const s = d.ser(c); if (!s) continue;
      if (s.via && s.via[i]) { through.push([c, s.via[i]]); continue; }
      const o = {c, pop: at(d, s, "pop", i), gdp: at(d, s, "gdp", i), gr: at(d, s, "gr", i), ppp: d.wPpp ? at(d, s, "ppp", i) : null, prel: null, popShare: null, gdpShare: null, pc: null, rel: null, via: null};
      if (o.ppp && d.wPpp[o.ppp.j]) o.prel = o.ppp.v / d.wPpp[o.ppp.j];
      if (c.union && !o.pop && !o.gdp) continue;
      const E = d.id === "wb" && EST && EST.countries[c.iso], yr = d.years[i];
      if (E && yr >= E.year - 1 && yr <= E.year + d.tol && (!o.gdp || Math.abs(yr - E.year) < Math.abs(yr - o.gdp.y))) {
        const j = d.years.indexOf(E.year), wg = d.wGdp[j], p = s.pop[j], mid = Math.sqrt(E.gdp[0] * E.gdp[1]), per = v => v * 1e6 / p;
        o.gdp = null;
        o.est = {E, year: E.year, gdp: E.gdp.map(v => v * 1e6), share: E.gdp.map(v => v / wg * 100), shareMid: mid / wg * 100, pc: p ? E.gdp.map(per) : null, rel: p ? E.gdp.map(v => per(v) / wPc(j)) : null, pcMid: p ? per(mid) : null, relMid: p ? per(mid) / wPc(j) : null};
      }
      if (o.pop) o.popShare = o.pop.v / d.wPop[o.pop.j] * 100;
      if (o.gdp) { o.gdpShare = o.gdp.v / d.wGdp[o.gdp.j] * 100; const p = s.pop[o.gdp.j]; if (p) { o.pc = o.gdp.v * 1e6 / p; o.rel = o.pc / wPc(o.gdp.j); } }
      if (MORE && d.id === "wb" && c.x) for (const q of MORE.list) o[q.key] = at(d, c.x, q.key, i);
      m.set(c.iso, o); if (o.pop || o.gdp) ents.push(o);
    }
    for (const [c, u] of through) { const uo = m.get(u); if (uo) m.set(c.iso, Object.assign({}, uo, {c, via: uo.c})); }
    const rank = {};
    for (const k in LENS) {
      const f = LENS[k].raw;
      const list = ents.filter(o => f(o) != null).sort((a, b) => f(b) - f(a));
      rank[k] = {list, f, r: new Map(list.map((o, j) => [o.c.iso, j + 1]))};
    }
    const S = {d, i, year: d.years[i], prev: i > 0 ? d.years[i - 1] : null, m, ents, rank, wPop: d.wPop[i], wGdp: d.wGdp[i] * 1e6, wPc: wPc(i), wPpp: d.wPpp ? d.wPpp[i] : null, wGr: d.wGr[i],
      cover: d3.sum(ents, o => o.pop ? o.pop.v : 0) / d.wPop[i], now: d.id === "wb" && i === d.years.length - 1};
    cache.set(i, S); return S;
  }
  const selPc = S => { const o = state.sel && S.m.get(state.sel); return o && o.pc ? o.pc : null; };
  /* ---------- the indicators ----------
     Everything the app needs to know about an indicator ("lens") is in its entry here. To add one: put its yearly series in
     data/countries.json (scripts/build_data.py), compute its value per country in snap() above, then add an entry below.
       name, short   button label, and a shorter one for phones
       hint          tooltip on the button
       only          set to "wb" or "mp" if the indicator exists in one period only; fallback is the lens to switch to
       pre, breaks   colour ramp (CSS variables --<pre>0, --<pre>1, ...) and the class limits between its steps
       val(o, S)     the number the map colours by, for one country's snapshot o
       raw(o)        the number rankings and the table sort by
       fmt(o)        that number as text, for the ranking list
       bar(o)        colour of its bar in the ranking list
       top           headings of the ranking list, highest first and lowest first
       est           true if hand-entered estimate ranges (sources/estimates.json) should be drawn for it
       legend(S, ttl, mp, early)   writes the legend heading into ttl and returns {ticks, note} */
  const TIMES = ["⅛×", "¼×", "½×", "1×", "2×", "4×", "8×"];
  const LENS = {
    pop: {
      name: "Population", short: "People", pre: "p", breaks: SHARE,
      val: o => o.popShare, raw: o => o.pop ? o.pop.v : null, fmt: o => fmtPop(o.pop.v), bar: () => "var(--people)", top: ["Largest populations", "Smallest populations"],
      legend(S, ttl, mp, early) {
        ttl.append(`Population in ${S.year}, as a share of the world's ${fmtPop(S.wPop, true)}`);
        return {ticks: SHARE.map(b => [b + "%", fmtPop(b / 100 * S.wPop)]),
          note: (mp ? "Maddison Project Database 2023." : "Class limits are fixed shares of the world total, so any two years compare like for like.") + " Country sizes are true to area (Equal Earth projection)." + early};
      }
    },
    gdp: {
      name: "GDP", pre: "g", breaks: SHARE, est: true,
      val: o => o.gdpShare != null ? o.gdpShare : o.est ? o.est.shareMid : null, raw: o => o.gdp ? o.gdp.v : null, fmt: o => fmtUSD(o.gdp.v * 1e6), bar: () => "var(--output)", top: ["Largest economies", "Smallest economies"],
      legend(S, ttl, mp, early) {
        ttl.append(`${gdpName()} in ${S.year}, as a share of the world's ${fmtUSD(S.wGdp, true)}`);
        return {ticks: SHARE.map(b => [b + "%", fmtUSD(b / 100 * S.wGdp)]),
          note: (mp ? "Maddison Project Database 2023, in 2011 dollars adjusted for what money buys in each country, so shares differ from the market-rate view since 1960." : "Current US dollars at market exchange rates. The class limits match the population map, so switching between the two shows where people and output part ways.") + early};
      }
    },
    pc: {
      name: "GDP per person", short: "Per person", hint: "Output per person in US dollars at market exchange rates", pre: "d", breaks: PCB, est: true,
      val(o, S) {
        const pc = o.pc != null ? o.pc : o.est ? o.est.pcMid : null; if (pc == null) return null;
        return state.base === "sel" && selPc(S) ? pc / selPc(S) : o.pc != null ? o.rel : o.est.relMid;
      },
      raw: o => o.pc, fmt: o => fmtPc(o.pc), bar: () => "var(--d6)", top: ["Highest GDP per person", "Lowest GDP per person"],
      legend(S, ttl, mp, early) {
        const sp = selPc(S), o = state.sel && S.m.get(state.sel), base = state.base === "sel" && sp ? sp : S.wPc;
        ttl.append(`GDP per person in ${S.year}, relative to`);
        ttl.append(h("span", {class: "seg"},
          h("button", {type: "button", "aria-pressed": String(base === S.wPc), onclick: () => { state.base = "world"; refresh(); }}, `World average ${fmtPc(S.wPc)}`),
          sp ? h("button", {type: "button", "aria-pressed": String(base !== S.wPc), onclick: () => { state.base = "sel"; refresh(); }}, `${(o.via || o.c).name} ${fmtPc(sp)}`) : null));
        if (!sp) ttl.append(h("span", {class: "hint"}, "Select a country to measure the world against it"));
        return {ticks: PCB.map((b, j) => [TIMES[j], fmtTick(b * base)]),
          note: "Against the world average, a country's ratio is its share of world GDP divided by its share of world population." + (mp ? " In 2011 dollars at purchasing power." : "") + early};
      }
    },
    ppp: {
      name: "Buying power", hint: "What the average income buys at local prices (GDP per person at purchasing power parity)", pre: "d", breaks: PCB,
      only: "wb", fallback: "pc", gone: "Since 1820, GDP per person is already measured at purchasing power",
      val: o => o.prel, raw: o => o.ppp ? o.ppp.v : null, fmt: o => fmtPc(o.ppp.v), bar: () => "var(--d6)", top: ["Highest buying power per person", "Lowest buying power per person"],
      legend(S, ttl) {
        ttl.append(S.wPpp ? `What the average income buys in ${S.year}: GDP per person at local prices, against the world average of ${fmtPc(S.wPpp)}` : `Buying power: these figures start in 1990. Move the year forward to see them.`);
        return {ticks: PCB.map((b, j) => [TIMES[j], S.wPpp ? fmtTick(b * S.wPpp) : ""]),
          note: "Purchasing power parity converts each country's income at the prices people pay at home, not at the exchange rate, so a dollar counts for more where living is cheap. Figures are in international dollars, where one dollar buys what it buys in the United States. World Bank, with IMF estimates for the latest years."};
      }
    },
    gr: {
      name: "Growth", pre: "r", breaks: GRB,
      val: o => o.gr ? o.gr.v : null, raw: o => o.gr ? o.gr.v : null, fmt: o => fmtGr(o.gr.v), bar: o => o.gr.v < 0 ? "var(--r1)" : "var(--r4)", top: ["Fastest growing", "Fastest shrinking"],
      legend(S, ttl, mp, early) {
        ttl.append(S.prev != null && S.year - S.prev > 1 ? `Average yearly growth in real GDP, ${S.prev} to ${S.year}` : `Real GDP growth in ${S.year}`);
        return {ticks: GRB.map(b => [(b > 0 ? "+" : b < 0 ? "−" : "") + Math.abs(b) + "%", ""]),
          note: (mp ? "Change in GDP at constant 2011 prices, from the Maddison Project Database." : "Annual change in GDP at constant prices.") + early};
      }
    }
  };
  const isLens = k => Object.prototype.hasOwnProperty.call(LENS, k);
  if (isLens(saved.lens)) state.lens = saved.lens;
  const bootLens = state.lens, bootAsk = [saved.lens].concat(location.hash.slice(1).toLowerCase().split("-"));
  /* the indicator buttons are made from the registry, so a new entry gets its button by itself;
     entries from data/indicators.json (marked 'more') go into a menu after the buttons, under their group */
  function buildLens() {
    const all = Object.entries(LENS), kids = all.filter(([, L]) => !L.more).map(([k, L]) => h("button", {type: "button", "data-lens": k, "aria-pressed": "false"}, L.short ? [h("i", {class: "lg"}, L.name), h("i", {class: "sm"}, L.short)] : L.name));
    const groups = d3.group(all.filter(([, L]) => L.more), ([, L]) => L.more.group);
    if (groups.size) kids.push(h("select", {id: "lensMore", "aria-label": "More indicators", onchange: e => { if (e.target.value) setLens(e.target.value); }},
      h("option", {value: ""}, "More…"), [...groups].map(([g, list]) => h("optgroup", {label: g}, list.map(([k, L]) => h("option", {value: k}, L.name))))));
    $("#lens").replaceChildren(...kids);
  }
  buildLens();
  function syncLens() {
    if (LENS[state.lens].only && LENS[state.lens].only !== D.id) state.lens = LENS[state.lens].fallback;
    const menu = $("#lensMore");
    if (menu) { const on = !!LENS[state.lens].more; menu.value = on ? state.lens : ""; menu.classList.toggle("on", on); menu.disabled = D.id !== "wb"; menu.title = menu.disabled ? "These indicators start in 1960" : "Health, people, development and environment"; }
    for (const b of $$("#lens button")) { const L = LENS[b.dataset.lens], off = !!L.only && L.only !== D.id; b.setAttribute("aria-pressed", String(b.dataset.lens === state.lens)); b.disabled = off; b.title = off ? L.gone : L.hint || ""; }
  }
  const klass = (o, S) => { const L = LENS[state.lens], v = o ? L.val(o, S) : null; return v == null ? -1 : d3.bisectRight(L.breaks, v); };
  const colour = k => k < 0 ? null : `var(--${LENS[state.lens].pre}${k})`;
  const flagCache = new Map();
  function flag(c, cls) {
    const svg = c && c.iso2 && FLAGS[c.iso2];
    if (!svg) return h("span", {class: "flag " + (cls || "")});
    if (!flagCache.has(c.iso2)) flagCache.set(c.iso2, "data:image/svg+xml," + encodeURIComponent(svg));
    return h("img", {class: "flag " + (cls || ""), src: flagCache.get(c.iso2), alt: "", width: 24, height: 16});
  }
  const estimate = (c, key, y) => D.id === "wb" && c.src && c.src[key] != null && y >= c.src[key] ? "IMF estimate" : null;
  const leAt = (c, year) => { if (!c.le) return null; const j = Math.min(year - W.years[0], c.le.length - 1); if (j < 0) return null; for (let k = 0; k <= 5 && j - k >= 0; k++) if (c.le[j - k] != null) return c.le[j - k]; return null; };
  const growthName = S => S.d.id === "mp" && S.prev != null && S.year - S.prev > 1 ? `Yearly growth since ${S.prev}` : "Real growth";
  const gdpName = () => D.id === "mp" ? "GDP at purchasing power" : "GDP";

  /* ---------- map ---------- */
  const mapbox = $("#mapbox"), svg = d3.select("#map"), tip = $("#tip");
  /* the stage: two tiles of stars from a fixed seed, so the sky is the same on every visit; they drift a little as the globe turns */
  const starsEl = $("#stars");
  (() => {
    let seed = 18201960; const rnd = () => (seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296;
    const tile = (size, n, lo, hi) => {
      const cv = document.createElement("canvas"), x = cv.getContext("2d"); cv.width = cv.height = size * 2; x.scale(2, 2);
      for (let k = 0; k < n; k++) { const tint = rnd(); x.globalAlpha = .3 + rnd() * .7; x.fillStyle = tint < .16 ? "#bcd2ff" : tint < .26 ? "#ffe6c4" : "#fff"; x.beginPath(); x.arc(2 + rnd() * (size - 4), 2 + rnd() * (size - 4), lo + rnd() ** 3 * (hi - lo), 0, 7); x.fill(); }
      return `url(${cv.toDataURL()})`;
    };
    try { starsEl.style.backgroundImage = tile(430, 64, .35, 1.3) + "," + tile(610, 110, .25, .75); starsEl.style.backgroundSize = "430px 430px,610px 610px"; } catch (e) {}
  })();
  const starShift = (x, y) => { starsEl.style.backgroundPosition = `${x.toFixed(1)}px ${y.toFixed(1)}px,${(x * .5).toFixed(1)}px ${(y * .5).toFixed(1)}px`; };
  const feats = topojson.feature(topo, topo.objects.countries).features;
  const flat = d3.geoEqualEarth().rotate([-10, 0]), orb = d3.geoOrthographic();
  let projection = flat; const path = d3.geoPath(projection);
  svg.append("defs").html('<radialGradient id="gShade" cx="36%" cy="30%" r="78%"><stop offset="0" class="s0"/><stop offset=".55" class="s1"/><stop offset="1" class="s2"/></radialGradient><radialGradient id="gHalo"><stop offset=".9" class="h0"/><stop offset="1" class="h1"/></radialGradient>');
  const g = svg.append("g");
  const halo = g.append("circle").attr("class", "halo").attr("fill", "url(#gHalo)");
  const sphere = g.append("path").attr("class", "sphere"), grat = g.append("path").attr("class", "grat");
  const gLand = g.append("g"), gReg = g.append("g"), gDots = g.append("g"), gSea = g.append("g"), gLabels = g.append("g");
  const shade = g.append("circle").attr("class", "shade").attr("fill", "url(#gShade)");
  /* the antique style's compass roses: drawn once in their own small units, then moved and scaled with the map (styles.css shows them only in that style) */
  const roseMarkup = (() => {
    let s = '<circle r="10.5" class="rr"/><circle r="8.2" class="rr"/>';
    for (const [every, len, w] of [[1, 4.2, .8], [2, 7, 1.3], [4, 10, 1.7]]) for (let k = 0; k < 16; k += every) s += `<path class="rp" transform="rotate(${k * 22.5})" d="M0,${-len}L${w},0L0,${len * .12}L${-w},0Z"/>`;
    return s + '<circle r="1.3" class="rc"/><text class="rn" y="-12">N</text>';
  })();
  const roses = [[-150, 42], [-22, -42], [88, -45]].map(ll => ({ll, el: gSea.append("g").attr("class", "rose").html(roseMarkup).node()}));
  const OCEANS = [["Pacific Ocean", -128, -18], ["Pacific Ocean", 162, 22], ["Atlantic Ocean", -40, 30], ["Atlantic Ocean", -14, -24], ["Indian Ocean", 78, -26], ["Southern Ocean", 40, -58]];
  const seaLabels = OCEANS.map(([t, lon, lat]) => ({lon, lat, el: gSea.append("text").attr("class", "ocean").text(t)}));
  const allShapes = [], mainPoly = new Map(), shapesOf = new Map();
  for (const f of feats) {
    const iso = f.properties.iso, rec = iso && byIso.get(iso);
    const el = gLand.append("path").attr("class", "ctry" + (rec ? "" : " inert")).node();
    if (rec) { el.dataset.iso = iso; if (!shapesOf.has(iso)) shapesOf.set(iso, []); shapesOf.get(iso).push(el); }
    else el.dataset.name = ({"N. Cyprus": "Northern Cyprus", "Indian Ocean Ter.": "Indian Ocean Territories"})[f.properties.name] || f.properties.name;
    allShapes.push({f, el, iso: rec ? iso : null});
    if (rec) {
      const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
      for (const p of polys) { const poly = {type: "Polygon", coordinates: p}, a = d3.geoArea(poly), cur = mainPoly.get(iso); if (!cur || a > cur.a) mainPoly.set(iso, {a, poly}); }
    }
  }
  const labels = PLACES.filter(c => mainPoly.has(c.iso) && c.iso !== "ATA").map(c => ({iso: c.iso, n: c.name.length, el: gLabels.append("text").attr("class", "clabel").text(c.name).node(), w: 0, h: 0, ok: false}));
  const dots = [];
  let Wd = 0, Hd = 0, zk = 1;
  const zoom = d3.zoom().scaleExtent([1, 80])
    .filter(e => { if (e.type === "wheel") return !stacked.matches || e.ctrlKey || e.metaKey; if (e.type === "touchstart") return !stacked.matches || e.touches.length > 1 || zk > 1.01; return !e.button; })
    .on("zoom", e => { g.attr("transform", e.transform); zk = e.transform.k; onZoom(); });
  svg.call(zoom).on("dblclick.zoom", null);

  /* ---------- globe: the same shapes on an orthographic projection, turned by dragging ---------- */
  const RADN = Math.PI / 180, HOME = [-10, -18], GRAT = d3.geoGraticule().step([15, 15]).precision(5)(), clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  /* zoom.transform does not apply the pan limits that dragging obeys, so a view set in code could slide the flat map half out of its box
     (empty sky on one side, land cut off on the other, and a jump at the next touch). inBox() pulls such a view back: along each axis the
     world (its outline is kept in worldBox by the layout) is centred while it is smaller than the box, and otherwise has to cover the box
     but for a 12-pixel margin */
  let worldBox = null;
  const inBox = t => {
    const b = worldBox || [[0, 0], [Wd, Hd]], fit = (v, size, lo, hi) => t.k * (hi - lo) <= size ? (size - t.k * (lo + hi)) / 2 : clamp(v, Math.max(size * (1 - t.k), size - t.k * hi - 12), Math.min(0, 12 - t.k * lo));
    return d3.zoomIdentity.translate(fit(t.x, Wd, b[0][0], b[1][0]), fit(t.y, Hd, b[0][1], b[1][1])).scale(t.k);
  };
  let mode = "flat", rot = HOME.slice(), gk = 1, gBase = 100, lo = false, geo = null, gRaf = 0, gFast = false, ptMs = 0.001, hold = null;
  const tally = f => { let n = 0; const walk = c => { if (typeof c[0] === "number") n++; else c.forEach(walk); }; if (f.geometry) walk(f.geometry.coordinates); return n; };
  /* each shape gets two lighter copies of its outline: a medium one that is indistinguishable until zoomed in, and a
     coarse one for slower devices while the globe is moving. It also gets a centre and a reach, so that shapes on
     the far side or outside the window are skipped altogether. */
  function loRes() {
    if (lo) return; lo = true;
    const pre = topojson.presimplify(topo);
    const flatArea = ring => { let a = 0; for (let j = 1; j < ring.length; j++) a += ring[j - 1][0] * ring[j][1] - ring[j][0] * ring[j - 1][1]; return Math.abs(a) / 2; };
    const level = (share, speck) => {
      const cut = topojson.simplify(pre, topojson.quantile(pre, share)), fs = topojson.feature(cut, cut.objects.countries).features;
      for (const f of fs) { if (!f.geometry) continue; const polys = (f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates).filter(q => flatArea(q[0]) > speck); f.geometry = {type: "MultiPolygon", coordinates: polys}; }
      return fs;
    };
    const coarse = level(0.05, 0.3), medium = level(0.25, 0.004);
    allShapes.forEach((sh, j) => {
      sh.lod = [coarse[j], medium[j], sh.f]; sh.n = sh.lod.map(tally);
      const ref = sh.n[0] > 3 ? coarse[j] : sh.n[1] > 3 ? medium[j] : sh.f;
      let c = d3.geoCentroid(ref); if (!isFinite(c[0]) || !isFinite(c[1])) c = d3.geoCentroid(sh.f);
      let reach = 0; const walk = q => { if (typeof q[0] === "number") { const d = d3.geoDistance(c, q); if (d > reach) reach = d; } else q.forEach(walk); };
      if (sh.f.geometry) walk(ref.geometry.coordinates);
      sh.gc = c; sh.gr = reach + 0.03; sh.had = true;
    });
  }
  /* where each place sits on the sphere and how large it is, in radians */
  function geoStats() {
    if (geo) return geo; geo = new Map();
    for (const c of PLACES) {
      const mp = mainPoly.get(c.iso);
      if (mp) { const ll = d3.geoCentroid(mp.poly), b = d3.geoBounds(mp.poly); let dl = b[1][0] - b[0][0]; if (dl < 0) dl += 360;
        geo.set(c.iso, {ll, ang: Math.sqrt(mp.a), w: dl * Math.cos((b[0][1] + b[1][1]) / 2 * RADN) * RADN, h: (b[1][1] - b[0][1]) * RADN, ok: d3.geoContains(mp.poly, ll)}); }
      else if (c.lat != null) geo.set(c.iso, {ll: [c.lng, c.lat], ang: 0, w: 0, h: 0, ok: false});
    }
    return geo;
  }
  function drawGlobe(fast) {
    const R = gBase * gk, centre = [-rot[0], -rot[1]], near = (ll, lim) => d3.geoDistance(ll, centre) < lim;
    const view = Math.asin(Math.min(1, Math.hypot(Wd, Hd) / 2 / R)), pts = [0, 0, 0];
    loRes(); orb.rotate(rot).scale(R);
    for (const sh of allShapes) { sh.on = d3.geoDistance(sh.gc, centre) - sh.gr < view; if (sh.on) for (let v = 0; v < 3; v++) pts[v] += sh.n[v]; }
    let lv = R >= 800 ? 2 : 1; if (fast) while (lv > 0 && pts[lv] * ptMs > 9) lv--;
    const light = lv, t0 = performance.now();
    halo.attr("cx", Wd / 2).attr("cy", Hd / 2).attr("r", R * 1.06); shade.attr("cx", Wd / 2).attr("cy", Hd / 2).attr("r", R);
    sphere.attr("d", path({type: "Sphere"})); grat.attr("d", path(GRAT));
    let done = 0;
    for (const sh of allShapes) {
      if (sh.on) { sh.el.setAttribute("d", path(sh.lod[lv]) || ""); sh.had = true; done += sh.n[lv]; }
      else if (sh.had) { sh.el.setAttribute("d", ""); sh.had = false; }
    }
    if (done > 3000) ptMs = ptMs * 0.6 + (performance.now() - t0) / done * 0.4;
    drawRegions(fast && lv < 2); drawFlows(); if (pings.length) drawPings(); if (state.tz) drawNight();
    starShift(-rot[0] * 1.2, rot[1] * 1.2);
    for (const d of dots) { const on = d.ang * R < 5.5 && near(d.ll, 1.2); d.el.style.display = on ? "" : "none"; if (on) { const q = orb(d.ll); d.el.setAttribute("cx", q[0]); d.el.setAttribute("cy", q[1]); } }
    for (const l of labels) { const s = geo.get(l.iso), on = !!s && s.ok && s.w * R > l.n * 7.3 + 10 && s.h * R > 16 && near(s.ll, 1.1); l.el.style.display = on ? "" : "none"; if (on) { const q = orb(s.ll); l.el.setAttribute("x", q[0]); l.el.setAttribute("y", q[1]); } }
    /* the antique lettering is widely spaced, so ocean names are kept away from the globe's edge and sized to the globe */
    const old = state.style === "antique";
    for (const s of seaLabels) { const on = gk < 4 && near([s.lon, s.lat], old ? .55 : 1); s.el.style("display", on ? null : "none").style("font-size", (old ? Math.max(7.5, Math.min(13, R / 24)) : 13) + "px"); if (on) { const q = orb([s.lon, s.lat]); s.el.attr("x", q[0]).attr("y", q[1]); } }
    if (old) {
      for (const o of roses) { const on = near(o.ll, 1.15); o.el.style.visibility = on ? "" : "hidden"; if (on) { const q = orb(o.ll); o.el.setAttribute("transform", `translate(${q[0]},${q[1]}) scale(${R / 95})`); } }
    }
    svg.node().__drawMs = performance.now() - t0; svg.node().__light = light;
  }
  const queueGlobe = fast => { gFast = fast; if (!gRaf) gRaf = requestAnimationFrame(() => { gRaf = 0; drawGlobe(gFast); }); };
  /* one finger or the mouse turns the globe; the wheel or a pinch changes its size */
  const grip = e => { const pts = d3.pointers(e, svg.node()); return {n: pts.length, x: d3.mean(pts, q => q[0]), y: d3.mean(pts, q => q[1]), rot: rot.slice()}; };
  const spin = d3.zoom().scaleExtent([1, 12])
    .filter(e => e.type === "wheel" ? !stacked.matches || e.ctrlKey || e.metaKey : !e.button)
    .on("start", e => { const se = e.sourceEvent; hold = se && se.type !== "wheel" ? grip(se) : null; })
    .on("zoom", e => {
      gk = e.transform.k; const se = e.sourceEvent;
      if (se && se.type !== "wheel") {
        const now = grip(se);
        if (!hold || now.n !== hold.n) hold = now;
        else { const step = 1 / RADN / (gBase * gk); rot = [hold.rot[0] + (now.x - hold.x) * step, clamp(hold.rot[1] - (now.y - hold.y) * step, -85, 85)]; }
      }
      queueGlobe(true);
    })
    .on("end", () => { hold = null; queueGlobe(false); });
  function spinTo(to, k1, ms) {
    const r0 = rot.slice(), k0 = gk, dl = ((to[0] - r0[0]) % 360 + 540) % 360 - 180;
    svg.interrupt().transition().duration(reduced ? 0 : ms).tween("spin", () => t => {
      rot = [r0[0] + dl * t, r0[1] + (to[1] - r0[1]) * t]; gk = k0 * Math.pow(k1 / k0, t);
      svg.node().__zoom = d3.zoomIdentity.scale(gk); drawGlobe(t < 1);
    });
  }
  function switchMode(want) {
    mode = want; svg.interrupt(); svg.on(".zoom", null);
    projection = want === "globe" ? orb : flat; path.projection(projection);
    for (const sh of allShapes) sh.had = true;
    svg.classed("globe", want === "globe"); g.attr("transform", null); svg.node().__zoom = d3.zoomIdentity; zk = 1; Wd = 0;
    svg.call(want === "globe" ? spin : zoom).on("dblclick.zoom", null);
  }
  function layoutGlobe(r) {
    Wd = r.width; Hd = r.height; svg.attr("viewBox", `0 0 ${Wd} ${Hd}`);
    gBase = Math.max(60, Math.min(Wd, Hd) / 2 - 12); orb.translate([Wd / 2, Hd / 2]); geoStats();
    gDots.selectAll("*").remove(); dots.length = 0;
    for (const c of PLACES) {
      if (!c.pop && !c.h) continue;
      const s = geo.get(c.iso); if (!s || s.ang > 0.05) continue;
      const el = gDots.append("circle").attr("class", "dot").attr("r", 2.8).node(); el.dataset.iso = c.iso; dots.push({el, iso: c.iso, ll: s.ll, ang: s.ang, size: 0});
    }
    for (const l of labels) { l.el.style.fontSize = "10px"; l.el.style.strokeWidth = "2.6px"; }
    for (const s of seaLabels) s.el.style("font-size", "13px");
    svg.style("touch-action", "none"); svg.node().__zoom = d3.zoomIdentity.scale(gk);
    syncLayers(); setPings(); drawGlobe(false); paint(); markSel();
  }
  function onZoom() {
    /* on a small map the island markers shrink and the ocean names wait until there is room for them */
    const small = Math.max(.55, Math.min(1, Wd / 820));
    for (const d of dots) { d.el.setAttribute("r", (zk < 1.6 ? 2.6 * small : 3.6) / zk); d.el.style.display = d.size * zk < 9 ? "" : "none"; }
    for (const s of seaLabels) s.el.style("font-size", 13 / zk + "px").style("display", zk > 5 || Wd * zk < 620 ? "none" : null);
    for (const l of labels) {
      const show = l.ok && l.w * zk > l.n * 7.3 + 10 && l.h * zk > 16;
      l.el.style.display = show ? "" : "none";
      if (show) { l.el.style.fontSize = 10 / zk + "px"; l.el.style.strokeWidth = 2.6 / zk + "px"; }
    }
    svg.style("touch-action", stacked.matches && zk <= 1.01 ? "pan-y" : "none");
    if (flowShown) drawFlows(); if (pings.length) drawPings(); if (state.tz) drawNight();
  }
  function layout() {
    const r = mapbox.getBoundingClientRect(); if (r.width < 40 || r.height < 40) return;
    const want = state.view === "globe" ? "globe" : "flat", switched = want !== mode; if (switched) switchMode(want);
    if (mode === "globe") { layoutGlobe(r); if (switched && state.sel) flyTo(state.sel, true); return; }
    if (switched && state.sel) requestAnimationFrame(() => { if (mode === "flat" && state.sel) flyTo(state.sel, true); });
    const prev = Wd ? d3.zoomTransform(svg.node()) : null; let keep = null;
    if (prev && prev.k > 1.01) { const ll = projection.invert(prev.invert([Wd / 2, Hd / 2])); if (ll && isFinite(ll[0])) keep = {k: prev.k, ll}; }
    Wd = r.width; Hd = r.height;
    svg.attr("viewBox", `0 0 ${Wd} ${Hd}`);
    projection.fitExtent([[10, 10], [Wd - 10, Hd - 10]], {type: "Sphere"}); worldBox = path.bounds({type: "Sphere"});
    sphere.attr("d", path({type: "Sphere"})); grat.attr("d", path(d3.geoGraticule10()));
    for (const s of allShapes) s.el.setAttribute("d", path(s.f) || "");
    syncLayers(); drawRegions(); drawFlows(); setPings(); drawNight();
    for (const s of seaLabels) { const p = projection([s.lon, s.lat]); s.el.attr("x", p[0]).attr("y", p[1]); }
    for (const o of roses) { const p = projection(o.ll); o.el.style.visibility = ""; o.el.setAttribute("transform", `translate(${p[0]},${p[1]}) scale(${Wd / 620})`); }
    gDots.selectAll("*").remove(); dots.length = 0;
    for (const c of PLACES) {
      if (!c.pop && !c.h) continue;
      const mp = mainPoly.get(c.iso); let size = 0, pos = null;
      if (mp) { const b = path.bounds(mp.poly); size = Math.max(b[1][0] - b[0][0], b[1][1] - b[0][1]); pos = path.centroid(mp.poly); }
      else if (c.lat != null) pos = projection([c.lng, c.lat]);
      if (pos && size < 7 && isFinite(pos[0])) { const el = gDots.append("circle").attr("class", "dot").attr("cx", pos[0]).attr("cy", pos[1]).attr("r", 3.6).node(); el.dataset.iso = c.iso; dots.push({el, iso: c.iso, size}); }
    }
    for (const l of labels) {
      const mp = mainPoly.get(l.iso), b = path.bounds(mp.poly); let c = path.centroid(mp.poly);
      l.w = b[1][0] - b[0][0]; l.h = b[1][1] - b[0][1];
      if (l.w > Wd * 0.7) { const side = Math.sqrt(Math.abs(path.area(mp.poly))); l.w = side * 1.5; l.h = side * 0.6; c = projection(d3.geoCentroid(mp.poly)); }
      const ll = c && isFinite(c[0]) ? projection.invert(c) : null;
      l.ok = !!ll && d3.geoContains(mp.poly, ll);
      if (l.ok) { l.el.setAttribute("x", c[0]); l.el.setAttribute("y", c[1]); }
    }
    zoom.translateExtent([[0, 0], [Wd, Hd]]).extent([[0, 0], [Wd, Hd]]);
    let t = d3.zoomIdentity;
    if (keep) { const c = projection(keep.ll); t = inBox(d3.zoomIdentity.translate(Wd / 2, Hd / 2).scale(keep.k).translate(-c[0], -c[1])); }
    svg.call(zoom.transform, t);
    paint(); markSel();
  }
  function place(iso) {
    const c = byIso.get(iso); if (!c) return null;
    const key = c.union ? c.members.filter(m => mainPoly.has(m)).sort((a, b) => mainPoly.get(b).a - mainPoly.get(a).a)[0] : iso;
    const mp = mainPoly.get(key);
    if (mp) { const b = path.bounds(mp.poly); return {x: (b[0][0] + b[1][0]) / 2, y: (b[0][1] + b[1][1]) / 2, size: Math.max(b[1][0] - b[0][0], b[1][1] - b[0][1], 1)}; }
    if (c.lat != null) { const p = projection([c.lng, c.lat]); return {x: p[0], y: p[1], size: 1}; }
    return null;
  }
  function flyTo(iso, force) {
    const wide = force && state.tab === "regions" && hasRegions(byIso.get(iso));
    if (mode === "globe") {
      const c = byIso.get(iso); if (!c || !Wd) return;
      const key = c.union ? c.members.filter(m => mainPoly.has(m)).sort((a, b) => mainPoly.get(b).a - mainPoly.get(a).a)[0] : iso, s = geoStats().get(key); if (!s) return;
      const span = Math.max(s.ang * gBase, 1), min = Math.min(Wd, Hd);
      if (!force && span * gk >= 14 && d3.geoDistance(s.ll, [-rot[0], -rot[1]]) < 1.2) return;
      spinTo([-s.ll[0], clamp(-s.ll[1], -70, 70)], force ? clamp((wide ? 0.42 : 0.22) * min / span, 1, 8) : Math.max(gk, Math.min(0.1 * min / span, 5)), 900);
      return;
    }
    const p = place(iso); if (!p || !Wd) return;
    const cur = d3.zoomTransform(svg.node()), min = Math.min(Wd, Hd);
    if (!force && p.size * cur.k >= 14) return;
    const k = force ? Math.max(1, Math.min(24, (wide ? 0.62 : 0.22) * min / p.size)) : Math.max(cur.k, Math.min(0.1 * min / p.size, 6));
    svg.transition().duration(reduced ? 0 : 700).call(zoom.transform, inBox(d3.zoomIdentity.translate(Wd / 2, Hd / 2).scale(k).translate(-p.x, -p.y)));
  }
  const zb = () => mode === "globe" ? spin : zoom;
  $("#zin").onclick = () => svg.transition().duration(reduced ? 0 : 250).call(zb().scaleBy, 1.8);
  $("#zout").onclick = () => svg.transition().duration(reduced ? 0 : 250).call(zb().scaleBy, 1 / 1.8);
  $("#zreset").onclick = () => mode === "globe" ? spinTo(HOME, 1, 600) : svg.transition().duration(reduced ? 0 : 400).call(zoom.transform, d3.zoomIdentity);

  /* ---------- highlighting ---------- */
  const bub = new Map();
  let stickyHi = null;
  function applyHi(set) {
    for (const s of allShapes) s.el.classList.toggle("dim", !!set && !(s.iso && set.has(s.iso)));
    for (const d of dots) d.el.classList.toggle("dim", !!set && !set.has(d.iso));
    for (const [iso, el] of bub) el.classList.toggle("dim", !!set && !set.has(iso));
  }
  function hoverHi(el, getSet) {
    el.addEventListener("pointerenter", () => applyHi(getSet())); el.addEventListener("pointerleave", endTemp);
    el.addEventListener("focus", () => applyHi(getSet())); el.addEventListener("blur", endTemp);
  }
  /* a set of codes that also lights up every member drawn through a union */
  const spread = (S, isos) => { const set = new Set(isos); for (const [iso, o] of S.m) if (o.via && set.has(o.via.iso)) set.add(iso); return set; };
  function paint() {
    if (state.tz) return paintTz();
    const S = snap(), dashed = !!LENS[state.lens].est;
    for (const s of allShapes) { const o = s.iso ? S.m.get(s.iso) : null, k = o ? klass(o, S) : -1; tint(s.el, colour(k) || "var(--nodata)"); s.el.classList.toggle("est", dashed && !!o && !!o.est); }
    for (const d of dots) tint(d.el, colour(klass(S.m.get(d.iso), S)) || "var(--nodata)");
    inkLabels(iso => colour(klass(S.m.get(iso), S)) || "var(--nodata)");
    endTemp();
  }
  /* a country's name is written dark on a light fill and light on a dark one, each with a thin halo of the opposite tone */
  function inkLabels(fillOf) {
    for (const l of labels) { const light = isLight(fillOf(l.iso)); l.el.style.setProperty("--lf", light ? "var(--mark-d)" : "var(--mark-l)"); l.el.style.setProperty("--lh", light ? "var(--halo-l)" : "var(--halo-d)"); }
  }
  const selSet = () => { const c = state.sel && byIso.get(state.sel); return c ? new Set(c.union ? c.members : [c.iso]) : null; };
  function markSel() {
    const set = selSet();
    for (const s of allShapes) s.el.classList.toggle("sel", !!set && !!s.iso && set.has(s.iso));
    for (const d of dots) d.el.classList.toggle("sel", !!set && set.has(d.iso));
    for (const [iso, el] of bub) el.classList.toggle("sel", !!set && set.has(iso));
    if (set) for (const iso of set) for (const el of shapesOf.get(iso) || []) el.parentNode.appendChild(el);
  }

  /* ---------- tooltip ---------- */
  function tipFor(target, e, withLife) {
    if (state.tz && !withLife) return tzTip(target, e);
    const iso = target.dataset.iso, S = snap();
    tip.replaceChildren();
    if (!iso) tip.append(h("h4", null, target.dataset.name), h("p", null, "No separate figures"));
    else {
      const c = byIso.get(iso), o = S.m.get(iso), shown = o && o.via ? o.via : c;
      tip.append(h("h4", null, o && o.via ? null : flag(c, "sm"), shown.name));
      if (o && o.via) tip.append(h("p", {style: "margin:0 0 5px"}, `Today's ${c.name} is shown as part of it.`));
      if (!o || (!o.pop && !o.gdp)) tip.append(h("p", null, D.ser(c) ? `No figures for ${S.year}.` : D.id === "mp" ? "Not covered by the Maddison database." : "No World Bank figures. Click for facts and links."));
      else {
        const yr = x => x && x.old ? h("small", null, " " + x.y) : null, on = k => state.lens === k ? "on" : null, life = withLife ? leAt(c, S.year) : null, Q = LENS[state.lens].more;
        tip.append(h("dl", null,
          h("dt", {class: on("pop")}, "Population"), h("dd", {class: "num"}, o.pop ? [fmtPop(o.pop.v), h("small", null, "  " + fmtShare(o.popShare)), yr(o.pop)] : "no data"),
          h("dt", {class: on("gdp")}, "GDP"), h("dd", {class: "num"}, o.gdp ? [fmtUSD(o.gdp.v * 1e6), h("small", null, "  " + fmtShare(o.gdpShare)), yr(o.gdp)] : o.est ? span2(o.est.gdp, estUSD) : "no data"),
          h("dt", {class: on("pc")}, "Per person"), h("dd", {class: "num"}, o.pc ? [fmtPc(o.pc), h("small", null, "  " + fmtX(o.rel) + " world")] : o.est && o.est.pc ? span2(o.est.pc, estPc) : "no data"),
          o.ppp ? [h("dt", {class: on("ppp")}, "Buying power"), h("dd", {class: "num"}, fmtPc(o.ppp.v), h("small", null, "  " + fmtX(o.prel) + " world"))] : null,
          h("dt", {class: on("gr")}, S.year - (S.prev || S.year) > 1 ? "Growth a year" : "Growth"), h("dd", {class: "num"}, o.gr ? fmtGr(o.gr.v) : "no data"),
          life != null ? [h("dt", null, "Life expectancy"), h("dd", {class: "num"}, life.toFixed(1) + " years")] : null,
          Q ? [h("dt", {class: "on"}, Q.short || Q.name), h("dd", {class: "num"}, o[Q.key] ? [fmtM(Q, o[Q.key].v), yr(o[Q.key])] : "no data")] : null));
        if (o.est) tip.append(h("p", {class: "estnote"}, `GDP is a range of estimates for ${o.est.year}, not an official figure.`));
        tip.append(h("p", null, `${S.year} · ${D.units} · shares of the world total`));
      }
    }
    placeTip(e);
  }
  function placeTip(e) {
    tip.hidden = false;
    const r = mapbox.getBoundingClientRect(), tw = tip.offsetWidth, th = tip.offsetHeight;
    let x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
    if (x + tw > r.width - 4) x = e.clientX - r.left - tw - 14;
    if (y + th > r.height - 4) y = e.clientY - r.top - th - 14;
    tip.style.left = Math.max(4, x) + "px"; tip.style.top = Math.max(4, y) + "px";
  }

  /* ---------- regions within a country (OECD large regions) ---------- */
  const REG = new Map(), RB = [0.5, 2 / 3, 0.8, 1, 1.25, 1.5, 2], RBL = ["½", "⅔", "0.8", "avg", "1.25", "1.5", "2×"];
  let RIDX = null, regShown = null, hinted = false;
  fetch("data/regions/index.json").then(r => r.ok ? r.json() : null).then(j => { if (j && j.countries) { RIDX = j; renderPanel(); } }).catch(() => {});
  const hasRegions = c => !!(RIDX && c && !c.union && RIDX.countries[c.iso]);
  function loadRegions(iso) {
    if (REG.has(iso)) return REG.get(iso);
    REG.set(iso, "loading");
    fetch(`data/regions/${iso}.json`).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(doc => {
      doc.features = topojson.feature(doc.topo, doc.topo.objects.regions).features; doc.byId = new Map(doc.regions.map(r => [r.id, r]));
      const pre = topojson.presimplify(doc.topo), cut = topojson.simplify(pre, topojson.quantile(pre, 0.22)); doc.light = topojson.feature(cut, cut.objects.regions).features; delete doc.topo;
      REG.set(iso, doc);
    }).catch(() => { REG.set(iso, "error"); }).then(() => { if (state.sel === iso) renderPanel(); });
    return "loading";
  }
  /* every region's figures for the chosen year, or the nearest year the regional accounts cover */
  function regionSnap(doc, year) {
    const ys = doc.years; let j = Math.max(ys[0], Math.min(ys[ys.length - 1], year)) - ys[0];
    while (j > 0 && doc.regions.filter(r => r.gdp[j] != null && r.pop[j]).length < doc.regions.length / 2) j--;
    const rows = doc.regions.map(r => ({r, pop: r.pop[j], gdp: r.gdp[j] != null ? r.gdp[j] * 1e6 : null}));
    const full = rows.filter(x => x.pop && x.gdp != null), tp = d3.sum(rows, x => x.pop || 0), tg = d3.sum(rows, x => x.gdp || 0), base = d3.sum(full, x => x.gdp) / d3.sum(full, x => x.pop);
    for (const x of rows) { x.pc = x.pop && x.gdp != null ? x.gdp / x.pop : null; x.idx = x.pc != null ? x.pc / base : null; x.popShare = x.pop ? x.pop / tp : null; x.gdpShare = x.gdp != null ? x.gdp / tg : null; x.k = x.idx == null ? -1 : d3.bisectRight(RB, x.idx); }
    full.slice().sort((a, b) => b.pc - a.pc).forEach((x, n) => { x.rank = n + 1; });
    return {j, year: ys[j], rows, base, tp, tg, n: full.length, cover: doc.nat.gdp[j] ? tg / (doc.nat.gdp[j] * 1e6) : null, m: new Map(rows.map(x => [x.r.id, x]))};
  }
  /* the country on the map splits into its regions while the Regions tab is open */
  function syncRegions() {
    const c = state.sel && byIso.get(state.sel), doc = c && state.tab === "regions" && hasRegions(c) && onMap() && !factNow && !state.tz ? REG.get(c.iso) : null;
    if (!doc || typeof doc !== "object") {
      if (regShown) { gReg.selectAll("*").remove(); for (const el of shapesOf.get(regShown.iso) || []) el.classList.remove("split"); regShown = null; svg.classed("focus", false); }
      return;
    }
    if (!regShown || regShown.iso !== c.iso) {
      if (regShown) for (const el of shapesOf.get(regShown.iso) || []) el.classList.remove("split");
      gReg.selectAll("*").remove(); const els = new Map();
      doc.features.forEach((f, n) => {
        const el = gReg.append("path").attr("class", "rgn").node(), lf = doc.light[n], gc = d3.geoCentroid(lf); let reach = 0;
        const walk = q => { if (typeof q[0] === "number") { const d = d3.geoDistance(gc, q); if (d > reach) reach = d; } else q.forEach(walk); }; if (lf.geometry) walk(lf.geometry.coordinates);
        el.dataset.rid = f.properties.id; els.set(f.properties.id, {el, f, lf, gc, gr: reach + 0.03, had: true});
      });
      regShown = {iso: c.iso, doc, els}; for (const el of shapesOf.get(c.iso) || []) el.classList.add("split"); svg.classed("focus", true);
      drawRegions();
    }
    const R = regionSnap(doc, snap().year);
    for (const [id, o] of regShown.els) { const x = R.m.get(id); tint(o.el, x && x.k >= 0 ? `var(--d${x.k})` : "var(--nodata)"); o.el.classList.toggle("sel", state.reg === id); }
    const top = state.reg && regShown.els.get(state.reg); if (top) top.el.parentNode.appendChild(top.el);
  }
  /* on the globe, regions on the far side are skipped and a lighter outline is used while it moves */
  function drawRegions(fast) {
    if (!regShown) return; const globe = mode === "globe", centre = [-rot[0], -rot[1]];
    for (const o of regShown.els.values()) {
      if (globe && isFinite(o.gc[0]) && d3.geoDistance(o.gc, centre) - o.gr > Math.PI / 2) { if (o.had) { o.el.setAttribute("d", ""); o.had = false; } continue; }
      o.el.setAttribute("d", path(fast && globe ? o.lf : o.f) || ""); o.had = true;
    }
  }
  const pctOf = x => Math.round(x * 100) + "%";
  function regionTip(target, e) {
    if (!regShown) return; const R = regionSnap(regShown.doc, snap().year), x = R.m.get(target.dataset.rid), c = byIso.get(regShown.iso); if (!x) return;
    tip.replaceChildren(h("h4", null, x.r.name), x.pc == null ? h("p", null, `No figures for ${R.year}.`) : h("dl", null,
      h("dt", {class: "on"}, "Per person"), h("dd", {class: "num"}, fmtPc(x.pc), h("small", null, "  " + pctOf(x.idx) + " of average")),
      h("dt", null, "Population"), h("dd", {class: "num"}, fmtPop(x.pop), h("small", null, "  " + fmtShare(x.popShare * 100))),
      h("dt", null, "GDP"), h("dd", {class: "num"}, fmtUSD(x.gdp), h("small", null, "  " + fmtShare(x.gdpShare * 100)))),
      h("p", null, `${R.year} · current US$ · shares of ${the(c)}`));
    placeTip(e);
  }
  function regionCard(c, doc, R, x) {
    const r = x.r, ys = doc.years, j = R.j, kids = [];
    const series = ys.map((y, t) => { const full = doc.regions.filter(q => q.gdp[t] != null && q.pop[t]); return r.gdp[t] != null && r.pop[t] && full.length ? (r.gdp[t] / r.pop[t]) / (d3.sum(full, q => q.gdp[t]) / d3.sum(full, q => q.pop[t])) : null; });
    const grow = (arr) => { if (arr[j] == null) return null; let t0 = Math.max(0, j - 10); while (t0 < j && arr[t0] == null) t0++; return j - t0 >= 3 ? {v: (Math.pow(arr[j] / arr[t0], 1 / (j - t0)) - 1) * 100, from: ys[t0]} : null; };
    const g = grow(r.real), gn = grow(doc.nat.real);
    kids.push(h("div", {class: "rhead"}, h("h3", null, r.name), h("button", {class: "btn x", type: "button", onclick: () => { state.reg = null; renderPanel(); }}, "Close")));
    kids.push(h("div", {class: "tiles", style: "margin-top:8px"},
      tile("Population", x.pop ? fmtPop(x.pop, true) : "no data", x.pop ? fmtShare(x.popShare * 100) + " of " + the(c) : null, spark(r.pop, ys, j, "var(--people)")),
      tile("GDP", x.gdp != null ? fmtUSD(x.gdp, true) : "no data", x.gdp != null ? fmtShare(x.gdpShare * 100) + " of " + the(c) : null, spark(r.gdp, ys, j, "var(--output)")),
      tile("GDP per person", x.pc != null ? fmtPc(x.pc) : "no data", x.pc != null ? [pctOf(x.idx) + " of the national average", h("br"), h("em", null, `${ordinal(x.rank)} of ${R.n}`)] : null),
      tile(g ? `Real growth a year since ${g.from}` : "Real growth", g ? fmtGr(g.v) : "no data", g && gn ? `${c.name} ${fmtGr(gn.v)}` : null)));
    const idxLine = spark(series, ys, j), first = series.findIndex(v => v != null);
    if (idxLine && first >= 0 && series[j] != null) kids.push(h("p", {class: "cap rtrend"}, idxLine, ` GDP per person against the national average: ${pctOf(series[first])} in ${ys[first]}, ${pctOf(series[j])} in ${ys[j]}.`));
    const nat = doc.nat, fact = (k, label, f) => r[k] ? [h("dt", null, label), h("dd", null, h("span", {class: "num"}, f(r[k][0])), h("small", null, ` ${r[k][1]}` + (nat[k] ? ` · ${c.name} ${f(nat[k][0])}` : "")))] : null;
    const facts = [fact("le", "Life expectancy", v => v.toFixed(1) + " years"), fact("un", "Unemployment", v => v.toFixed(1) + "%"), fact("edu", "Adults with a degree", v => v.toFixed(0) + "%"), fact("inc", "Household income per person", v => "$" + nf(Math.round(v / 100) * 100))].filter(Boolean);
    if (facts.length) kids.push(h("dl", {class: "facts", style: "margin-top:12px"}, facts), r.inc ? h("p", {class: "cap"}, "Household income is disposable income in US dollars at purchasing power. Unemployment covers ages 15 to 64, degrees ages 25 to 64.") : null);
    return h("div", {class: "rcard"}, kids);
  }
  function regionsSection(c, S) {
    const doc = loadRegions(c.iso);
    if (doc === "loading") return [h("p", {class: "cap", style: "margin-top:16px"}, "Loading regions…")];
    if (doc === "error") return [h("p", {class: "callout"}, "The regional figures could not be loaded. They need a connection the first time a country is opened.")];
    const R = regionSnap(doc, S.year), out = [], last = doc.years[doc.years.length - 1];
    out.push(h("p", {class: "rlede"}, h("b", null, `${doc.regions.length} regions, ${R.year}. `), `They are its ${doc.level}, coloured by GDP per person against the national average. Tap one for its figures.`,
      R.year !== S.year ? ` Regional figures run from ${doc.years[0]} to ${last}.` : ""));
    const x = state.reg && R.m.get(state.reg);
    if (x) out.push(regionCard(c, doc, R, x));
    const key = state.rsort, rows = R.rows.slice().sort((a, b) => key === "name" ? a.r.name.localeCompare(b.r.name) : ((b[key] == null ? -1 : b[key]) - (a[key] == null ? -1 : a[key])));
    const top = d3.max(R.rows, q => key === "pop" ? q.popShare : key === "gdp" ? q.gdpShare : q.idx) || 1;
    out.push(h("h3", null, "All regions", h("div", {class: "seg small", role: "group", "aria-label": "Order by"}, [["pc", "Per person"], ["gdp", "GDP"], ["pop", "People"]].map(([k, label]) =>
      h("button", {type: "button", "aria-pressed": String(key === k), onclick: () => { state.rsort = k; renderPanel(); }}, label)))));
    out.push(h("ol", {class: "rlist"}, rows.map(q => {
      const len = key === "pop" ? q.popShare : key === "gdp" ? q.gdpShare : q.idx, val = key === "pop" ? (q.pop ? fmtPop(q.pop) : "no data") : key === "gdp" ? (q.gdp != null ? fmtUSD(q.gdp) : "no data") : q.pc != null ? fmtPc(q.pc) : "no data";
      const sub = key === "pop" ? (q.popShare != null ? fmtShare(q.popShare * 100) : "") : key === "gdp" ? (q.gdpShare != null ? fmtShare(q.gdpShare * 100) : "") : q.idx != null ? pctOf(q.idx) : "";
      const b = h("button", {type: "button", "aria-pressed": String(state.reg === q.r.id), onclick: () => { state.reg = state.reg === q.r.id ? null : q.r.id; renderPanel(); $("#panel").scrollTop = 0; }},
        h("span", {class: "nm"}, q.r.name), h("span", {class: "num"}, val), h("small", {class: "num"}, sub),
        h("i", {class: "meter", style: `width:${len != null ? Math.max(1.5, len / top * 100) : 0}%;background:${q.k >= 0 ? `var(--d${q.k})` : "var(--nodata)"}`}));
      const lit = on => { const o = regShown && regShown.els.get(q.r.id); if (o) o.el.classList.toggle("hot", on); };
      b.addEventListener("pointerenter", () => lit(true)); b.addEventListener("pointerleave", () => lit(false));
      return h("li", null, b);
    })));
    if (R.cover != null && R.cover < 0.97 && !doc.hide_cover) out.push(h("p", {class: "cap"}, `The regions add up to ${pctOf(R.cover)} of national GDP; the rest is not assigned to any region.`));
    if (doc.note) out.push(h("p", {class: "cap"}, doc.note));
    out.push(h("p", {class: "src"}, `Regions: OECD Regional Database, large regions, in current US dollars. Outlines: Natural Earth. Updated ${fmtDate(doc.built)}. `, linkBtn("Sources and method", () => openSources())));
    return out;
  }
  svg.on("pointermove", e => { if (e.pointerType === "touch" || e.buttons) { tip.hidden = true; return; } const rg = e.target.closest(".rgn"); if (rg) return regionTip(rg, e); const t = e.target.closest(".ctry,.dot"); if (t) tipFor(t, e); else tip.hidden = true; });
  svg.on("pointerleave", () => { tip.hidden = true; });
  svg.on("click", e => {
    tip.hidden = true; const rg = e.target.closest(".rgn");
    if (rg) { state.reg = state.reg === rg.dataset.rid ? null : rg.dataset.rid; renderPanel(); if (state.reg && stacked.matches) $("#panel").scrollIntoView({behavior: reduced ? "auto" : "smooth", block: "start"}); return; }
    const t = e.target.closest("[data-iso]"); if (t) select(t.dataset.iso); else if (!e.target.closest(".ctry")) select(null);
  });

  /* ---------- fun facts: worked out from the data on each visit, so they change as the figures do ---------- */
  let factSet = null, factDeck = [], factNow = null;
  const THE = new Set(["United Arab Emirates", "United States", "United Kingdom", "Netherlands", "Philippines", "Bahamas", "Gambia", "Maldives", "Seychelles", "Comoros", "Czech Republic", "Dominican Republic", "Central African Republic", "DR Congo", "Republic of the Congo", "Marshall Islands", "Solomon Islands", "Soviet Union"]);
  const the = c => (THE.has(c.name) ? "the " : "") + c.name, cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const endTemp = () => applyHi(stickyHi ? stickyHi() : factSet);
  function factList() {
    const L = snap(DS.wb.years.length - 1, DS.wb), yr = L.year, states = PLACES.filter(c => c.independent), popOf = c => { const o = L.m.get(c.iso); return o && o.pop ? o.pop.v : 0; };
    const names = (list, max = 6) => { const s = list.slice().sort((a, b) => popOf(b) - popOf(a)); return s.slice(0, max).map(c => c.name).join(", ") + (s.length > max ? ` and ${s.length - max} more` : ""); };
    const share = list => Math.round(d3.sum(list, popOf) / L.wPop * 100), ind = (c, k) => c.ind && c.ind[k] ? c.ind[k][0] : null, out = [];
    const now = `World Bank and IMF, ${yr}`;
    const add = (text, list, detail, src) => { if (list && list.length) out.push({text, isos: list.map(c => c.iso), detail: detail === undefined ? names(list) + "." : detail, src}); };
    const left = PLACES.filter(c => c.drive === "left");
    add(`${left.length} countries and territories drive on the left. They are home to ${share(left)}% of the world's people.`, left, undefined, "Wikidata");
    const locked = states.filter(c => c.landlocked), twice = locked.filter(c => c.borders.length && c.borders.every(b => byIso.get(b) && byIso.get(b).landlocked));
    add(`${locked.length} countries have no coastline at all.`, locked);
    if (twice.length && twice.length <= 4) add(`Only ${twice.map(c => c.name).join(" and ")} ${twice.length === 1 ? "is" : "are"} doubly landlocked: every neighbour is landlocked too, so the sea is at least two borders away.`, twice, "");
    for (const [key, what] of [["pop", "humanity lives"], ["gdp", "the world's output is made"]]) {
      const top = []; let cum = 0; for (const o of L.rank[key].list) { top.push(o.c); cum += key === "pop" ? o.popShare : o.gdpShare; if (cum >= 50) break; }
      add(`Half of ${what} in just ${top.length} countries.`, top, top.map(c => c.name).join(", ") + ".", now);
    }
    const nb = c => c.borders.filter(b => byIso.get(b) && byIso.get(b).independent).length, most = d3.max(states, nb), hubs = states.filter(c => nb(c) === most);
    add(`${hubs.map(c => c.name).join(" and ")} ${hubs.length === 1 ? "borders" : "each border"} ${most} other countries, more than anyone else.`, hubs, "");
    const alone = states.filter(c => !c.borders.length);
    add(`${alone.length} countries share no land border with anyone.`, alone);
    const euro = states.filter(c => c.cur && c.cur.some(k => k.code === "EUR")), usd = states.filter(c => c.iso !== "USA" && c.cur && c.cur.some(k => k.code === "USD"));
    add(`${euro.length} countries use the euro, including some outside the European Union.`, euro, undefined, "ISO 4217");
    add(`${usd.length} countries besides the United States use the US dollar as an official currency.`, usd, undefined, "ISO 4217");
    const j = DS.wb.years.length - 1, fewer = states.filter(c => c.pop && c.pop[j] != null && c.pop[j - 1] != null && c.pop[j] < c.pop[j - 1]);
    add(`The population fell in ${fewer.length} countries in ${yr}.`, fewer, undefined, now);
    const old = states.filter(c => ind(c, "le") >= 80), gapList = states.filter(c => ind(c, "le") != null).sort((a, b) => ind(b, "le") - ind(a, "le"));
    add(`In ${old.length} countries a newborn can expect to live past 80.`, old, undefined, "World Bank");
    if (gapList.length > 10) { const a = gapList[0], b = gapList[gapList.length - 1]; add(`A child born in ${the(a)} can expect to live ${Math.round(ind(a, "le") - ind(b, "le"))} years longer than one born in ${the(b)}.`, [a, b], `${a.name} ${ind(a, "le").toFixed(1)} years, ${b.name} ${ind(b, "le").toFixed(1)}.`, "World Bank"); }
    const us = L.m.get("USA"), richer = us && us.pc ? L.rank.pc.list.filter(o => o.pc > us.pc && o.c.independent).map(o => o.c) : [];
    add(`${richer.length} countries have a higher GDP per person than the United States.`, richer, undefined, now);
    const debt = states.filter(c => ind(c, "debt") > 100);
    add(`${debt.length} governments owe more than their country produces in a year.`, debt, undefined, "IMF");
    const giants = states.filter(c => popOf(c) >= 1e8), duo = [byIso.get("IND"), byIso.get("CHN")].filter(Boolean);
    add(`${giants.length} countries have more than 100 million people.`, giants, giants.slice().sort((a, b) => popOf(b) - popOf(a)).map(c => c.name).join(", ") + ".", now);
    if (duo.length === 2) add(`India and China together are home to ${share(duo)}% of humanity.`, duo, "", now);
    const gdpOf = c => { const o = L.m.get(c.iso); return o && o.gdp ? o.gdp.v : 0; }, small = states.filter(c => gdpOf(c) > 0 && c.iso !== "USA").sort((a, b) => gdpOf(a) - gdpOf(b)); let acc = 0, cnt = 0;
    for (const c of small) { if (acc + gdpOf(c) > gdpOf(byIso.get("USA"))) break; acc += gdpOf(c); cnt++; }
    if (cnt > 20) add(`The United States produces as much as the ${cnt} smallest economies combined.`, small.slice(0, cnt), "", now);
    const fertile = states.filter(c => ind(c, "fert") != null).sort((a, b) => ind(b, "fert") - ind(a, "fert"));
    if (fertile.length > 20) add(`Women in ${the(fertile[0])} have ${ind(fertile[0], "fert").toFixed(1)} children on average, the most anywhere. In ${the(fertile[fertile.length - 1])} it is ${ind(fertile[fertile.length - 1], "fert").toFixed(1)}.`, [fertile[0], fertile[fertile.length - 1]], "", "World Bank");
    const nanp = PLACES.filter(c => c.idd && c.idd.startsWith("+1") && c.iso !== "USA");
    add(`${nanp.length} countries and territories share the calling code +1 with the United States.`, nanp);
    const vh = states.filter(c => ind(c, "hdi") >= 0.8);
    add(`${vh.length} countries rank as "very high" on the UN's Human Development Index.`, vh, undefined, "UNDP");
    const IN = byIso.get("IND"), CN = byIso.get("CHN"), cross = IN && CN ? DS.wb.years.find((y, t) => IN.pop[t] > CN.pop[t]) : null;
    if (cross) add(`India now has ${Math.round((IN.pop[j] - CN.pop[j]) / 1e6)} million more people than China, which was the most populous country until a few years ago.`, [IN, CN], `${fmtPop(IN.pop[j], true)} against ${fmtPop(CN.pop[j], true)} in ${yr}.`, now);
    const grown = states.filter(c => c.pop && c.pop[0] && c.pop[j] > 1e6).map(c => [c, c.pop[j] / c.pop[0]]).sort((a, b) => b[1] - a[1]).slice(0, 3);
    if (grown.length === 3) add(`${cap(the(grown[0][0]))} has ${Math.round(grown[0][1])} times as many people as in ${DS.wb.years[0]}.`, grown.map(g => g[0]), `Next: ${grown[1][0].name} (${Math.round(grown[1][1])} times) and ${grown[2][0].name} (${Math.round(grown[2][1])} times).`, now);
    const tiny = states.filter(c => popOf(c) > 0 && popOf(c) < 1e5);
    add(`${tiny.length} independent countries have fewer than 100,000 people.`, tiny);
    const rich = PLACES.filter(c => c.income === "High income" && popOf(c)), richGdp = d3.sum(rich, c => { const o = L.m.get(c.iso); return o && o.gdp ? o.gdp.v * 1e6 : 0; });
    add(`The World Bank's high-income economies hold ${share(rich)}% of the world's people and ${Math.round(richGdp / L.wGdp * 100)}% of its output.`, rich, "", now);
    const grey = states.filter(c => ind(c, "a65") >= 20), low = states.filter(c => ind(c, "fert") != null && ind(c, "fert") < 2.1), offline = states.filter(c => ind(c, "net") != null && ind(c, "net") < 50);
    add(`In ${grey.length} countries at least one person in five is 65 or older.`, grey, undefined, "World Bank");
    add(`In ${low.length} countries women have fewer than 2.1 children on average, too few to keep the population steady without migration.`, low, undefined, "World Bank");
    add(`In ${offline.length} countries fewer than half of the people use the internet.`, offline, undefined, "World Bank");
    if (MORE) {
      /* facts from the More menu. x(): a country's latest figure; ws(): a world series as [position, year, value]; some(): "3 countries" or "1 country";
         srcOf(): the first name in the indicator's source line, so no source is typed here */
      const x = (c, k) => { const o = L.m.get(c.iso); return o && o[k] ? o[k].v : null; }, ws = k => (W.x[k] || []).map((v, t) => [t, DS.wb.years[t], v]).filter(p => p[2] != null);
      const some = n => `${n} ${n === 1 ? "country" : "countries"}`, srcOf = (k, y) => `${((MORE.list.find(q => q.key === k) || {}).source || "").split(/,| \(/)[0]}, ${y}`, ends = s => [s[0], s[s.length - 1]];
      const cook = ws("cook"), smoky = states.filter(c => x(c, "cook") != null && x(c, "cook") < 10);
      if (cook.length > 1) { const [a, b] = ends(cook); add(`In ${a[1]}, ${Math.round(100 - a[2])}% of humanity cooked over wood, charcoal, dung, coal or kerosene. By ${b[1]} it was ${Math.round(100 - b[2])}%, still about ${(DS.wb.wPop[b[0]] * (100 - b[2]) / 1e11).toFixed(1)} billion people.`, smoky, `Fewer than one person in ten cooks with a clean fuel in ${names(smoky)}.`, srcOf("cook", b[1])); }
      const prot = ws("prot"), kept = states.filter(c => x(c, "prot") >= 30);
      if (prot.length) { const b = ends(prot)[1]; add(`${cap(some(kept.length))} ${kept.length === 1 ? "has" : "have"} put at least 30% of ${kept.length === 1 ? "its" : "their"} land under national protection. Governments agreed in 2022 to protect that share of the world's land and sea by 2030; on land the world stands at ${nf(b[2], 1)}%.`, kept, undefined, srcOf("prot", b[1])); }
      const urban = ws("urban"), turn = urban.find(p => p[2] > 50), rural = states.filter(c => x(c, "urban") != null && x(c, "urban") < 50);
      if (turn && urban[0][2] < 50) { const [a, b] = ends(urban); add(`Since ${turn[1]} more than half of humanity has lived in towns and cities. In ${a[1]} it was ${Math.round(a[2])}%, and now it is ${Math.round(b[2])}%.`, rural, `Still mostly rural: ${names(rural)}.`, srcOf("urban", b[1])); }
      const child = ws("child"), worst = states.filter(c => x(c, "child") != null).sort((p, q) => x(q, "child") - x(p, "child")).slice(0, 5);
      if (child.length > 1) { const [a, b] = ends(child), stuck = states.filter(c => x(c, "child") >= a[2]); add(`In ${a[1]}, ${Math.round(a[2])} of every 1,000 children died before their fifth birthday. By ${b[1]} it was ${Math.round(b[2])}.`, stuck.length ? stuck : worst, stuck.length ? `Still above the world's ${a[1]} level: ${names(stuck)}.` : `Highest today: ${names(worst)}.`, srcOf("child", b[1])); }
      const women = ws("women"), half = states.filter(c => x(c, "women") >= 50);
      if (women.length) { const b = ends(women)[1]; add(`Women hold at least half of the seats in parliament in ${some(half.length)}. Across all the world's parliaments their share is ${Math.round(b[2])}%.`, half, undefined, srcOf("women", b[1])); }
      const elec = ws("elec"), unlit = states.filter(c => x(c, "elec") != null && x(c, "elec") < 50);
      if (elec.length) { const b = ends(elec)[1]; add(`About ${Math.round(DS.wb.wPop[b[0]] * (100 - b[2]) / 1e9) * 10} million people have no electricity at home. In ${some(unlit.length)} that is more than half of the population.`, unlit, undefined, srcOf("elec", b[1])); }
      const dens = states.filter(c => x(c, "dens") != null).sort((p, q) => x(q, "dens") - x(p, "dens"));
      if (dens.length > 20) { const a = dens[0], b = dens[dens.length - 1], lo = x(b, "dens"); add(`${cap(the(a))} fits about ${nf(Math.round(x(a, "dens") / 100) * 100)} people onto each square kilometre of its land. ${cap(the(b))} has ${nf(lo, lo < 10 ? 1 : 0)}.`, [a, b], "", srcOf("dens", L.m.get(a.iso).dens.y)); }
    }
    if (TRADE) {
      const T = TRADE.countries, ty = d3.max(Object.values(T), e => e.y), topOf = (f, who) => PLACES.filter(c => T[c.iso] && T[c.iso][f].length && T[c.iso][f][0][0] === who);
      for (const [who, label] of [["CHN", "China"], ["USA", "The United States"], ["DEU", "Germany"]]) {
        const src = topOf("m", who), mk = topOf("x", who);
        if (src.length > 5) add(`${label} is the largest source of imported goods for ${src.length} countries and territories.`, src.concat(byIso.get(who)), names(src) + ".", `IMF, ${ty}`);
        if (mk.length > 5) add(`${label} is the largest export market for ${mk.length} countries and territories.`, mk.concat(byIso.get(who)), names(mk) + ".", `IMF, ${ty}`);
      }
      const tied = states.filter(c => T[c.iso] && T[c.iso].x.length && T[c.iso].x[0][1] > T[c.iso].xt / 2 && T[c.iso].xt > 500);
      add(`${tied.length} countries send more than half of their goods exports to a single partner.`, tied, tied.slice().sort((a, b) => popOf(b) - popOf(a)).slice(0, 4).map(c => `${c.name} to ${byIso.get(T[c.iso].x[0][0]) ? byIso.get(T[c.iso].x[0][0]).name : T[c.iso].x[0][0]}`).join(", ") + (tied.length > 4 ? ` and ${tied.length - 4} more.` : "."), `IMF, ${ty}`);
    }
    return out;
  }
  function nextFact() {
    if (state.tz) setTz(false);
    const all = factList();
    if (!factDeck.length) factDeck = d3.shuffle(d3.range(all.length)).filter(n => !factNow || all[n].text !== factNow.text);
    factNow = all[factDeck.pop() % all.length]; stickyHi = null; factSet = spread(snap(), factNow.isos);
    if (state.view === "table") setView("map");
    if (mode === "globe" && factNow.isos.length) { const s = geoStats().get(factNow.isos[0]); if (s) spinTo([-s.ll[0], clamp(-s.ll[1], -60, 60)], 1, 800); }
    syncLayers(); showFact(); endTemp();
  }
  function closeFact() { factNow = null; factSet = null; syncLayers(); showFact(); endTemp(); }
  const gPing = g.insert("g", () => gLabels.node()).attr("class", "pings"); let pings = [];
  function setPings() {
    gPing.selectAll("*").remove(); pings = [];
    if (!factNow || factNow.isos.length > 14 || !onMap()) return;
    for (const iso of factNow.isos) { const c = byIso.get(iso); if (c && c.lat != null) pings.push({ll: [c.lng, c.lat], el: gPing.append("circle").attr("class", "ping").node()}); }
    drawPings();
  }
  function drawPings() {
    const globe = mode === "globe", centre = [-rot[0], -rot[1]];
    for (const o of pings) { const on = !globe || d3.geoDistance(o.ll, centre) < 1.5, q = on ? (globe ? orb(o.ll) : flat(o.ll)) : null; o.el.style.display = on ? "" : "none"; if (on) { o.el.setAttribute("cx", q[0]); o.el.setAttribute("cy", q[1]); o.el.setAttribute("r", 13 / (globe ? 1 : zk)); } }
  }
  function renderInsight() {
    const box = $("#insight"); box.hidden = !(factNow || state.tz) || state.view === "table"; if (box.hidden) return;
    if (state.tz) { box.replaceChildren(...tzCard().filter(Boolean)); return; }
    /* replaceChildren would print a missing piece as the word "null", so the list is filtered first */
    box.replaceChildren(...[h("div", {class: "ftop"}, h("span", {class: "ftag"}, "Fun fact"), factNow.src ? h("span", {class: "fsrc"}, factNow.src) : null,
        h("button", {class: "btn small", type: "button", onclick: nextFact}, "Another"), h("button", {class: "btn small", type: "button", onclick: closeFact, "aria-label": "Close the fun fact"}, "Close")),
      h("p", {class: "lead"}, factNow.text), factNow.detail ? h("p", {class: "sub"}, factNow.detail) : null].filter(Boolean));
  }
  const showFact = () => { renderInsight(); setPings(); };
  $("#fact").onclick = nextFact;

  /* ---------- style: the modern night-sky look, or an antique desk globe ---------- */
  function setStyle(v, quiet) {
    state.style = v; const antique = v === "antique";
    if (antique) document.documentElement.dataset.style = "antique"; else delete document.documentElement.dataset.style;
    $("#styleBtn").setAttribute("aria-pressed", String(antique)); $("#styleBtn").textContent = antique ? "Modern look" : "Antique look";
    try { localStorage.setItem("won-style", v); } catch (e) {}
    lightFill.clear();
    if (!quiet) { if (mode === "globe") drawGlobe(false); refresh(); }
  }
  $("#styleBtn").onclick = () => setStyle(state.style === "antique" ? "modern" : "antique");
  setStyle(state.style, true);

  /* ---------- more indicators: everything in data/indicators.json becomes a lens (see sources/indicators.json) ---------- */
  const fmtM = (q, v) => nf(v, q.dec) + (q.unit === "%" ? "%" : q.unit ? " " + q.unit : "");
  const decimals = b => (String(b).split(".")[1] || "").length;
  function moreLens(q) {
    const k = q.key, get = o => o[k] ? o[k].v : null;
    return {name: q.name, more: q, pre: q.ramp, breaks: q.breaks, only: "wb", fallback: "pop", val: get, raw: get, fmt: o => fmtM(q, o[k].v), bar: () => `var(--${q.ramp}4)`, top: q.top,
      legend(S, ttl) {
        const w = at(D, W.x, k, S.i);
        const newest = d3.max(S.ents, o => o[k] ? o[k].y : null);
        ttl.append((newest && newest < S.year ? `${q.name}, latest figures (${newest}). ` : `${q.name} in ${S.year}. `) + q.what + (w ? ` World: ${fmtM(q, w.v)}.` : ""));
        return {ticks: q.breaks.map(b => [nf(b, decimals(b)) + (q.unit === "%" ? "%" : ""), ""]),
          note: `${q.source}.` + (q.note ? " " + q.note : "") + " Where a year has no figure, the latest one from the five years before is shown with its year."};
      }};
  }
  const wideTile = (k, v, s, extra) => h("div", {class: "tile wide"}, h("div", {class: "k"}, k, extra), h("div", {class: "v num"}, v), s ? h("div", {class: "s"}, s) : null);
  fetch("data/indicators.json").then(r => r.ok ? r.json() : null).then(j => {
    if (!j || !j.list) return;
    const pad = (q, a) => a && a.length ? new Array(q.from - W.years[0]).fill(null).concat(a) : null;
    W.x = {};
    for (const q of j.list) {
      W.x[q.key] = pad(q, q.world);
      for (const iso in q.c) { const c = byIso.get(iso); if (c) (c.x || (c.x = {}))[q.key] = pad(q, q.c[iso]); }
      LENS[q.key] = moreLens(q);
    }
    MORE = j; buildLens(); snaps.wb.clear();
    /* a link or a saved choice may have asked for one of these before they had arrived */
    const asked = bootAsk.filter(t => t && isLens(t) && LENS[t].more).pop();
    if (asked && state.lens === bootLens && D.id === "wb") state.lens = asked;
    syncLens(); refresh();
  }).catch(() => {});

  /* ---------- estimates: ranges from named sources for economies with no usable official GDP ---------- */
  fetch("data/estimates.json").then(r => r.ok ? r.json() : null).then(j => { if (j && j.countries) { EST = j; snaps.wb.clear(); refresh(); } }).catch(() => {});

  /* ---------- time zones: the clock around the world, right now ---------- */
  let TZ = null, tzTimer = 0; const fmtCache = new Map(), TZB = [-9, -6, -3, -0.01, 0.01, 3, 6, 9];
  fetch("data/timezones.json").then(r => r.ok ? r.json() : null).then(j => { if (j && j.zones) { TZ = j; renderPanel(); } }).catch(() => {});
  /* minutes east of UTC for a zone at a moment, worked out by the visitor's own device (so daylight saving is always current) */
  function tzOffset(zone, date) {
    let f = fmtCache.get(zone);
    if (f === undefined) { try { f = new Intl.DateTimeFormat("en-US", {timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit"}); } catch (e) { f = null; } fmtCache.set(zone, f); }
    if (!f) return null; const p = {}; for (const x of f.formatToParts(date)) p[x.type] = +x.value;
    return Math.round((Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - Math.floor(date.getTime() / 1000) * 1000) / 60000);
  }
  const clock = (date, off) => new Date(date.getTime() + off * 60000).toISOString().slice(11, 16);
  const utcLabel = off => "UTC" + (off === 0 ? "" : (off > 0 ? "+" : "−") + Math.floor(Math.abs(off) / 60) + (off % 60 ? ":" + String(Math.abs(off) % 60).padStart(2, "0") : ""));
  const homeOff = date => -date.getTimezoneOffset();
  const aheadText = diff => { if (!diff) return "the same time as you"; const hrs = Math.abs(diff) / 60, n = Number.isInteger(hrs) ? hrs : hrs.toFixed(Math.abs(diff) % 30 ? 2 : 1); return `${n} hour${hrs === 1 ? "" : "s"} ${diff > 0 ? "ahead of" : "behind"} you`; };
  /* a country's clock times: the capital's first, then one city for each other time it keeps */
  function tzOf(iso, date) {
    const zs = TZ && TZ.zones[iso]; if (!zs) return null; const groups = [];
    for (const z of zs) { const off = tzOffset(z, date); if (off != null && !groups.some(q => q.off === off)) groups.push({off, city: z.split("/").pop().replace(/_/g, " ")}); }
    return groups.length ? {main: groups[0].off, groups: groups.slice().sort((a, b) => b.off - a.off)} : null;
  }
  const tzClass = diff => d3.bisectRight(TZB, diff / 60), tzColour = k => k === 4 ? "var(--same)" : `var(--d${k < 4 ? k : k - 1})`;
  function paintTz() {
    const now = new Date(), home = homeOff(now), memo = new Map(), col = iso => { if (!memo.has(iso)) { const t = iso && tzOf(iso, now); memo.set(iso, t ? tzColour(tzClass(t.main - home)) : "var(--nodata)"); } return memo.get(iso); };
    for (const s of allShapes) { tint(s.el, col(s.iso)); s.el.classList.remove("est"); }
    for (const d of dots) tint(d.el, col(d.iso));
    for (const l of labels) { const t = tzOf(l.iso, now); l.el.textContent = t ? clock(now, t.main) : ""; l.n = 5; }
    inkLabels(col);
    endTemp();
  }
  /* where the sun is overhead right now: low-precision formulas from the Astronomical Almanac, good to a small fraction of a degree */
  function subsolar(date) {
    const d = date.getTime() / 86400000 - 10957.5, gm = (357.529 + 0.98560028 * d) * RADN, q = 280.459 + 0.98564736 * d;
    const L = (q + 1.915 * Math.sin(gm) + 0.02 * Math.sin(2 * gm)) * RADN, e = (23.439 - 0.00000036 * d) * RADN;
    const dec = Math.asin(Math.sin(e) * Math.sin(L)), ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L)), gmst = (18.697374558 + 24.06570982441908 * d) % 24;
    return [((ra / RADN - gmst * 15) % 360 + 540) % 360 - 180, dec / RADN];
  }
  const gNight = g.insert("g", () => gDots.node()).attr("class", "nightside"), nightEls = [90, 84, 78].map(r => ({r, el: gNight.append("path").attr("class", "night").node()})), sunEl = gNight.append("circle").attr("class", "sun").node();
  function drawNight() {
    gNight.style("display", state.tz && onMap() ? null : "none"); if (!state.tz || !onMap()) return;
    const sun = subsolar(new Date()), dark = [sun[0] + 180, -sun[1]], globe = mode === "globe", p = globe ? orb(sun) : flat(sun), up = !globe || d3.geoDistance(sun, [-rot[0], -rot[1]]) < 1.5;
    for (const o of nightEls) o.el.setAttribute("d", path(d3.geoCircle().center(dark).radius(o.r).precision(3)()) || "");
    sunEl.style.display = up ? "" : "none"; if (up) { sunEl.setAttribute("cx", p[0]); sunEl.setAttribute("cy", p[1]); sunEl.setAttribute("r", 6 / (globe ? 1 : zk)); }
  }
  function tzTip(target, e) {
    const iso = target.dataset.iso, c = iso && byIso.get(iso), now = new Date(), t = c && tzOf(iso, now); if (!c) return;
    tip.replaceChildren(...[h("h4", null, flag(c, "sm"), c.name)].concat(!t ? [h("p", null, "No time zone on record")] : [
      h("p", {class: "big num"}, clock(now, t.main), h("small", null, "  " + utcLabel(t.main))), h("p", null, cap(aheadText(t.main - homeOff(now))) + "."),
      t.groups.length > 1 ? h("p", null, `${t.groups.length} clock times: ` + t.groups.slice(0, 7).map(q => `${q.city} ${clock(now, q.off)}`).join(", ") + (t.groups.length > 7 ? ` and ${t.groups.length - 7} more` : "") + ".") : null]).filter(Boolean));
    placeTip(e);
  }
  function tzCard() {
    const now = new Date();
    return [h("div", {class: "ftop"}, h("span", {class: "ftag"}, "Time zones"), h("span", {class: "fsrc"}, TZ ? `IANA time zone database ${TZ.tzdb}` : ""), h("button", {class: "btn small", type: "button", onclick: () => setTz(false)}, "Close")),
      h("p", {class: "lead"}, `It is ${clock(now, homeOff(now))} where you are.`),
      h("p", {class: "sub"}, "Each country shows its current time and is coloured by how far its clock is from yours. The shaded side of the planet is in darkness right now, and the yellow dot is where the sun is overhead. A country with several clock times takes its capital's colour.")];
  }
  function tzTick() { if (!state.tz) return; paintTz(); drawNight(); renderInsight(); renderLegend(); if (mode === "globe") drawGlobe(false); else onZoom(); }
  function setTz(on) {
    if (on && !TZ) return; state.tz = !!on; $("#tz").setAttribute("aria-pressed", String(state.tz)); clearInterval(tzTimer);
    if (state.tz) { if (factNow) { factNow = null; factSet = null; setPings(); } if (!onMap()) setView("map"); tzTimer = setInterval(tzTick, 30000); }
    else for (const l of labels) { const c = byIso.get(l.iso); l.el.textContent = c.name; l.n = c.name.length; }
    syncLayers(); paint(); drawNight(); renderInsight(); if (mode === "globe") drawGlobe(false); else onZoom();
  }
  $("#tz").onclick = () => setTz(!state.tz);

  /* ---------- fresh figures: the files are rebuilt on GitHub every day; this asks whether a newer set exists ---------- */
  async function checkFresh(btn) {
    const say = t => { btn.textContent = t; }; say("Checking…");
    try {
      const r = await fetch("data/countries.json", {cache: "no-store"}); if (!r.ok) throw new Error(r.status);
      const built = (await r.json())[0].built;
      if (built > W.built) { say("Newer figures found, loading…"); if (navigator.serviceWorker && navigator.serviceWorker.getRegistration) { const reg = await navigator.serviceWorker.getRegistration(); if (reg) await reg.update().catch(() => {}); } location.reload(); }
      else say(`You have the latest (${fmtDate(W.built)})`);
    } catch (e) { say("Could not check, no connection"); }
  }
  const freshBtn = () => { const b = h("button", {class: "linkish", type: "button"}, "Check for newer figures"); b.onclick = () => checkFresh(b); return b; };

  /* ---------- trade: each country's largest partners for goods (IMF) ---------- */
  let TRADE = null, flowShown = null;
  fetch("data/trade.json").then(r => r.ok ? r.json() : null).then(j => { if (j && j.countries) { TRADE = j; factDeck = []; renderPanel(); } }).catch(() => {});
  const hasTrade = c => !!(TRADE && c && !c.union && TRADE.countries[c.iso]);
  const gFlow = g.insert("g", () => gLabels.node()).attr("class", "flows");
  /* arrows between the selected country and its partners while the Trade tab is open */
  function syncFlows() {
    const c = state.sel && byIso.get(state.sel), on = c && state.tab === "trade" && hasTrade(c) && onMap() && c.lat != null && !factNow && !state.tz;
    if (!on) { if (flowShown) { gFlow.selectAll("*").remove(); for (const s of allShapes) s.el.classList.remove("lit"); flowShown = null; } return; }
    if (flowShown && flowShown.iso === c.iso && flowShown.flow === state.tflow) return;
    gFlow.selectAll("*").remove(); for (const s of allShapes) s.el.classList.remove("lit");
    const T = TRADE.countries[c.iso], list = T[state.tflow].filter(([p]) => byIso.get(p) && byIso.get(p).lat != null).slice(0, 8), max = list.length ? list[0][1] : 1, lit = new Set([c.iso]);
    const items = list.map(([p, v]) => {
      const q = byIso.get(p), here = [c.lng, c.lat], there = [q.lng, q.lat], w = 1.6 + 5.4 * Math.sqrt(v / max); lit.add(p);
      const line = gFlow.append("path").attr("class", "flow " + state.tflow).style("stroke-width", w + "px").node(), head = gFlow.append("path").attr("class", "fhead " + state.tflow).attr("d", "M6,0L-5,-4.6L-5,4.6Z").node();
      line.dataset.p = p; return {p, v, w, a: state.tflow === "x" ? here : there, b: state.tflow === "x" ? there : here, line, head};
    });
    for (const s of allShapes) if (s.iso && lit.has(s.iso)) s.el.classList.add("lit");
    flowShown = {iso: c.iso, flow: state.tflow, items, y: T.y}; drawFlows();
  }
  function drawFlows() {
    if (!flowShown) return; const globe = mode === "globe", centre = [-rot[0], -rot[1]];
    for (const o of flowShown.items) {
      let d = "", at = null, ang = 0;
      if (globe) {
        d = path({type: "LineString", coordinates: [o.a, o.b]}) || ""; const mix = d3.geoInterpolate(o.a, o.b), m1 = mix(0.55), m0 = mix(0.5);
        if (d3.geoDistance(m1, centre) < 1.45) { const p1 = orb(m1), p0 = orb(m0); at = p1; ang = Math.atan2(p1[1] - p0[1], p1[0] - p0[0]); }
      } else {
        const p = flat(o.a), q = flat(o.b), dx = q[0] - p[0], dy = q[1] - p[1], bend = dx >= 0 ? 0.2 : -0.2, cx = (p[0] + q[0]) / 2 + dy * bend, cy = (p[1] + q[1]) / 2 - dx * bend;
        d = `M${p[0]},${p[1]}Q${cx},${cy} ${q[0]},${q[1]}`; const t = 0.55, u = 1 - t;
        at = [u * u * p[0] + 2 * u * t * cx + t * t * q[0], u * u * p[1] + 2 * u * t * cy + t * t * q[1]];
        ang = Math.atan2(2 * u * (cy - p[1]) + 2 * t * (q[1] - cy), 2 * u * (cx - p[0]) + 2 * t * (q[0] - cx));
      }
      const pa = globe ? orb(o.a) : flat(o.a), pb = globe ? orb(o.b) : flat(o.b), span = Math.hypot(pb[0] - pa[0], pb[1] - pa[1]) * (globe ? 1 : zk), fit = Math.min(1, span / 70);
      o.line.setAttribute("d", d); o.head.style.display = at && span > 26 ? "" : "none";
      if (at) o.head.setAttribute("transform", `translate(${at[0]},${at[1]}) rotate(${ang * 180 / Math.PI}) scale(${(0.75 + o.w / 5) * fit / (globe ? 1 : zk)})`);
    }
  }
  function tradeSection(c, S) {
    const T = TRADE.countries[c.iso], f = state.tflow, total = T[f + "t"], out = [], yi = DS.wb.years.indexOf(T.y), gdp = yi >= 0 && c.gdp ? c.gdp[yi] : null, bal = T.xt - T.mt;
    const usd = m => fmtUSD(m * 1e6, true), nameOf = p => byIso.get(p) ? byIso.get(p).name : p;
    out.push(h("p", {class: "rlede"}, h("b", null, `Trade in goods, ${T.y}. `), "Arrows on the map point to the largest partners; thicker means more."));
    out.push(h("div", {class: "tiles three", style: "margin-top:12px"},
      tile("Exports", usd(T.xt), gdp ? `${Math.round(T.xt / gdp * 100)}% of GDP` : null), tile("Imports", usd(T.mt), gdp ? `${Math.round(T.mt / gdp * 100)}% of GDP` : null),
      tile(bal >= 0 ? "Surplus" : "Deficit", usd(Math.abs(bal)), bal >= 0 ? "sells more than it buys" : "buys more than it sells")));
    out.push(h("h3", null, f === "x" ? "Where its exports go" : "Where its imports come from", h("div", {class: "seg small", role: "group", "aria-label": "Direction"}, [["x", "Exports"], ["m", "Imports"]].map(([k, label]) =>
      h("button", {type: "button", "aria-pressed": String(f === k), onclick: () => { state.tflow = k; renderPanel(); if (onMap()) worldSpan(); }}, label)))));
    const top = T[f].length ? T[f][0][1] : 1;
    out.push(h("ol", {class: "rlist trade"}, T[f].map(([p, v], n) => {
      const q = byIso.get(p), b = h("button", {type: "button", title: q ? `Open ${q.name}` : null, onclick: () => { if (q) select(p, {force: true}); }},
        h("span", {class: "nm"}, q ? flag(q, "tiny") : null, nameOf(p)), h("span", {class: "num"}, fmtUSD(v * 1e6)), h("small", {class: "num"}, fmtShare(v / total * 100)),
        h("i", {class: "meter", style: `width:${Math.max(1.5, v / top * 100)}%;background:var(${f === "x" ? "--output" : "--people"})`}));
      const lit = on => { const o = flowShown && flowShown.items.find(i => i.p === p); if (o) { o.line.classList.toggle("hot", on); o.head.classList.toggle("hot", on); } };
      b.addEventListener("pointerenter", () => lit(true)); b.addEventListener("pointerleave", () => lit(false));
      return h("li", null, b);
    })));
    const three = d3.sum(T[f].slice(0, 3), x => x[1]) / total, fans = PLACES.filter(o => o.iso !== c.iso && TRADE.countries[o.iso] && TRADE.countries[o.iso].x.length && TRADE.countries[o.iso].x[0][0] === c.iso);
    out.push(h("p", {class: "cap", style: "margin-top:10px"}, `The top three account for ${Math.round(three * 100)}% of these ${f === "x" ? "exports" : "imports"}. Tap a partner to open its own trade.`,
      fans.length ? ` ${cap(the(c))} is the largest export market for ${fans.length === 1 ? "one country" : fans.length + " countries and territories"}: ${fans.sort((a, b) => TRADE.countries[b.iso].xt - TRADE.countries[a.iso].xt).slice(0, 5).map(o => o.name).join(", ")}${fans.length > 5 ? " and others" : ""}.` : ""));
    out.push(h("p", {class: "src"}, `Goods only; services are not included. Exports are valued as they leave the country, imports include freight and insurance, so two countries' records of the same trade differ. Source: IMF, International Trade in Goods by partner country, updated ${fmtDate(TRADE.built)}. `, linkBtn("Sources and method", () => openSources())));
    return out;
  }
  function syncLayers() { syncRegions(); syncFlows(); svg.classed("focus", !!(regShown || flowShown)); renderLegend(); renderChip(); }
  /* on a phone the profile sits below the map, so a chip on the map says what is selected and jumps to it */
  function renderChip() {
    const box = $("#selchip"), c = state.sel && byIso.get(state.sel); box.hidden = !c || !stacked.matches || !onMap(); $("#maphint").hidden = !!state.sel || hinted || !onMap();
    if (box.hidden) return;
    box.replaceChildren(flag(c, "tiny"), h("b", null, c.name), h("span", null, "see profile")); box.onclick = () => $("#panel").scrollIntoView({behavior: reduced ? "auto" : "smooth", block: "start"});
  }

  /* ---------- legend ---------- */
  function renderLegend() {
    const S = snap(), L = LENS[state.lens], n = L.breaks.length + 1, box = $("#legend"), mp = D.id === "mp";
    const ttl = h("div", {class: "ttl"}); let ticks, note;
    if (state.tz) {
      const now = new Date(), ramp = h("div", {class: "ramp one"});
      ttl.append(`Hours behind (−) or ahead (+) of your clock (${clock(now, homeOff(now))}, ${utcLabel(homeOff(now))})`);
      for (let k = 0; k < 9; k++) ramp.append(h("span", {class: "sw", style: `left:calc(${k / 9 * 100}% + 1px);width:calc(${100 / 9}% - 2px);background:${tzColour(k)}`}));
      ["−9h", "−6h", "−3h", "", "", "+3h", "+6h", "+9h"].forEach((t, j) => { if (t) ramp.append(h("span", {class: "tk num", style: `left:${(j + 1) / 9 * 100}%`}, h("b", null, t))); });
      ramp.append(h("span", {class: "tk num", style: "left:50%"}, h("b", null, "same")));
      box.replaceChildren(ttl, h("div", {class: "scale"}, ramp, h("span", {class: "nod"}, h("i", {class: "nightkey"}), "Night"))); return;
    }
    if (regShown) {
      const R = regionSnap(regShown.doc, S.year), who = byIso.get(regShown.iso), ramp = h("div", {class: "ramp"});
      ttl.append(`Regions of ${the(who)} in ${R.year}: GDP per person against the national average of ${fmtPc(R.base)}`);
      for (let k = 0; k < 8; k++) ramp.append(h("span", {class: "sw", style: `left:calc(${k / 8 * 100}% + 1px);width:calc(${100 / 8}% - 2px);background:var(--d${k})`}));
      RB.forEach((b, t) => ramp.append(h("span", {class: "tk num", style: `left:${(t + 1) / 8 * 100}%`}, h("b", null, ["½×", "⅔×", "0.8×", "1×", "1.25×", "1.5×", "2×"][t]), fmtTick(b * R.base))));
      box.replaceChildren(ttl, h("div", {class: "scale"}, ramp, h("span", {class: "nod"}, h("i"), "No data"))); return;
    }
    if (flowShown) {
      const who = byIso.get(flowShown.iso), x = flowShown.flow === "x";
      ttl.append(x ? `Where goods exported by ${the(who)} went in ${flowShown.y}` : `Where goods imported by ${the(who)} came from in ${flowShown.y}`);
      box.replaceChildren(ttl, h("div", {class: "flowkey"}, h("i", {class: x ? "x thin" : "m thin"}), "smaller", h("i", {class: x ? "x thick" : "m thick"}), "larger partner", h("span", null, "· arrows show the direction the goods travel")), ); return;
    }
    const early = mp && S.year < 1950 ? " Before 1950 these are reconstructions for benchmark years; a figure marked with a year is the nearest estimate available." : "";
    ({ticks, note} = L.legend(S, ttl, mp, early));
    const ramp = h("div", {class: "ramp"});
    for (let k = 0; k < n; k++) {
      const members = () => new Set([...S.m].filter(([, o]) => klass(o, S) === k).map(([iso]) => iso));
      const sw = h("button", {class: "sw", type: "button", style: `left:calc(${k / n * 100}% + 1px);width:calc(${100 / n}% - 2px);background:var(--${L.pre}${k})`, "aria-label": `Highlight class ${k + 1} of ${n}`});
      hoverHi(sw, members); ramp.append(sw);
    }
    ticks.forEach(([a, b], j) => ramp.append(h("span", {class: "tk num", style: `left:${(j + 1) / n * 100}%`}, h("b", null, a), b)));
    if (ticks.every(t => !t[1])) ramp.classList.add("one");
    ttl.append(h("button", {class: "info", type: "button", "aria-expanded": String(state.note), "aria-label": "How to read this", title: "How to read this", onclick: () => { state.note = !state.note; renderLegend(); }}, "?"));
    const anyEst = L.est && S.ents.some(o => o.est);
    box.replaceChildren(...[ttl, h("div", {class: "scale"}, ramp, h("span", {class: "nod"}, h("i"), "No data"), anyEst ? h("span", {class: "nod estkey"}, h("i"), "Estimate with a wide margin") : null), state.note ? h("p", {class: "note"}, note) : null].filter(Boolean));
  }

  /* ---------- small charts ---------- */
  function spark(arr, years, i, color) {
    const pts = arr.map((v, j) => v == null ? null : [years[j], v]).filter(Boolean); if (pts.length < 2) return null;
    const w = 76, ht = 22, x = d3.scaleLinear([years[0], years[years.length - 1]], [2, w - 3]), y = d3.scaleLinear(d3.extent(pts, d => d[1]), [ht - 3, 3]);
    return sv("svg", {class: "spark", width: w, height: ht, viewBox: `0 0 ${w} ${ht}`, "aria-hidden": "true"},
      sv("path", {d: d3.line().x(d => x(d[0])).y(d => y(d[1]))(pts), fill: "none", style: `stroke:${color || "var(--ink3)"};stroke-width:1.5`}),
      arr[i] != null ? sv("circle", {cx: x(years[i]), cy: y(arr[i]), r: 2.6, style: "fill:var(--ink);stroke:var(--panel);stroke-width:1.5"}) : null);
  }
  const panelWidth = () => Math.max(280, Math.min(560, $("#panel").clientWidth - 40));
  function shareChart(c) {
    const s = D.ser(c), years = D.years, n = years.length;
    const ps = s.pop.map((v, j) => v != null && D.wPop[j] ? v / D.wPop[j] * 100 : null), gs = s.gdp.map((v, j) => v != null && D.wGdp[j] ? v / D.wGdp[j] * 100 : null);
    const max = d3.max(ps.concat(gs).filter(v => v != null)); if (!max) return null;
    const w = panelWidth(), ht = 170, m = {t: 8, r: 8, b: 20, l: 44};
    const x = d3.scaleLinear([years[0], years[n - 1]], [m.l, w - m.r]), y = d3.scaleLinear([0, max * 1.1], [ht - m.b, m.t]).nice(3);
    const tf = v => v === 0 ? "0" : (v >= 1 ? sig(v, 2, true) : sig(v, 1, true)) + "%";
    const line = arr => d3.line().defined(d => d != null).x((d, j) => x(years[j])).y(d => y(d))(arr);
    const lone = arr => arr.map((v, j) => v != null && arr[j - 1] == null && arr[j + 1] == null ? j : -1).filter(j => j >= 0);
    const kP = h("b", {class: "num"}), kG = h("b", {class: "num"}), kY = h("span", {class: "num"});
    const keys = h("div", {class: "keys"}, h("span", null, h("i", {style: "border-color:var(--people)"}), "People ", kP), h("span", null, h("i", {style: "border-color:var(--output)"}), "Output ", kG), kY);
    const cross = sv("line", {y1: m.t, y2: ht - m.b, style: "stroke:var(--ink3);stroke-width:1"});
    const dP = sv("circle", {r: 3.5, style: "fill:var(--people);stroke:var(--panel);stroke-width:2"}), dG = sv("circle", {r: 3.5, style: "fill:var(--output);stroke:var(--panel);stroke-width:2"});
    const span = years[n - 1] - years[0], step = span > 120 ? 50 : 20, xt = d3.range(Math.ceil(years[0] / step) * step, years[n - 1] + 1, step);
    const svgEl = sv("svg", {class: "chart live", viewBox: `0 0 ${w} ${ht}`, width: w, height: ht, style: `max-width:${w}px`, role: "img", "aria-label": `${c.name}: share of world population and of world GDP, ${years[0]} to ${years[n - 1]}`},
      y.ticks(3).map(t => [sv("line", {class: "gl", x1: m.l, x2: w - m.r, y1: y(t), y2: y(t)}), sv("text", {x: m.l - 6, y: y(t) + 4, "text-anchor": "end"}, tf(t))]),
      xt.map(t => sv("text", {x: x(t), y: ht - 5, "text-anchor": "middle"}, t)),
      cross,
      sv("path", {d: line(ps) || "", fill: "none", style: "stroke:var(--people);stroke-width:2;stroke-linejoin:round"}),
      sv("path", {d: line(gs) || "", fill: "none", style: "stroke:var(--output);stroke-width:2;stroke-linejoin:round"}),
      lone(ps).map(j => sv("circle", {cx: x(years[j]), cy: y(ps[j]), r: 2, style: "fill:var(--people)"})),
      lone(gs).map(j => sv("circle", {cx: x(years[j]), cy: y(gs[j]), r: 2, style: "fill:var(--output)"})), dP, dG);
    function show(j) {
      const X = x(years[j]); cross.setAttribute("x1", X); cross.setAttribute("x2", X);
      for (const [d, arr, k] of [[dP, ps, kP], [dG, gs, kG]]) { if (arr[j] == null) { d.style.display = "none"; k.textContent = "no data"; } else { d.style.display = ""; d.setAttribute("cx", X); d.setAttribute("cy", y(arr[j])); k.textContent = fmtShare(arr[j]); } }
      kY.textContent = "of the world total, " + years[j];
    }
    const idx = e => { const r = svgEl.getBoundingClientRect(); return nearest(years, x.invert((e.clientX - r.left) / r.width * w)); };
    svgEl.addEventListener("pointermove", e => show(idx(e)));
    svgEl.addEventListener("pointerleave", () => show(state.i));
    svgEl.addEventListener("click", e => setYear(idx(e)));
    show(state.i);
    return [keys, svgEl];
  }
  function outlookChart(c) {
    if (!c.fc || !c.gr) return null;
    const last = W.years[1], back = d3.range(last - 4, last + 1).map(y => ({y, v: c.gr[y - W.years[0]], fc: false}));
    const ahead = c.fc.g.map((v, j) => ({y: c.fc.from + j, v, fc: true})), all = back.concat(ahead).filter(d => d.v != null);
    if (all.length < 4 || !ahead.some(d => d.v != null)) return null;
    const w = panelWidth(), ht = 118, m = {t: 16, r: 8, b: 20, l: 34};
    const lo = Math.min(0, d3.min(all, d => d.v)), hi = Math.max(0, d3.max(all, d => d.v));
    const y = d3.scaleLinear([lo, hi], [ht - m.b, m.t]).nice(3), x = d3.scaleBand(back.concat(ahead).map(d => d.y), [m.l, w - m.r]).padding(0.22);
    const firstFc = ahead.find(d => d.v != null), lastFc = ahead.filter(d => d.v != null).pop(), lastActual = back.filter(d => d.v != null).pop();
    const labelled = new Set([firstFc, lastFc, lastActual].filter(Boolean));
    return sv("svg", {class: "chart", viewBox: `0 0 ${w} ${ht}`, width: w, height: ht, style: `max-width:${w}px`, role: "img", "aria-label": `${c.name}: real GDP growth, ${last - 4} to ${last}, and IMF projections to ${c.fc.from + 4}`},
      y.ticks(3).map(t => [sv("line", {class: t === 0 ? "zero" : "gl", x1: m.l, x2: w - m.r, y1: y(t), y2: y(t)}), sv("text", {x: m.l - 6, y: y(t) + 4, "text-anchor": "end"}, (t > 0 ? "+" : t < 0 ? "−" : "") + Math.abs(t) + "%")]),
      all.map(d => {
        const top = Math.min(y(d.v), y(0)), hgt = Math.max(1, Math.abs(y(d.v) - y(0))), col = d.v < 0 ? "var(--r1)" : "var(--r4)";
        return [sv("rect", {x: x(d.y), y: top, width: x.bandwidth(), height: hgt, rx: 2, style: d.fc ? `fill:${col};fill-opacity:.28;stroke:${col};stroke-width:1` : `fill:${col}`}, sv("title", null, `${d.y}${d.fc ? " (IMF projection)" : ""}: ${fmtGr(d.v)}`)),
          labelled.has(d) ? sv("text", {x: x(d.y) + x.bandwidth() / 2, y: d.v < 0 ? y(d.v) + 12 : y(d.v) - 4, "text-anchor": "middle", style: "fill:var(--ink);font-weight:500"}, fmtGr(d.v)) : null];
      }),
      back.concat(ahead).filter((d, j) => j % 2 === 0 || d.y === last).map(d => sv("text", {x: x(d.y) + x.bandwidth() / 2, y: ht - 5, "text-anchor": "middle"}, d.y)));
  }

  /* ---------- panel ---------- */
  const INDS = [
    ["Economy", [["ppp", "GDP per person at purchasing power", v => "$" + nf(Number(v.toPrecision(3)))], ["infl", "Inflation", v => v.toFixed(1) + "%"], ["unemp", "Unemployment", v => v.toFixed(1) + "%"],
      ["trade", "Trade as a share of GDP", v => Math.round(v) + "%"], ["debt", "Government debt as a share of GDP", v => Math.round(v) + "%"], ["rd", "Research spending as a share of GDP", v => v.toFixed(2) + "%"]]],
    ["People", [["hdi", "Human Development Index", v => v.toFixed(3)], ["le", "Life expectancy", v => v.toFixed(1) + " years"], ["fert", "Births per woman", v => v.toFixed(2)], ["urb", "Urban population", v => Math.round(v) + "%"],
      ["a65", "Aged 65 and over", v => v.toFixed(1) + "%"], ["net", "Internet users", v => Math.round(v) + "%"], ["gini", "Gini index of inequality", v => v.toFixed(1)]]],
    ["State and environment", [["health", "Health spending as a share of GDP", v => v.toFixed(1) + "%"], ["mil", "Military spending as a share of GDP", v => v.toFixed(1) + "%"], ["co2", "CO₂ per person", v => v.toFixed(1) + " t"],
      ["renew", "Renewables in energy use", v => Math.round(v) + "%"], ["forest", "Forest cover", v => Math.round(v) + "%"]]]];
  const dist = {};
  for (const [, rows] of INDS) for (const [k] of rows) dist[k] = PLACES.map(c => c.ind && c.ind[k] ? c.ind[k][0] : null).filter(v => v != null).sort(d3.ascending);
  const pctile = (k, v) => Math.max(0, Math.min(1, d3.bisectLeft(dist[k], v) / Math.max(1, dist[k].length - 1)));
  const go = (iso, label) => linkBtn(label || byIso.get(iso).name, () => select(iso, {force: true}));
  const tile = (k, v, s, extra) => h("div", {class: "tile"}, h("div", {class: "k"}, k, extra), h("div", {class: "v num"}, v), s ? h("div", {class: "s"}, s) : null);
  const F = W.fetched || {};
  const sources = () => h("p", {class: "src"},
    D.id === "mp" ? "Population and GDP: Maddison Project Database 2023, in 2011 international dollars at purchasing power. " : "Population, GDP and indicators: World Bank, World Development Indicators; Taiwan and unpublished years from the IMF. ",
    `Updated ${fmtDate(W.built)}. `, linkBtn("Sources and method", () => openSources()), " ", freshBtn());

  const lucky = () => { const pool = PLACES.filter(c => D.ser(c) && c.iso !== state.sel); select(pool[Math.floor(Math.random() * pool.length)].iso, {force: true}); };
  function regionRows(S) {
    const mp = D.id === "mp", regs = (mp ? W.hist.regions : W.regions).map(r => ({name: r.name, pop: r.pop[S.i] != null ? r.pop[S.i] / D.wPop[S.i] * 100 : null, gdp: r.gdp[S.i] != null ? r.gdp[S.i] / D.wGdp[S.i] * 100 : null}))
      .filter(r => r.pop != null).sort((a, b) => b.pop - a.pop);
    if (!regs.length) return null;
    const max = d3.max(regs, r => Math.max(r.pop, r.gdp || 0));
    const members = name => new Set(ALL.filter(c => mp ? c.h && c.h.reg === name : c.region === name).map(c => c.iso));
    return [h("h3", null, `By region, ${S.year}`),
      h("div", {class: "keys"}, h("span", null, h("i", {style: "border-color:var(--people)"}), "Share of the world's people"), h("span", null, h("i", {style: "border-color:var(--output)"}), "Share of its output")),
      h("div", {class: "regs"}, regs.map(r => {
        const set = members(r.name);
        const row = h("button", {class: "reg", type: "button", title: "Show these countries on the map"},
          h("span", {class: "rn"}, r.name),
          h("span", {class: "rb"}, h("i", {style: `width:${r.pop / max * 100}%;background:var(--people)`}), h("b", {class: "num"}, fmtShare(r.pop))),
          h("span", {class: "rb"}, r.gdp != null ? [h("i", {style: `width:${r.gdp / max * 100}%;background:var(--output)`}), h("b", {class: "num"}, fmtShare(r.gdp))] : h("b", {class: "num none"}, "no estimate")));
        row.onclick = () => { if (stickyHi && stickyHi.region === r.name) stickyHi = null; else { stickyHi = () => set; stickyHi.region = r.name; } endTemp(); };
        hoverHi(row, () => set); return row;
      })),
      h("p", {class: "cap"}, (mp ? "Maddison's eight regions; Western Offshoots are the United States, Canada, Australia and New Zealand." : "The World Bank's seven regions.") + " Tap a region to light it up on the map.")];
  }
  function worldPanel(S) {
    const key = state.lens, R = S.rank[key], top = state.dir === "top";
    const list = (top ? R.list : R.list.slice().reverse()).slice(0, 12);
    const title = LENS[key].top[top ? 0 : 1], val = LENS[key].fmt;
    const max = d3.max(list, o => Math.abs(R.f(o))) || 1;
    const color = LENS[key].bar, Q = LENS[key].more, wq = Q && at(D, W.x, Q.key, S.i);
    return [
      h("h2", null, `The world in ${S.year}`),
      h("p", {class: "off"}, "Tap a country for its profile, regions and trade partners, drag the years to watch the weights shift, or ", linkBtn("open one at random", lucky), "."),
      h("div", {class: "tiles"},
        Q ? wideTile(`${Q.name}, world`, wq ? fmtM(Q, wq.v) : "no world figure", [wq && wq.old ? [h("em", null, `${wq.y} figure`), h("br")] : null, h("em", null, Q.what)], W.x[Q.key] ? spark(W.x[Q.key], D.years, S.i, `var(--${Q.ramp}4)`) : null) : null,
        tile("People", fmtPop(S.wPop, true), null, spark(D.wPop, D.years, S.i, "var(--people)")),
        tile("Output", fmtUSD(S.wGdp, true), h("em", null, D.units), spark(D.wGdp, D.years, S.i, "var(--output)")),
        tile("GDP per person", fmtPc(S.wPc), D.id === "mp" ? h("em", null, "2011 $") : null),
        tile(growthName(S), S.wGr != null ? fmtGr(S.wGr) : "no data", S.now && W.fc && W.fc.g[0] != null ? h("em", null, `IMF projects ${fmtGr(W.fc.g[0])} for ${W.fc.from}`) : null)),
      h("h3", null, title, h("span", {class: "seg small"},
        h("button", {type: "button", "aria-pressed": String(top), onclick: () => { state.dir = "top"; renderPanel(); }}, "Highest"),
        h("button", {type: "button", "aria-pressed": String(!top), onclick: () => { state.dir = "bottom"; renderPanel(); }}, "Lowest"))),
      list.length ? h("ol", {class: "rank"}, list.map((o, j) => h("li", null, h("button", {type: "button", "data-iso": o.c.iso, onclick: () => select(o.c.iso, {force: true})},
        h("span", {class: "n num"}, top ? j + 1 : R.list.length - j), flag(o.c), h("span", {class: "nm"}, o.c.name), h("span", {class: "num"}, val(o)),
        h("span", {class: "meter", style: `width:${Math.max(1.5, Math.abs(R.f(o)) / max * 100)}%;background:${color(o)}`}))))) : h("p", {class: "cap"}, "No figures for this year."),
      h("p", {class: "cap"}, `${R.list.length} economies with figures for ${S.year}.` + (S.cover < 0.97 ? ` Together they hold ${Math.round(S.cover * 100)}% of the world's people.` : "") + " The Table view lists them all."),
      regionRows(S),
      sources()];
  }

  function perspective(c, o, S) {
    const out = [];
    const hiBtn = (label, isos) => { const set = spread(S, isos); const b = linkBtn(label, () => { if (stickyHi && stickyHi.set === set) stickyHi = null; else { stickyHi = () => set; stickyHi.set = set; } endTemp(); }, "Hover to see them on the map; click to keep them lit"); hoverHi(b, () => set); return b; };
    const twin = (key, f) => { let best = null, bd = Infinity; for (const p of S.rank[key].list) { if (p.c === o.c) continue; const d = Math.abs(Math.log(f(p) / f(o))); if (d < bd) { bd = d; best = p; } } return best; };
    const stack = (key, f) => { const asc = S.rank[key].list.filter(p => p.c !== o.c).reverse(); let sum = 0, k = 0; while (k < asc.length && sum + f(asc[k]) <= f(o)) { sum += f(asc[k]); k++; } return asc.slice(0, k); };
    const was = S.now ? ["lives", "is", "has", "produces"] : ["lived", "was", "had", "produced"];
    if (o.pop) {
      const li = h("li", null, o.popShare >= 0.05 ? `One in every ${nf(Math.round(100 / o.popShare))} people on Earth ${was[0]} here. ` : `About ${sig(o.popShare * 1e4, 2)} in every million people on Earth ${S.now ? "live" : "lived"} here. `);
      const t = twin("pop", p => p.pop.v); if (t) li.append("Closest in population: ", go(t.c.iso), ` (${fmtPop(t.pop.v)}). `);
      const st = stack("pop", p => p.pop.v); if (st.length >= 3) li.append(`It ${was[2]} as many people as `, hiBtn(`the ${st.length} least populous economies combined`, st.map(p => p.c.iso)), ".");
      out.push(li);
    }
    if (o.gdp) {
      const li = h("li", null), t = twin("gdp", p => p.gdp.v); if (t) li.append(`Its economy ${was[1]} closest in size to `, go(t.c.iso), `'s (${fmtUSD(t.gdp.v * 1e6)}). `);
      const st = stack("gdp", p => p.gdp.v); if (st.length >= 3) li.append(`It ${was[3]} as much as `, hiBtn(`the ${st.length} smallest economies combined`, st.map(p => p.c.iso)), ".");
      if (li.childNodes.length) out.push(li);
    }
    if (o.pc) {
      const li = h("li", null, o.rel >= 1 ? `Output per person ${was[1]} ${fmtX(o.rel)} the world average. ` : `Output per person ${was[1]} ${Math.round(o.rel * 100)}% of the world average. `);
      const nb = (c.borders || []).map(b => S.m.get(b)).filter(p => p && p.pc && !p.via && !o.via);
      if (nb.length) { const richer = nb.filter(p => p.pc > o.pc).length, verb = S.now ? (richer === 1 ? "is" : "are") : (richer === 1 ? "was" : "were"); li.append(nb.length === 1 ? `Its one neighbour ${S.now ? "is" : "was"} ${richer ? "richer" : "poorer"} per person.` : `${richer === 0 ? "None" : richer === nb.length ? "All" : richer} of its ${nb.length} neighbours ${verb} richer per person.`); }
      out.push(li);
    }
    const s = D.ser(o.c);
    if (D.id === "wb") {
      const base = S.year > 2000 ? 2000 : S.year > 1980 ? 1980 : W.years[0], b = base - W.years[0];
      if (S.year > base && s.pop[b] != null && s.pop[S.i] != null) {
        let real = 1, ok = true; for (let j = b + 1; j <= S.i; j++) { if (s.gr[j] == null) { ok = false; break; } real *= 1 + s.gr[j] / 100; }
        out.push(h("li", null, `Since ${base}: population ${fmtX(s.pop[S.i] / s.pop[b])}` + (ok ? `, real GDP ${fmtX(real)}.` : ".")));
      }
    } else {
      const b = [1950, 1900, 1820].map(y => D.years.indexOf(y)).find(j => j >= 0 && j < S.i && s.pop[j] != null && s.gdp[j] != null && !(s.hy && s.hy[j]));
      if (b != null && s.pop[S.i] != null && s.gdp[S.i] != null && !(s.hy && s.hy[S.i])) out.push(h("li", null, `Since ${D.years[b]}: population ${fmtX(s.pop[S.i] / s.pop[b])}, real GDP ${fmtX(s.gdp[S.i] / s.gdp[b])}.`));
    }
    return out;
  }

  function figureTiles(c, o, S) {
    const R = S.rank, e = o.via || c;
    const reg = key => { if (!e.region) return ""; const l = R[key].list.filter(p => p.c.region === e.region), r = l.findIndex(p => p.c === o.c || p.c === e) + 1; return r ? ` · ${ordinal(r)} of ${l.length} in its region` : ""; };
    const rk = key => R[key].r.has(e.iso) ? `${ordinal(R[key].r.get(e.iso))} of ${R[key].list.length}` + reg(key) : "";
    const old = x => x && x.old ? h("em", null, ` · ${x.y} ${D.id === "mp" ? "estimate" : "figure"}`) : null, est = (k, x) => x && estimate(c, k, x.y) ? h("em", null, " · " + estimate(c, k, x.y)) : null;
    const s = D.ser(e), Q = LENS[state.lens].more, x = Q && o[Q.key], w = Q && at(D, W.x, Q.key, S.i);
    return h("div", {class: "tiles"},
      Q ? wideTile(Q.name, x ? [fmtM(Q, x.v), x.old ? h("small", {class: "yr"}, ` in ${x.y}`) : null] : "no data", [x ? [w ? `World ${fmtM(Q, w.v)} · ` : "", rk(Q.key), h("br")] : null, h("em", null, Q.what)], s.x && s.x[Q.key] ? spark(s.x[Q.key], D.years, S.i, `var(--${Q.ramp}4)`) : null) : null,
      tile("Population", o.pop ? fmtPop(o.pop.v, true) : "no data", o.pop ? [fmtShare(o.popShare) + " of the world", h("br"), rk("pop"), old(o.pop), est("pop", o.pop)] : null, spark(s.pop, D.years, S.i, "var(--people)")),
      tile(D.id === "mp" ? "GDP (PPP)" : "GDP", o.gdp ? fmtUSD(o.gdp.v * 1e6, true) : o.est ? h("span", {class: "rng"}, span2(o.est.gdp, estUSD)) : "no data", o.gdp ? [fmtShare(o.gdpShare) + " of the world", h("br"), rk("gdp"), old(o.gdp), est("gdp", o.gdp)] : o.est ? [span2(o.est.share, fmtShare) + " of the world", h("br"), h("em", null, `Estimates for ${o.est.year}, not ranked`)] : null, spark(s.gdp, D.years, S.i, "var(--output)")),
      tile("GDP per person", o.pc ? fmtPc(o.pc) : o.est && o.est.pc ? h("span", {class: "rng"}, span2(o.est.pc, estPc)) : "no data", o.pc ? [fmtX(o.rel) + " the world average", h("br"), rk("pc"), old(o.gdp)] : o.est && o.est.rel ? [span2(o.est.rel, fmtX) + " the world average", h("br"), h("em", null, `Estimates for ${o.est.year}, not ranked`)] : null),
      tile(`${growthName(S)}${S.prev != null && S.year - S.prev > 1 ? "" : ", " + S.year}`, o.gr ? fmtGr(o.gr.v) : "no data", o.gr ? [`World ${S.wGr != null ? fmtGr(S.wGr) : "n/a"}`, h("br"), rk("gr"), est("gr", o.gr)] : null));
  }

  const TABS = [["overview", "Overview"], ["regions", "Regions"], ["trade", "Trade"], ["economy", "Economy"], ["people", "People"], ["facts", "Facts"]];
  function indicatorGrid(c, names) {
    const I = c.ind || {}, groups = INDS.filter(([name]) => names.includes(name)).map(([name, rows]) => [name, rows.filter(([k]) => I[k])]).filter(([, rows]) => rows.length);
    if (!groups.length) return null;
    return h("div", {class: "inds"}, groups.map(([name, rows]) => [groups.length > 1 ? h("div", {class: "grp"}, name) : null, rows.map(([k, label, f]) => {
      const p = pctile(k, I[k][0]), wv = W.ind[k], rankNote = k === "hdi" && I[k][2] ? `, ranked ${ordinal(I[k][2])}` : "";
      return [h("div", {class: "l"}, label, " ", h("small", {class: "num"}, I[k][1] + rankNote)), h("div", {class: "val num"}, f(I[k][0])),
        h("div", {class: "strip", role: "img", "aria-label": `Higher than ${Math.round(p * 100)}% of economies`, title: `Higher than ${Math.round(p * 100)}% of economies` + (wv ? `. World: ${f(wv[0])}` : "")},
          wv ? h("span", {class: "w", style: `left:${pctile(k, wv[0]) * 100}%`}) : null, h("span", {class: "d", style: `left:${p * 100}%`}))];
    })]));
  }
  const stripNote = () => h("p", {class: "cap"}, "Each dot places the country among all economies, lowest on the left. The tick marks the world figure.");

  function countryPanel(c, S) {
    const o = S.m.get(c.iso), has = o && (o.pop || o.gdp), I = c.ind || {};
    const head = h("div", {class: "phead"},
      h("div", {class: "head"}, c.union ? null : flag(c), h("div", null, h("h2", null, c.name), c.official && c.official !== c.name ? h("p", {class: "off"}, c.official) : null),
        h("button", {class: "btn x", type: "button", onclick: () => select(null)}, "World view")));
    const sec = {overview: [], regions: [], trade: [], economy: [], people: [], facts: []};

    /* overview */
    const ov = sec.overview;
    if (!c.union) ov.push(h("div", {class: "chips"}, [c.region || c.sub, c.income && c.income !== "Not classified" ? c.income + " (World Bank)" : null, c.landlocked ? "Landlocked" : null].filter(Boolean).map(t => h("span", {class: "chip"}, t)),
      (() => { const now = new Date(), t = tzOf(c.iso, now); return t ? h("span", {class: "chip"}, `Now ${clock(now, t.main)} (${utcLabel(t.main)})` + (t.groups.length > 1 ? `, ${t.groups.length} clock times` : "")) : null; })(),
      hasRegions(c) ? h("button", {class: "chip go", type: "button", onclick: () => openTab("regions")}, `See its ${RIDX.countries[c.iso].n} regions`) : null,
      hasTrade(c) ? h("button", {class: "chip go", type: "button", onclick: () => openTab("trade")}, "See its trade partners") : null));
    if (!c.union && D.id === "wb" && o && o.ppp && o.pc && c.iso !== "USA") {
      const level = o.pc / o.ppp.v, rk = S.rank.ppp.r.get(c.iso);
      ov.push(h("p", {class: "callout buy"}, h("b", null, "What money buys. "), Math.abs(level - 1) < 0.03 ? `Prices in ${the(c)} are about the same as in the United States` : `Prices in ${the(c)} are about ${Math.round(Math.abs(1 - level) * 100)}% ${level < 1 ? "lower" : "higher"} than in the United States`,
        `, so its GDP of ${fmtPc(o.pc)} per person buys what ${fmtPc(o.ppp.v)} would buy there.`, rk ? ` That puts it ${ordinal(rk)} of ${S.rank.ppp.list.length} for buying power.` : ""));
    }
    if (c.iso === "USA" && D.id === "wb" && o && o.ppp) ov.push(h("p", {class: "callout buy"}, h("b", null, "What money buys. "), `Buying power is measured in dollars at United States prices, so here it equals GDP per person: ${fmtPc(o.ppp.v)}, ${ordinal(S.rank.ppp.r.get(c.iso))} of ${S.rank.ppp.list.length}.`));
    if (c.union) ov.push(h("p", {class: "callout"}, `A historical unit. Maddison reports it as one until all of its successors have figures of their own, so the atlas draws it on today's borders.`));
    if (o && o.via) ov.push(h("p", {class: "callout"}, `For ${S.year}, Maddison reports today's ${c.name} as part of `, go(o.via.iso, o.via.name), `. The figures below are for ${o.via.name} as a whole.`));
    if (!has) {
      ov.push(h("p", {class: "callout"}, !D.ser(c) ? (D.id === "mp" ? "The Maddison database has no estimates for this place. Switch to the period since 1960 for World Bank figures." : "The World Bank publishes no separate population or GDP figures for this territory.")
        : c.union ? `Not shown as a unit in ${S.year}: its successor states have their own figures.` : `No figures for ${S.year}. Other years are in the chart below.`));
    } else ov.push(figureTiles(c, o, S));
    if (o && o.est) {
      const E = o.est.E;
      ov.push(h("div", {class: "callout estbox"}, h("p", null, h("b", null, "A range, not a figure. "), `No reliable official GDP exists for ${the(c)}, so the atlas shows the lowest and highest of the credible estimates for ${E.year}: ${span2(o.est.gdp, estUSD)}`, o.est.pc ? `, or ${span2(o.est.pc, estPc)} per person` : "", `. The map colour uses the midpoint only to place it on the scale, and the country is left out of rankings and world comparisons.`),
        h("p", null, E.why), E.also ? h("p", null, E.also) : null,
        h("ul", null, E.sources.map(q => h("li", null, h("a", {href: q.url, target: "_blank", rel: "noopener"}, q.who), ": " + q.what + ".")))));
    }
    if (D.ser(c)) {
      const chart = shareChart(c);
      if (chart) ov.push(h("h3", null, "Its weight in the world"), chart, h("p", {class: "cap"}, "When the output line sits above the people line, the country is richer than the world average. Tap the chart to jump to a year."));
    }
    if (has && !o.via) { const pv = perspective(c, o, S); if (pv.length) ov.push(h("h3", null, `In perspective, ${S.year}`), h("ul", {class: "persp"}, pv)); }
    if (c.union) {
      ov.push(h("h3", null, "Shown on the territory of"), h("div", {class: "chips", style: "margin-top:0"}, c.members.filter(m => byIso.has(m)).map(m => h("button", {class: "chip", type: "button", onclick: () => select(m, {force: true})}, flag(byIso.get(m), "sm"), byIso.get(m).name))));
      ov.push(h("h3", null, "Read further"), h("ul", {class: "links"}, h("li", null, h("a", {href: "https://en.wikipedia.org/wiki/" + c.wiki, target: "_blank", rel: "noopener"}, "Wikipedia"), h("span", null, " · history and background"))));
      return [head, ...ov, sources()];
    }

    /* regions */
    if (hasRegions(c)) { const wanted = state.tab === "regions"; sec.regions = wanted ? regionsSection(c, S) : [true]; }
    if (hasTrade(c)) sec.trade = state.tab === "trade" ? tradeSection(c, S) : [true];

    /* economy */
    const oc = outlookChart(c), eco = indicatorGrid(c, ["Economy"]);
    if (oc) sec.economy.push(h("h3", null, "Growth, and what the IMF expects"), oc, h("p", {class: "cap"}, `Real GDP growth. Solid bars are outcomes to ${W.years[1]}; outlined bars are IMF projections.`));
    if (eco) sec.economy.push(h("h3", null, "Latest figures"), eco, stripNote());
    if (I.agr && I.ind && I.srv) {
      const parts = [["Agriculture", I.agr[0], "var(--s3)"], ["Industry", I.ind[0], "var(--s2)"], ["Services", I.srv[0], "var(--s1)"]];
      sec.economy.push(h("h3", null, `What the economy is made of, ${I.srv[1]}`), h("div", {class: "mix", role: "img", "aria-label": parts.map(p => `${p[0]} ${p[1].toFixed(0)}%`).join(", ")}, parts.map(p => h("i", {style: `flex:${p[1]} 0 0;background:${p[2]}`}))),
        h("div", {class: "mixk"}, parts.map(p => h("span", null, h("i", {style: `background:${p[2]}`}), p[0], " ", h("b", {class: "num", style: "color:var(--ink);font-weight:500"}, sig(p[1], 2) + "%")))),
        h("p", {class: "cap"}, "Share of GDP by value added. Taxes and subsidies make up the rest."));
    }

    /* people */
    const ppl = indicatorGrid(c, ["People", "State and environment"]);
    if (ppl) sec.people.push(h("h3", null, "Latest figures"), ppl, stripNote());

    /* facts */
    const latest = c.pop ? c.pop[c.pop.length - 1] : null, dens = latest && I.land ? latest / I.land[0] : null, area = I.surf ? I.surf[0] : c.area;
    const facts = [
      ["Capital", c.capital], ["Area", area ? nf(Math.round(area)) + " km²" : null], ["Density", dens ? sig(dens, 3) + " people per km² of land" : null],
      ["Languages", c.langs && c.langs.length ? c.langs.slice(0, 6).join(", ") + (c.langs.length > 6 ? ` and ${c.langs.length - 6} more` : "") : null],
      ["Currency", c.cur && c.cur.length ? c.cur.map(u => `${u.name} (${u.code})`).join(", ") : null],
      ["Head of state", c.hos], ["Head of government", c.hog],
      ["United Nations", c.un === "member" ? "Member state" : c.un === "observer" ? "Observer state" : null],
      ["Drives on the", c.drive], ["Calling code", c.idd], ["Web domain", c.tld],
      ["Time now", (() => { const now = new Date(), t = tzOf(c.iso, now); return !t ? null : t.groups.length === 1 ? `${clock(now, t.main)} (${utcLabel(t.main)}), ${aheadText(t.main - homeOff(now))}` : t.groups.map(q => `${q.city} ${clock(now, q.off)}`).join(", "); })()]].filter(f => f[1]);
    if (facts.length) sec.facts.push(h("dl", {class: "facts", style: "margin-top:16px"}, facts.map(([k, v]) => [h("dt", null, k), h("dd", null, v)])),
      c.hos && F.leaders_list ? h("p", {class: "cap"}, `Leaders as listed by UN Protocol on ${fmtDate(F.leaders_list)}.`) : null);
    const nb = (c.borders || []).filter(b => byIso.has(b));
    sec.facts.push(h("h3", null, nb.length ? `Neighbours (${nb.length})` : "Neighbours"), nb.length ? h("div", {class: "chips", style: "margin-top:0"}, nb.map(b => h("button", {class: "chip", type: "button", onclick: () => select(b, {force: true})}, flag(byIso.get(b), "sm"), byIso.get(b).name))) : h("p", {class: "cap", style: "margin:0"}, "No land borders."));
    const L = [], wp = t => "https://en.wikipedia.org/wiki/" + encodeURIComponent(t).replace(/%2F/g, "/");
    if (c.wiki) L.push([wp(c.wiki), "Wikipedia", "history, politics and geography"]);
    if (c.econ) L.push([wp(c.econ), "Wikipedia: " + c.econ.replace(/_/g, " "), "sectors, trade and policy"]);
    if (c.region && c.iso !== "TWN" && c.iso2) L.push([`https://data.worldbank.org/country/${c.iso2}`, "World Bank Open Data", "the source series behind this page"]);
    if (c.imf) L.push([`https://www.imf.org/external/datamapper/profile/${c.imf}`, "IMF DataMapper", "forecasts to the end of the decade"]);
    if (c.owid) L.push([`https://ourworldindata.org/country/${c.owid}`, "Our World in Data", "charts on health, energy and living standards"]);
    if (c.independent && c.pop) L.push([`https://oec.world/en/profile/country/${c.iso.toLowerCase()}`, "Observatory of Economic Complexity", "what it exports and to whom"]);
    if (c.voy) L.push(["https://en.wikivoyage.org/wiki/" + encodeURIComponent(c.voy), "Wikivoyage", "a traveller's guide"]);
    if (c.lat != null) L.push([`https://www.openstreetmap.org/#map=${c.area && c.area < 5000 ? 10 : c.area && c.area < 200000 ? 7 : 5}/${c.lat}/${c.lng}`, "OpenStreetMap", "the detailed map"]);
    if (L.length) sec.facts.push(h("h3", null, "Read further"), h("ul", {class: "links"}, L.map(([u, t, d]) => h("li", null, h("a", {href: u, target: "_blank", rel: "noopener"}, t), h("span", null, " · " + d)))));

    const avail = TABS.filter(([k]) => sec[k].length), tab = sec[state.tab] && sec[state.tab].length ? state.tab : avail[0][0];
    if (avail.length > 1) head.append(h("div", {class: "tabs", role: "tablist"}, avail.map(([k, label]) => h("button", {type: "button", role: "tab", "aria-selected": String(k === tab), onclick: () => openTab(k)}, label))));
    return tab === "regions" || tab === "trade" ? [head, ...sec[tab]] : [head, ...sec[tab], sources()];
  }
  /* frames the selected country together with the partners its arrows point to */
  function worldSpan() {
    if (mode === "globe") { const s = state.sel && geoStats().get(state.sel); if (s) spinTo([-s.ll[0], clamp(-s.ll[1], -50, 50)], 1, 800); return; }
    syncFlows(); let t = d3.zoomIdentity;
    if (flowShown && flowShown.items.length) {
      const pts = flowShown.items.flatMap(o => [flat(o.a), flat(o.b)]), x0 = d3.min(pts, q => q[0]), x1 = d3.max(pts, q => q[0]), y0 = d3.min(pts, q => q[1]), y1 = d3.max(pts, q => q[1]);
      const k = clamp(Math.min(Wd / Math.max(x1 - x0, 1), Hd / Math.max(y1 - y0, 1)) * 0.62, 1, 6);
      if (k > 1.15) t = inBox(d3.zoomIdentity.translate(Wd / 2, Hd / 2).scale(k).translate(-(x0 + x1) / 2, -(y0 + y1) / 2));
    }
    svg.transition().duration(reduced ? 0 : 650).call(zoom.transform, t);
  }
  function openTab(k) {
    state.tab = k; renderPanel(); $("#panel").scrollTop = 0; if (!state.sel || !onMap()) return;
    if (k === "regions") flyTo(state.sel, true); else if (k === "trade") worldSpan();
  }
  function renderPanel() {
    const S = snap(), c = state.sel && byIso.get(state.sel), panel = $("#panel");
    const before = new Map($$("#panel .rank button[data-iso]").map(b => [b.dataset.iso, b.getBoundingClientRect().top]));
    panel.replaceChildren(...(c ? countryPanel(c, S) : worldPanel(S)).flat(5).filter(Boolean));
    syncLayers();
    if (!reduced && !c && before.size) for (const b of $$("#panel .rank button[data-iso]")) {
      const was = before.get(b.dataset.iso); if (was == null) continue;
      const dy = was - b.getBoundingClientRect().top; if (Math.abs(dy) < 1 || Math.abs(dy) > 600) continue;
      b.style.transform = `translateY(${dy}px)`; b.getBoundingClientRect(); b.style.transition = "transform .25s ease-out"; b.style.transform = "";
    }
  }

  /* ---------- table ---------- */
  function renderTable() {
    const S = snap(), box = $("#tablebox"), sort = state.sort || {key: state.lens, dir: -1};
    const get = sort.key === "name" ? o => o.c.name : LENS[sort.key].raw;
    const rows = S.ents.slice().sort((a, b) => { const x = get(a), y = get(b); if (x == null) return y == null ? 0 : 1; if (y == null) return -1; return sort.dir * (sort.key === "name" ? x.localeCompare(y) : x - y); });
    const th = (key, label) => h("th", {"aria-sort": sort.key === key ? (sort.dir < 0 ? "descending" : "ascending") : null, scope: "col"},
      h("button", {type: "button", onclick: () => { state.sort = {key, dir: sort.key === key ? -sort.dir : key === "name" ? 1 : -1}; renderTable(); }}, label + (sort.key === key ? (sort.dir < 0 ? " ↓" : " ↑") : "")));
    const yr = x => x && x.old ? h("small", null, " " + x.y) : null, set = selSet(), Q = D.id === "wb" && LENS[state.lens].more;
    const cols = [
      ["pop", "Population", o => o.pop ? [fmtPop(o.pop.v), h("small", null, "  " + fmtShare(o.popShare)), yr(o.pop)] : "–"],
      ["gdp", "GDP", o => o.gdp ? [fmtUSD(o.gdp.v * 1e6), h("small", null, "  " + fmtShare(o.gdpShare)), yr(o.gdp)] : o.est ? [span2(o.est.gdp, estUSD), h("small", null, "  estimate")] : "–"],
      ["pc", "GDP per person", o => o.pc ? [fmtPc(o.pc), h("small", null, "  " + fmtX(o.rel))] : o.est && o.est.pc ? [span2(o.est.pc, estPc), h("small", null, "  estimate")] : "–"],
      D.id === "wb" ? ["ppp", "Buying power", o => o.ppp ? [fmtPc(o.ppp.v), h("small", null, "  " + fmtX(o.prel))] : "–"] : null,
      ["gr", "Growth", o => o.gr ? fmtGr(o.gr.v) : "–"],
      Q ? [Q.key, Q.short || Q.name, o => o[Q.key] ? [fmtM(Q, o[Q.key].v), yr(o[Q.key])] : "–"] : null].filter(Boolean);
    /* on a narrow screen the column the table is sorted by moves next to the names, where it can be seen without scrolling */
    if (stacked.matches) cols.sort((a, b) => (b[0] === sort.key) - (a[0] === sort.key));
    box.replaceChildren(h("table", null,
      h("caption", {style: "caption-side:bottom;text-align:left;padding:8px 10px;color:var(--ink3);font-size:12px"}, `${S.year} · ${D.units} · small figures are shares of the world total and multiples of the world average`),
      h("thead", null, h("tr", null, h("th", {scope: "col"}, h("button", {type: "button", disabled: true}, "#")), th("name", "Country"), cols.map(([k, label]) => th(k, label)))),
      h("tbody", null, rows.map((o, j) => h("tr", {class: set && set.has(o.c.iso) ? "sel" : null, onclick: () => select(o.c.iso, {force: true})},
        h("td", {class: "num"}, j + 1), h("td", null, h("span", {class: "nm"}, flag(o.c, "sm"), o.c.name)),
        cols.map(([, , cell]) => h("td", {class: "num"}, cell(o))))))));
  }

  /* ---------- bubbles ---------- */
  const bsvg = d3.select("#bubbles");
  const bAxes = bsvg.append("g"), bTrail = bsvg.append("path").attr("class", "trail"), bMarks = bsvg.append("g"), bNames = bsvg.append("g"), bEmpty = bsvg.append("text").attr("class", "empty");
  const bubName = new Map();
  const XT = [[1 / 32, "1/32×"], [1 / 16, "1/16×"], [1 / 8, "⅛×"], [1 / 4, "¼×"], [1 / 2, "½×"], [1, "1×"], [2, "2×"], [4, "4×"], [8, "8×"], [16, "16×"], [32, "32×"]];
  for (const c of PLACES.filter(c => c.pop || c.h).sort((a, b) => ((b.pop || b.h.pop).slice(-1)[0] || 0) - ((a.pop || a.h.pop).slice(-1)[0] || 0))) {
    const el = sv("g", {class: "bub", "data-iso": c.iso, style: "display:none"}, sv("circle", {r: 3}));
    const name = sv("text", {class: "bname", dy: "0.32em", style: "display:none"}, c.name);
    bMarks.node().append(el); bNames.node().append(name); bub.set(c.iso, el); bubName.set(c.iso, name);
  }
  function renderBubbles() {
    if (state.view !== "bubbles") return;
    const S = snap(), r = mapbox.getBoundingClientRect(), w = r.width, ht = r.height; if (w < 40 || ht < 40) return;
    const m = {t: 26, r: 16, b: 44, l: 44};
    const x = d3.scaleLog().base(2).domain([1 / 64, 64]).range([m.l, w - m.r]).clamp(true), y = d3.scaleLinear([10, 90], [ht - m.b, m.t]).clamp(true);
    const rad = d3.scaleSqrt([0, 20], [0, Math.max(16, Math.min(52, w / 20))]);
    bsvg.attr("viewBox", `0 0 ${w} ${ht}`);
    const every = w < 560 ? 2 : 1, world = leAt(W, S.year);
    bAxes.node().replaceChildren(
      ...d3.range(20, 91, 10).map(t => sv("g", null, sv("line", {class: "gl", x1: m.l, x2: w - m.r, y1: y(t), y2: y(t)}), sv("text", {x: m.l - 6, y: y(t) + 4, "text-anchor": "end"}, t))),
      ...XT.map(([v, lab], j) => sv("g", null, sv("line", {class: v === 1 ? "mid" : "gl", x1: x(v), x2: x(v), y1: m.t, y2: ht - m.b}), j % every === 0 || v === 1 ? sv("text", {x: x(v), y: ht - m.b + 14, "text-anchor": "middle"}, lab) : null)),
      sv("text", {class: "axis-title", x: (m.l + w - m.r) / 2, y: ht - 6, "text-anchor": "middle"}, `GDP per person relative to the world average of ${fmtPc(S.wPc)}, log scale`),
      sv("text", {class: "axis-title", x: 4, y: 12, "text-anchor": "start"}, "Life expectancy, years"),
      world != null ? sv("g", null, sv("line", {class: "mid", x1: m.l, x2: w - m.r, y1: y(world), y2: y(world)}), sv("text", {x: w - m.r, y: y(world) - 4, "text-anchor": "end"}, `World ${world.toFixed(1)}`)) : sv("g"),
      sv("g", {class: "sizekey"}, [10, 1].map(p => sv("circle", {cx: w - m.r - rad(10) - 4, cy: ht - m.b - 8 - rad(p), r: rad(p)})),
        sv("text", {x: w - m.r - 2 * rad(10) - 12, y: ht - m.b - 8 - 2 * rad(10) + 10, "text-anchor": "end"}, "10% of the world's people"),
        sv("text", {x: w - m.r - 2 * rad(10) - 12, y: ht - m.b - 10, "text-anchor": "end"}, "1%")));
    const items = new Map();
    for (const o of S.ents) { if (o.c.union || o.rel == null || !o.pop) continue; const life = leAt(o.c, S.year); if (life != null) items.set(o.c.iso, {o, life}); }
    const top = new Set([...items.values()].sort((a, b) => b.o.pop.v - a.o.pop.v).slice(0, w < 560 ? 5 : 9).map(d => d.o.c.iso));
    const boxes = [];
    for (const [iso, el] of bub) {
      const d = items.get(iso), label = bubName.get(iso);
      if (!d) { el.style.display = "none"; label.style.display = "none"; continue; }
      const R = Math.max(2.2, rad(d.o.popShare)), show = top.has(iso) || iso === state.sel, inside = R > 30;
      el.style.display = ""; el.style.transform = `translate(${x(d.o.rel)}px,${y(d.life)}px)`;
      el.firstChild.setAttribute("r", R); tint(el.firstChild, colour(klass(d.o, S)) || "var(--nodata)");
      label.style.display = show ? "" : "none";
      if (show) { label.style.transform = `translate(${x(d.o.rel)}px,${y(d.life)}px)`; label.setAttribute("x", inside ? 0 : R + 4); label.setAttribute("text-anchor", inside ? "middle" : "start");
        const tw = label.textContent.length * 7.4, x0 = x(d.o.rel) + (inside ? -tw / 2 : R + 4); boxes.push({iso, label, pop: d.o.pop.v, x0, x1: x0 + tw, y0: y(d.life) - 9, y1: y(d.life) + 9}); }
    }
    const kept = [];
    for (const b of boxes.sort((a, c) => (c.iso === state.sel) - (a.iso === state.sel) || c.pop - a.pop)) {
      if (kept.some(k => b.x0 < k.x1 + 2 && b.x1 > k.x0 - 2 && b.y0 < k.y1 && b.y1 > k.y0)) b.label.style.display = "none"; else kept.push(b);
    }
    bEmpty.attr("x", w / 2).attr("y", ht / 2).text(items.size ? "" : S.year < W.years[0] ? `Life expectancy figures begin in ${W.years[0]}. Move the slider forward to see the bubbles.` : `No figures to plot for ${S.year}.`);
    const c = state.sel && byIso.get(state.sel), pts = [];
    if (c && !c.union && items.has(c.iso)) for (let j = 0; j < D.years.length; j++) { const o = snap(j).m.get(c.iso), life = leAt(c, D.years[j]); if (o && !o.via && o.rel != null && life != null && D.years[j] >= W.years[0]) pts.push([x(o.rel), y(life)]); }
    bTrail.attr("d", pts.length > 1 ? d3.line()(pts) : null);
    markSel(); endTemp();
  }
  bsvg.on("pointermove", e => { if (e.pointerType === "touch") return; const t = e.target.closest(".bub"); if (t) tipFor(t, e, true); else tip.hidden = true; });
  bsvg.on("pointerleave", () => { tip.hidden = true; });
  bsvg.on("click", e => { const t = e.target.closest(".bub"); tip.hidden = true; select(t ? t.dataset.iso : null, {fly: false}); });

  /* ---------- sources dialog ---------- */
  const dlg = $("#sources");
  function openSources() {
    $("#srcBuilt").textContent = `These figures were built on ${fmtDate(W.built)}.`; $("#srcFresh").replaceChildren(freshBtn());
    $("#srcEst").replaceChildren(...(EST ? Object.entries(EST.countries).map(([iso, E]) => h("li", null, h("b", null, byIso.get(iso).name), ` (${E.year}): ${span2(E.gdp.map(v => v * 1e6), estUSD)}. `, E.sources.map((q, n) => [n ? "; " : "", h("a", {href: q.url, target: "_blank", rel: "noopener"}, q.who)]), ".")) : []));
    $("#srcMore").replaceChildren(...(MORE ? MORE.list.map(q => h("li", null, h("b", null, q.name), `: ${q.what} `, h("a", {href: q.url, target: "_blank", rel: "noopener"}, q.source), "." + (q.note ? " " + q.note : ""))) : []));
    $("#srcTz").textContent = TZ ? `Release ${TZ.tzdb}, ${Object.keys(TZ.zones).length} countries and territories.` : "";
    $("#srcWb").textContent = F.wb ? `Release of ${fmtDate(F.wb)}.` : "";
    $("#srcImf").textContent = F.imf ? `Read on ${fmtDate(F.imf)}.` : "";
    $("#srcHdi").textContent = F.hdi_report ? `${F.hdi_report} report.` : "";
    $("#srcUn").textContent = F.leaders_list ? `List dated ${fmtDate(F.leaders_list)}.` : "";
    $("#srcIso").textContent = F.currency_list ? `List published ${fmtDate(F.currency_list)}.` : "";
    $("#srcTrade").textContent = TRADE ? `${Object.keys(TRADE.countries).length} countries, fetched ${fmtDate(TRADE.built)}.` : "";
    $("#srcReg").textContent = RIDX ? `${Object.keys(RIDX.countries).length} countries, fetched ${fmtDate(RIDX.built)}.` : "";
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  }
  $("#about").onclick = openSources;
  $("#srcClose").onclick = () => dlg.close();
  dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });

  /* ---------- state changes ---------- */
  let raf = 0;
  function refresh() {
    if (stickyHi && stickyHi.set) stickyHi = null;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => { paint(); renderInsight(); renderLegend(); renderPanel(); if (state.view === "table") renderTable(); if (state.view === "bubbles") renderBubbles(); writeHash(); });
  }
  function select(iso, opts = {}) {
    if (iso && !byIso.has(iso)) return;
    if ((iso || null) !== state.sel) state.reg = null;
    if (iso) hinted = true;
    state.sel = iso || null; if (!state.sel) state.base = "world";
    markSel(); refresh();
    if (state.sel) {
      if (onMap() && state.tab === "trade" && hasTrade(byIso.get(state.sel))) { if (opts.fly !== false) worldSpan(); }
      else if (onMap() && opts.fly !== false) flyTo(state.sel, opts.force || (state.tab === "regions" && hasRegions(byIso.get(state.sel))));
      const p = $("#panel"); p.scrollTop = 0;
      if (stacked.matches && opts.force) p.scrollIntoView({behavior: reduced ? "auto" : "smooth", block: "start"});
    }
  }
  function syncYear() { const n = D.years.length; $("#yr").max = n - 1; $("#yr").value = state.i; $("#yrOut").textContent = D.years[state.i]; $("#yrFirst").textContent = D.years[0]; $("#yr").setAttribute("aria-valuetext", D.years[state.i]); }
  function setYear(i) { state.i = Math.max(0, Math.min(D.years.length - 1, i)); syncYear(); refresh(); }
  function setLens(k) { if (state.tz) setTz(false); state.lens = k; state.sort = null; stickyHi = null; syncLens(); refresh(); }
  function setDs(id) {
    if (!DS[id] || id === state.ds) return;
    const year = D.years[state.i]; play(false);
    state.ds = id; D = DS[id]; state.i = nearest(D.years, year); state.sort = null; stickyHi = null;
    syncLens();
    const c = state.sel && byIso.get(state.sel); if (c && c.union && id === "wb") state.sel = null;
    for (const b of $$("#era button")) b.setAttribute("aria-pressed", String(b.dataset.ds === id));
    syncYear(); markSel(); refresh();
  }
  const onMap = () => state.view === "map" || state.view === "globe";
  function setView(v) {
    state.view = v; for (const b of $$("[data-view]")) b.setAttribute("aria-pressed", String(b.dataset.view === v));
    $("#colmap").classList.toggle("table", v === "table"); $("#tablebox").hidden = v !== "table";
    $("#map").toggleAttribute("hidden", !onMap()); $("#bubbles").toggleAttribute("hidden", v !== "bubbles"); $("#zoomer").hidden = !onMap();
    mapbox.classList.toggle("tall", v === "bubbles" || v === "globe"); mapbox.classList.toggle("space", onMap()); tip.hidden = true;
    if (state.tz && !onMap()) setTz(false);
    renderInsight(); writeHash(); syncLayers();
    if (v === "table") renderTable(); else requestAnimationFrame(() => { if (onMap()) layout(); else renderBubbles(); });
  }
  $("#lens").addEventListener("click", e => { const b = e.target.closest("button[data-lens]"); if (b) setLens(b.dataset.lens); });
  $("#era").addEventListener("click", e => { const b = e.target.closest("button[data-ds]"); if (b) setDs(b.dataset.ds); });
  for (const b of $$("[data-view]")) b.onclick = () => setView(b.dataset.view);
  $("#yr").addEventListener("input", e => { play(false); setYear(+e.target.value); });
  let timer = null;
  function play(on) {
    clearInterval(timer); timer = null;
    if (on) { if (state.i >= D.years.length - 1) setYear(0); timer = setInterval(() => { if (state.i >= D.years.length - 1) play(false); else setYear(state.i + 1); }, 280); }
    const b = $("#play"); b.textContent = on ? "Pause" : "Play"; b.setAttribute("aria-pressed", String(!!on));
  }
  $("#play").onclick = () => play(!timer);
  document.addEventListener("keydown", e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
    if (e.key === "Escape" && state.sel && document.activeElement !== $("#q") && !dlg.open) select(null);
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !typing && !dlg.open && !e.metaKey && !e.ctrlKey && !e.altKey) { play(false); setYear(state.i + (e.key === "ArrowRight" ? 1 : -1)); }
  });
  /* the address remembers what is on screen, e.g. #deu-2025-gdp-wb-map, so a link reopens the same view */
  function writeHash() {
    const tag = [state.sel ? state.sel.toLowerCase() : "world", D.years[state.i], state.lens, state.ds, state.view].join("-");
    try { if (location.hash !== "#" + tag) history.replaceState(null, "", "#" + tag); } catch (e) { /* some viewers do not allow it */ }
  }
  function readHash() {
    const parts = location.hash.slice(1).toLowerCase().split("-"); if (parts.length < 2) return;
    let sel = state.sel, year = null, lens = state.lens, ds = state.ds, view = state.view;
    for (const t of parts) {
      if (isLens(t)) lens = t; else if (t === "wb" || t === "mp") ds = t; else if (["map", "globe", "bubbles", "table"].includes(t)) view = t;
      else if (/^\d{4}$/.test(t)) year = +t; else if (t === "world") sel = null; else if (byIso.has(t.toUpperCase())) sel = t.toUpperCase();
    }
    if (ds !== state.ds) setDs(ds);
    if (lens !== state.lens) setLens(lens);
    if (year != null) setYear(nearest(D.years, year));
    if (sel !== state.sel && !(sel && byIso.get(sel).union && state.ds === "wb")) select(sel, {force: true});
    if (view !== state.view) setView(view);
  }
  window.addEventListener("hashchange", readHash);

  /* ---------- search ---------- */
  const q = $("#q"), ql = $("#qlist"); let hits = [], active = 0;
  const size = c => (c.pop ? c.pop[c.pop.length - 1] : 0) || 0;
  function showHits() {
    const t = norm(q.value.trim());
    const tier = c => norm(c.name) === t || c.iso.toLowerCase() === t ? 0 : norm(c.name).startsWith(t) ? 1 : 2;
    hits = !t ? [] : PLACES.filter(c => c.search.includes(t)).sort((a, b) => tier(a) - tier(b) || size(b) - size(a)).slice(0, 8);
    active = 0; ql.hidden = !hits.length;
    ql.replaceChildren(...hits.map((c, j) => h("li", {role: "option", "aria-selected": String(j === active), onpointerdown: e => { e.preventDefault(); pick(c); }}, flag(c, "sm"), c.name, h("small", null, (c.capital || "").split(/[;,(]/)[0].trim()))));
  }
  function pick(c) { q.value = ""; ql.hidden = true; q.blur(); select(c.iso, {force: true}); }
  q.addEventListener("input", showHits);
  q.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { if (!hits.length) return; e.preventDefault(); active = (active + (e.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length; [...ql.children].forEach((li, j) => li.setAttribute("aria-selected", String(j === active))); }
    else if (e.key === "Enter" && hits[active]) pick(hits[active]);
    else if (e.key === "Escape") { q.value = ""; ql.hidden = true; }
  });
  q.addEventListener("blur", () => { ql.hidden = true; });

  /* ---------- go ---------- */
  syncYear();
  syncLens();
  for (const b of $$("#era button")) b.setAttribute("aria-pressed", String(b.dataset.ds === state.ds));
  layout(); renderInsight(); renderLegend(); renderPanel();
  if (state.view !== "map") setView(state.view);
  if (location.hash.length > 1) readHash();
  let rt = 0, lastW = mapbox.clientWidth, lastH = mapbox.clientHeight;
  new ResizeObserver(() => { clearTimeout(rt); rt = setTimeout(() => {
    if (state.view === "table") return;
    if (Math.abs(mapbox.clientWidth - lastW) < 2 && Math.abs(mapbox.clientHeight - lastH) < 2) return;
    lastW = mapbox.clientWidth; lastH = mapbox.clientHeight;
    if (onMap()) layout(); else renderBubbles();
    if (state.sel) renderPanel();
  }, 120); }).observe(mapbox);
}
})();
