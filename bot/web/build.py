"""
build.py — Construit le site public bilingue : des pages HTML ordinaires, une adresse par page, sans serveur.

  python bot/web/build.py --out _site            (adresse publique : variable SITE_URL)
  python bot/web/build.py --out _site --local    (liens vers index.html, pour ouvrir le site depuis le disque)

Lit seulement docs/data (rempli par bot/main.py). Une donnée absente s'affiche « n. d. » ou la section l'annonce;
rien n'est inventé. Les textes français et anglais sont côte à côte dans les modèles : t("français", "english").
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

ICI = Path(__file__).resolve().parent
DEPOT = ICI.parent.parent
sys.path.insert(0, str(ICI))
from textes import CANAUX, INDUSTRIES, METEO, SOURCES, TENDANCE, SIGNAL, VIGILANCE, raisons, contexte, vues_wiki   # noqa: E402

DEFAUT_URL = "https://vinceleber.github.io/pinsonboursier"
LANGUES = ("fr", "en")
CHEMINS = {"accueil": ("", ""), "titres": ("titres/", "stocks/"), "secteurs": ("secteurs/", "sectors/"),
           "marche": ("marche/", "market/"), "methode": ("methode/", "method/"), "avis": ("avis/", "disclaimer/")}
MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
FONDS = {"SPY", "QQQ", "IWM", "DIA", "VOO", "VTI", "TQQQ", "SQQQ", "SOXL", "SOXS", "UVXY", "VXX", "SMH", "GLD", "SLV", "TLT", "IBIT"}


def lire_reg(p: Path):
    m = re.match(r'^SI\.reg\("[^"]*",(.*)\);\s*$', p.read_text(encoding="utf-8"), re.S)
    return json.loads(m.group(1))


def slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


# ── formats selon la langue ─────────────────────────────────────────────────
class Format:
    def __init__(self, lang):
        self.fr = lang == "fr"
        self.nd = "n. d." if self.fr else "n/a"

    def nombre(self, v, d=0):
        if v is None:
            return self.nd
        s = f"{abs(v):,.{d}f}"
        if self.fr:
            s = s.replace(",", "\u202f").replace(".", ",")
        return ("−" if v < 0 and float(f"{v:.{d}f}") else "") + s

    def pct(self, v, d=1, signe=True):
        if v is None:
            return self.nd
        n = self.nombre(v, d)
        if signe and not n.startswith("−") and float(f"{v:.{d}f}"):
            n = "+" + n
        return n + ("\u00a0%" if self.fr else "%")

    def prix(self, v, t=""):
        if v is None:
            return self.nd
        ca = t.endswith((".TO", ".V"))
        n = self.nombre(v, 2)
        return (n + "\u00a0$" + ("\u00a0CA" if ca else "")) if self.fr else (("CA$" if ca else "$") + n)

    def grand(self, musd):
        """Capitalisation, en millions de dollars."""
        if musd is None:
            return self.nd
        if musd >= 1e6 and not self.fr:
            return f"${self.nombre(musd / 1e6, 2)}T"
        d = 1 if musd < 10_000 else 0
        return f"{self.nombre(musd / 1e3, d)}\u00a0G$" if self.fr else f"${self.nombre(musd / 1e3, d)}B"

    def date(self, iso, annee=True):
        d = date.fromisoformat(iso[:10])
        if self.fr:
            return f"{'1er' if d.day == 1 else d.day} {MOIS_FR[d.month - 1]}" + (f" {d.year}" if annee else "")
        return f"{MOIS_EN[d.month - 1]} {d.day}" + (f", {d.year}" if annee else "")

    def liste(self, xs):
        xs = list(xs)
        return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + (" et " if self.fr else " and ") + xs[-1] if xs else ""


# ── préparation des données ─────────────────────────────────────────────────
def etincelle(vals, w=96, h=28):
    v = [x for x in (vals or []) if x is not None]
    if len(v) < 2:
        return Markup("")
    lo, hi = min(v), max(v)
    k = (hi - lo) or 1
    pts = " ".join(f"{i * w / (len(v) - 1):.1f},{h - 3 - (x - lo) / k * (h - 6):.1f}" for i, x in enumerate(v))
    return Markup(f'<svg class="etincelle" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true"><polyline points="{pts}"/></svg>')


def placer(titres, n=11):
    """Position des titres sur l'écran du radar : le plus discuté au centre, puis on s'éloigne selon le classement."""
    out = []
    for rang, x in enumerate(titres[:n]):
        r = 58 + 152 * (rang / max(1, n - 1)) ** 0.8
        meilleur = None
        for i in range(48):
            a = math.radians(i * 7.5 + 3)
            px, py = 250 + r * math.cos(a), 250 + r * math.sin(a)
            if px < 240 and py > 245:                            # coin réservé à Pinpin
                continue
            ecart = min([math.hypot((px - q["x"]) * 0.62, (py - q["y"]) * 1.25) for q in out] or [999])
            ecart = min(ecart, 90) + (0.02 * i if not out else 0)
            if meilleur is None or ecart > meilleur[0] + 0.01:
                meilleur = (ecart, px, py)
        out.append({"t": x["t"], "x": round(meilleur[1], 1), "y": round(meilleur[2], 1), "r": 5 + x["thermo"] * 1.4,
                    "genre": "precoce" if x.get("precoce") else "chaud" if x["thermo"] >= 4 else "suivi", "page": x["page"]})
    return out


def charger(src: Path):
    ddir = src / "data"
    if not (ddir / "radar.json").exists():
        raise SystemExit("docs/data/radar.json absent : lancer d'abord python bot/main.py --no-email")
    radar = json.loads((ddir / "radar.json").read_text(encoding="utf-8"))
    uni = lire_reg(ddir / "universe.js")
    marche = lire_reg(ddir / "market.js")
    recs = {c["t"]: c for c in uni["companies"]}
    titres = []
    for x in radar["titres"]:
        c = recs.get(x["t"])
        if not c:
            continue
        det = lire_reg(ddir / "t" / f"{x['t']}.js")
        titres.append({**x, "nom": c["n"], "rec": c, "det": det, "spark": c.get("spark"), "page": slug(x["t"]),
                       "mentions": x["canaux"]["reddit"]["mentions"]})
    decs = [{**d, "page": None} for d in radar["decouvertes"]]
    rang = lambda x: (-x["thermo"], -(x.get("mentions") or 0), -len(x.get("accel") or []), x["t"])     # noqa: E731
    titres.sort(key=rang)
    fg = radar["marche"].get("fg")
    fg_date = radar["date"]
    if fg is None and marche["fg_s"]["d"]:                       # source muette aujourd'hui : dernière valeur si elle est récente
        d = marche["fg_s"]["d"][-1]
        if (date.fromisoformat(radar["date"]) - date.fromisoformat(d)).days <= 5:
            fg, fg_date = marche["fg_s"]["v"][-1], d
    code = "nd" if fg is None else "tempete" if fg < 25 else "nuageux" if fg < 45 else "variable" if fg <= 55 else "soleil" if fg <= 75 else "canicule"
    secteurs = {}
    for x in titres:
        secteurs.setdefault(x["ind"], []).append(x)
    sect = [{"ind": k, "slug": slug(k), "xs": v, "moy": sum(x["thermo"] for x in v) / len(v),
             "actifs": [x for x in v if x["accel"] or x["chaud"]],
             "chg1m": sum(x["chg1m"] for x in v if x["chg1m"] is not None) / max(1, sum(x["chg1m"] is not None for x in v))}
            for k, v in secteurs.items()]
    sect.sort(key=lambda s: (-s["moy"], s["ind"]))
    pdfs = sorted((src / "rapports").glob("LePinsonBoursier_*.pdf"), reverse=True)[:10] if (src / "rapports").exists() else []
    return {"radar": radar, "marche": marche, "titres": titres, "decs": decs, "secteurs": sect, "fg": fg, "fg_date": fg_date, "meteo": code,
            "tous": sorted(titres + decs, key=rang), "precoces": [x for x in titres if x["precoce"]],
            "vigilance": [x for x in titres + decs if x["vigilance"] in ("orange", "rouge")], "pdfs": pdfs}


def json_titre(x):
    d = x["det"]
    n = 1260
    return {"d": d["dates"][-n:], "c": d["close"][-n:], "m50": d["ma50"][-n:], "m200": d["ma200"][-n:],
            "wiki": d.get("wiki"), "reddit": {"d": d["soc"]["d"][-365:], "v": d["soc"]["men"][-365:]} if d.get("soc") else None}


# ── rendu ───────────────────────────────────────────────────────────────────
def construire(src: Path, out: Path, url: str, local: bool) -> int:
    base = charger(src)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ICI / "statique", out / "statique")
    env = Environment(loader=FileSystemLoader(ICI / "modeles"), autoescape=True, undefined=StrictUndefined,
                      trim_blocks=True, lstrip_blocks=True)
    env.filters["slug"] = slug
    env.filters["capitalize_premier"] = lambda s: s[:1].upper() + s[1:]
    env.globals.update(etincelle=etincelle, FONDS=FONDS, version=re.sub(r"\D", "", base["radar"]["genere"])[:12], url=url)
    compte = 0
    adresses = []

    (out / "donnees").mkdir()
    for x in base["titres"]:
        (out / "donnees" / f"{x['page']}.json").write_text(json.dumps(json_titre(x), separators=(",", ":")), encoding="utf-8")
    m = base["marche"]
    (out / "donnees" / "marche.json").write_text(json.dumps(
        {"fg": m["fg_s"], "fgc": m["fg_c"], **{k: v for k, v in m["idx"].items()}}, separators=(",", ":")), encoding="utf-8")
    if base["pdfs"]:
        (out / "rapports").mkdir()
        for p in base["pdfs"]:
            shutil.copy2(p, out / "rapports" / p.name)

    def page(modele, lang, chemins, **ctx):
        nonlocal compte
        i = LANGUES.index(lang)
        chemin = f"{lang}/{chemins[i]}"
        prof = chemin.count("/")
        fin = "index.html" if local else ""
        rac = "../" * prof
        f = Format(lang)
        autre = LANGUES[1 - i]

        def lien(nom, ancre="", titre=None):
            c = CHEMINS[nom][i] + (f"{titre}/" if titre else "")
            return f"{rac}{lang}/{c}{fin}{ancre}"
        html = env.get_template(modele).render(
            **{**base, **ctx}, lang=lang, f=f, t=lambda a, b: re.sub(r" (?=[;:!?%])", "\u00a0", a) if lang == "fr" else b, lien=lien, rac=rac, chemin=chemin,
            autre=autre, lien_autre=f"{rac}{autre}/{chemins[1 - i]}{fin}", chemin_autre=f"{autre}/{chemins[1 - i]}",
            industrie=lambda k: k if lang == "fr" else INDUSTRIES.get(k, k), meteo_txt=METEO[base["meteo"]][i],
            signal=lambda k: SIGNAL.get(k, (f.nd, f.nd))[i], tendance=lambda k: TENDANCE.get(k, (f.nd, f.nd))[i],
            vig=lambda k: VIGILANCE[k][i], canal=lambda k: CANAUX.get(k, (k, k))[i], raisons=lambda x: raisons(x, lang, f),
            contexte=lambda x: contexte(x, lang, f), vues_wiki=vues_wiki, SOURCES=SOURCES, blips=placer(base["tous"]) if modele == "accueil.html" else [])
        p = out / chemin / "index.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8")
        compte += 1
        if lang == "fr":
            adresses.append((f"fr/{chemins[0]}", f"en/{chemins[1]}"))

    for lang in LANGUES:
        for nom in CHEMINS:
            page(f"{nom}.html", lang, CHEMINS[nom], onglet=nom)
        for x in base["titres"]:
            page("titre.html", lang, tuple(f"{c}{x['page']}/" for c in CHEMINS["titres"]), onglet="titres", x=x)

    # racine, 404, plan du site, flux
    prefixe = "" if local else urlparse(url).path.rstrip("/")
    (out / "index.html").write_text(env.get_template("racine.html").render(fin="index.html" if local else ""), encoding="utf-8")
    (out / "404.html").write_text(env.get_template("404.html").render(prefixe=prefixe), encoding="utf-8")
    jour = base["radar"]["date"]
    lignes = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for fr, en in adresses:
        alt = "".join(f'<xhtml:link rel="alternate" hreflang="{h}" href="{url}/{u}"/>' for h, u in (("fr", fr), ("en", en)))
        lignes += [f"<url><loc>{url}/{u}</loc><lastmod>{jour}</lastmod>{alt}</url>" for u in (fr, en)]
    (out / "sitemap.xml").write_text("\n".join(lignes + ["</urlset>"]), encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {url}/sitemap.xml\n", encoding="utf-8")
    (out / ".nojekyll").write_text("")
    flux(out, url)
    return compte


def flux(out: Path, url: str):
    """Un article par jour de radar (les 20 derniers), dans chaque langue."""
    from email.utils import format_datetime
    from html import escape
    jours = sorted((DEPOT / "pinson" / "historique").glob("radar_*.json"), reverse=True)[:20]
    for i, lang in enumerate(LANGUES):
        f, items = Format(lang), []
        for p in jours:
            r = json.loads(p.read_text(encoding="utf-8"))
            xs = sorted([x for x in r["titres"]], key=lambda x: (-x["thermo"], -(x["canaux"]["reddit"]["mentions"] or 0)))[:5]
            pre = [x["t"] for x in r["titres"] if x["precoce"]]
            titre = (f"Radar du {f.date(r['date'])} : {f.liste(x['t'] for x in xs[:3])}" if i == 0
                     else f"Radar for {f.date(r['date'])}: {f.liste(x['t'] for x in xs[:3])}")
            corps = ("Les plus discutés : " if i == 0 else "Most discussed: ") + ", ".join(x["t"] for x in xs) + ". "
            corps += ((f"Signaux précoces : {', '.join(pre)}." if pre else "Aucun signal précoce.") if i == 0
                      else (f"Early signals: {', '.join(pre)}." if pre else "No early signals."))
            quand = format_datetime(datetime.fromisoformat(r["date"] + "T18:00:00-05:00"))
            items.append(f"<item><title>{escape(titre)}</title><link>{url}/{lang}/</link><guid isPermaLink=\"false\">{r['date']}-{lang}</guid>"
                         f"<pubDate>{quand}</pubDate><description>{escape(corps)}</description></item>")
        desc = "Le radar quotidien du social investing." if i == 0 else "The daily social investing radar."
        (out / lang / ("flux.xml" if i == 0 else "feed.xml")).write_text(
            f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Le Pinson Boursier</title><link>{url}/{lang}/</link>'
            f"<description>{desc}</description><language>{lang}-ca</language>{''.join(items)}</channel></rss>", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=DEPOT / "docs")
    ap.add_argument("--out", type=Path, default=DEPOT / "_site")
    ap.add_argument("--local", action="store_true")
    a = ap.parse_args()
    n = construire(a.src, a.out, (os.environ.get("SITE_URL") or DEFAUT_URL).rstrip("/"), a.local)
    print(f"[OK] {n} pages → {a.out}")
