{
const fr = document.documentElement.lang.startsWith("fr"), loc = fr ? "fr-CA" : "en-CA";
const $$ = (s, e = document) => [...e.querySelectorAll(s)];

// données trop vieilles : on le dit
const age = (Date.now() - new Date(document.body.dataset.genere)) / 864e5;
const per = document.getElementById("perime");
if (per && age > 5) per.hidden = false;

// ── liste des titres : recherche, secteur, tri ──
const liste = document.getElementById("liste");
if (liste) {
  const q = document.getElementById("q"), s = document.getElementById("s"), corps = liste.tBodies[0];
  const sans = v => v.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const filtrer = () => {
    let n = 0;
    for (const r of corps.rows) {
      r.hidden = !(sans(r.dataset.q).includes(sans(q.value.trim())) && (!s.value || r.dataset.s === s.value));
      if (!r.hidden) n++;
    }
    document.getElementById("rien").hidden = n > 0;
  };
  q.addEventListener("input", filtrer); s.addEventListener("change", filtrer); filtrer();
  $$("thead th", liste).forEach((th, i) => {
    if (!th.dataset.tri) return;
    const b = document.createElement("button"); b.type = "button"; b.textContent = th.textContent; th.replaceChildren(b);
    b.addEventListener("click", () => {
      const num = th.dataset.tri === "num", sens = th.getAttribute("aria-sort") === (num ? "descending" : "ascending") ? !num : num;
      $$("thead th", liste).forEach(x => x.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", sens ? "descending" : "ascending");
      const val = r => num ? (r.cells[i].dataset.v === "" ? null : +r.cells[i].dataset.v) : r.cells[i].textContent.trim();
      corps.append(...[...corps.rows].sort((a, b) => {
        const x = val(a), y = val(b);
        if (x === null || y === null) return (x === null) - (y === null);   // sans donnée : toujours à la fin
        return (num ? x - y : x.localeCompare(y, loc)) * (sens ? -1 : 1);
      }));
    });
  });
}

// ── graphiques ──
const cache = {}, lire = u => cache[u] ??= fetch(u).then(r => { if (!r.ok) throw Error(r.status); return r.json(); });
const jour = d => { const [a, m, j] = d.split("-"); return new Date(+a, m - 1, +j); };
const dLong = d => jour(d).toLocaleDateString(loc, { day: "numeric", month: "long", year: "numeric" });
const svgEl = (n, a, p) => { const e = document.createElementNS("http://www.w3.org/2000/svg", n); for (const k in a) e.setAttribute(k, a[k]); p?.append(e); return e; };
const moy7 = v => v.map((_, i) => { const f = v.slice(Math.max(0, i - 6), i + 1).filter(x => x != null); return i < 6 || !f.length ? null : f.reduce((a, b) => a + b, 0) / f.length; });

function preparer(type, j, n) {
  if (type === "cours") return { d: j.d.slice(-n), s: [j.c, j.m50, j.m200].map(v => v.slice(-n)) };
  if (type === "wiki") return { d: j.wiki.d.slice(6), s: [moy7(j.wiki.v).slice(6)], zero: true };
  if (type === "fg") {
    const c = new Map(j.fgc.d.map((d, i) => [d, j.fgc.v[i]])), a = new Map(j.fg.d.map((d, i) => [d, j.fg.v[i]]));
    const d = [...new Set([...j.fg.d, ...j.fgc.d])].sort().slice(-365);
    return { d, s: [d.map(x => a.get(x) ?? null), d.map(x => c.get(x) ?? null)], min: 0, max: 100 };
  }
  const ks = ["SP500", "NASDAQ", "TSX"].filter(k => j[k]), d = j.SP500.d.slice(-252);
  return { d, s: ks.map(k => { const m = new Map(j[k].d.map((x, i) => [x, j[k].v[i]])); const v = d.map(x => m.get(x) ?? null), b = v.find(x => x != null); return v.map(x => x == null ? null : (x / b - 1) * 100); }), pct: true };
}
function pas(a, b, n) { const r = (b - a) / n, p = 10 ** Math.floor(Math.log10(r)); return p * [1, 2, 2.5, 5, 10].find(m => m * p >= r); }

for (const g of $$(".graphe")) {
  const noms = g.dataset.noms.split("|"), type = g.dataset.type;
  let n = 252, data = null, prep = null, dernier = -1;
  const fmt = type === "cours" ? v => v.toLocaleString(loc, { style: "currency", currency: g.dataset.devise, currencyDisplay: "narrowSymbol" })
    : v => (prep.pct && v > 0 ? "+" : "") + v.toLocaleString(loc, { maximumFractionDigits: prep.pct ? 1 : 0 }) + (prep.pct ? (fr ? "\u00a0%" : "%") : "");
  const axe = type === "cours" ? v => v.toLocaleString(loc) : fmt;
  if (noms.length > 1) {
    const l = document.createElement("div"); l.className = "legende"; g.before(l);
    noms.forEach((x, i) => { const s = document.createElement("span"), c = document.createElement("i"); c.style.background = `var(--s${i + 1})`; s.append(c, x); l.append(s); });
  }
  const bulle = document.createElement("div"); bulle.className = "bulle"; bulle.hidden = true;
  let montrer = () => {};
  const dessiner = () => {
    if (!data) return;
    prep = preparer(type, data, n);
    const W = g.clientWidth, H = g.clientHeight, G = 54, D = 8, T = 10, B = 30, N = prep.d.length;
    if (!W || N < 2) return;
    const tous = prep.s.flat().filter(v => v != null);
    let a = prep.min ?? (prep.zero ? 0 : Math.min(...tous)), b = prep.max ?? Math.max(...tous);
    if (a === b) b = a + 1;
    const p = pas(a, b, 5);
    if (prep.min == null) { a = Math.floor(a / p) * p; b = Math.ceil(b / p) * p; }
    const X = i => G + i * (W - G - D) / (N - 1), Y = v => T + (b - v) / (b - a) * (H - T - B);
    const svg = svgEl("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" });
    for (let v = a; v <= b + p / 1e6; v += p) {
      const y = Y(v); svgEl("line", { x1: G, x2: W - D, y1: y, y2: y, class: "grille" }, svg);
      svgEl("text", { x: G - 9, y: y + 4, "text-anchor": "end" }, svg).textContent = axe(+v.toFixed(4));
    }
    const nb = Math.max(2, Math.floor((W - G) / 120));
    for (let k = 0; k < nb; k++) {
      const i = Math.round((k + .5) * (N - 1) / nb);
      svgEl("text", { x: X(i), y: H - 8, "text-anchor": "middle" }, svg).textContent = jour(prep.d[i]).toLocaleDateString(loc, N > 400 ? { month: "short", year: "numeric" } : N > 150 ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" });
    }
    prep.s.forEach((v, k) => {
      let d = "", leve = true;
      v.forEach((y, i) => { if (y == null) { leve = type !== "fg" && type !== "indices" ? true : leve; return; } d += `${leve ? "M" : "L"}${X(i).toFixed(1)} ${Y(y).toFixed(1)}`; leve = false; });
      svgEl("path", { d, class: "ligne", style: `stroke:var(--s${k + 1})` }, svg);
    });
    const cur = svgEl("line", { y1: T, y2: H - B, class: "curseur", visibility: "hidden" }, svg);
    const pts = prep.s.map((_, k) => svgEl("circle", { r: 4.5, visibility: "hidden", style: `fill:var(--s${k + 1});stroke:var(--fond);stroke-width:2` }, svg));
    g.replaceChildren(svg, bulle);
    montrer = i => {
      dernier = i;
      const cache = i < 0; bulle.hidden = cache; cur.setAttribute("visibility", cache ? "hidden" : "visible");
      if (cache) { pts.forEach(c => c.setAttribute("visibility", "hidden")); return; }
      cur.setAttribute("x1", X(i)); cur.setAttribute("x2", X(i));
      const t = document.createElement("div"); t.textContent = dLong(prep.d[i]); bulle.replaceChildren(t);
      prep.s.forEach((v, k) => {
        const c = pts[k]; if (v[i] == null) { c.setAttribute("visibility", "hidden"); return; }
        c.setAttribute("cx", X(i)); c.setAttribute("cy", Y(v[i])); c.setAttribute("visibility", "visible");
        const l = document.createElement("div"), cle = document.createElement("i"), val = document.createElement("b");
        cle.style.background = `var(--s${k + 1})`; val.textContent = fmt(v[i]); l.append(cle, val, noms[k]); bulle.append(l);
      });
      const x = X(i), w = bulle.offsetWidth; bulle.style.left = Math.max(0, Math.min(W - w, x > W / 2 ? x - w - 14 : x + 14)) + "px";
    };
    g._i = x => Math.max(0, Math.min(N - 1, Math.round((x - G) / (W - G - D) * (N - 1)))); g._n = N;
  };
  g.tabIndex = 0; g.setAttribute("role", "img");
  g.addEventListener("pointermove", e => g._i && montrer(g._i(e.clientX - g.getBoundingClientRect().left)));
  g.addEventListener("pointerleave", () => montrer(-1)); g.addEventListener("blur", () => montrer(-1));
  g.addEventListener("keydown", e => {
    if (!g._n || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    e.preventDefault(); montrer(Math.max(0, Math.min(g._n - 1, (dernier < 0 ? g._n - 1 : dernier) + (e.key === "ArrowLeft" ? -1 : 1))));
  });
  const boutons = $$(".periodes button", g.parentElement);
  boutons.forEach(b => b.addEventListener("click", () => { n = +b.dataset.n; boutons.forEach(x => x.setAttribute("aria-pressed", x === b)); dernier = -1; bulle.hidden = true; dessiner(); }));
  lire(g.dataset.src).then(j => {
    data = j; prep = preparer(type, j, n);
    const f = prep.s[0].filter(v => v != null).at(-1);
    g.setAttribute("aria-label", `${noms[0]} : ${fmt(f)}, ${dLong(prep.d.at(-1))}`);
    new ResizeObserver(dessiner).observe(g);
  }).catch(() => { const p = document.createElement("p"); p.className = "vide"; p.textContent = fr ? "Le graphique n'a pas pu être chargé. Rechargez la page pour réessayer." : "The chart could not be loaded. Reload the page to try again."; g.style.height = "auto"; g.replaceChildren(p); });
}
}
