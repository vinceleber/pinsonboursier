"""
visuals.py — Images de marque pour X (1600 × 900, format 16:9 recommandé par X).

Charte : fond blanc, encre marine, palette de graphiques validée (bleu #2B6CB0, vert #0E9F6E, orange #C2410C :
séparation daltonisme ΔE ≥ 10, contraste ≥ 3:1), Montserrat si les fichiers sont dans bot/fonts, sinon Poppins.
Mascotte : Pinpin le Futé (tuque marine et émeraude) devant les ondes du radar, dessinée en vectoriel (aucun fichier image).
Chaque image porte la poignée et la mention « Contenu éducatif, pas un conseil ».
"""
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib import font_manager                    # noqa: E402
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, PathPatch, Polygon, Rectangle, Wedge  # noqa: E402
from matplotlib.path import Path as MPath             # noqa: E402
import numpy as np                                    # noqa: E402
import pandas as pd                                   # noqa: E402

from .config import BOT_DIR, BRAND as B

W, H, DPI = 8.0, 4.5, 200
VIG_COLOR = {"calme": B["calme"], "jaune": B["jaune"], "orange": B["vorange"], "rouge": B["rouge"]}
VIG_FR = {"calme": "Calme", "jaune": "Vigilance jaune", "orange": "Vigilance orange", "rouge": "Vigilance rouge"}


# ── polices ────────────────────────────────────────────────────────────────
def _fonts() -> str:
    fdir = BOT_DIR / "fonts"
    fam = None
    for name in ("Montserrat", "Poppins"):
        files = sorted(fdir.glob(f"{name}-*.ttf"))
        if files:
            for f in files:
                font_manager.fontManager.addfont(str(f))
            fam = name
            break
    plt.rcParams.update({"font.family": [fam, "DejaVu Sans"] if fam else ["DejaVu Sans"],
                         "axes.edgecolor": B["grid"], "axes.labelcolor": B["muted"], "xtick.color": B["muted"],
                         "ytick.color": B["muted"], "text.color": B["ink"], "svg.fonttype": "none"})
    return fam or "DejaVu Sans"


FONT = _fonts()


MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _mois_axis(ax):
    from matplotlib.ticker import FuncFormatter
    ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: MOIS[matplotlib.dates.num2date(v).month - 1]))


def _fmt(v, d=1, suffix=""):
    if v is None:
        return "N/D"
    s = f"{v:,.{d}f}".replace(",", " ").replace(".", ",")
    return s + suffix


def _pct(v, d=1):
    if v is None:
        return "N/D"
    return ("+" if v > 0 else "−" if v < 0 else "") + _fmt(abs(v), d) + " %"


def cashtag(t: str) -> str:
    return f"${t[:-3]} (TSX)" if t.endswith(".TO") else f"${t}"


# ── mascotte ───────────────────────────────────────────────────────────────
def draw_pinpin(ax, cx: float, cy: float, size: float, radar: bool = True, zorder: int = 5) -> None:
    """Dessine Pinpin (coordonnées du dessin d'origine 240 × 240, y vers le bas) centré en (cx, cy), largeur `size`."""
    s = size / 240.0

    def P(x, y):
        return (cx + (x - 120) * s, cy - (y - 120) * s)

    def add(p):
        p.set_zorder(zorder)
        ax.add_patch(p)

    if radar:
        for r, a in ((108, 0.22), (80, 0.32)):
            add(Circle(P(130, 120), r * s, fill=False, ec=B["green"], lw=1.6, alpha=a))
        add(Wedge(P(130, 120), 108 * s, -2, 27, fc=B["green"], alpha=0.14, lw=0))
    add(Rectangle(P(20, 222), 200 * s, 8 * s, fc="#7A5C3E", lw=0))
    add(Polygon([P(170, 150), P(228, 182), P(220, 196), P(160, 170)], fc="#3E5A47", lw=0))
    add(Ellipse(P(128, 146), 144 * s, 120 * s, fc="#8A9A5B", lw=0))
    add(Ellipse(P(108, 156), 104 * s, 96 * s, fc="#E8907A", lw=0))
    add(Ellipse(P(150, 140), 80 * s, 52 * s, angle=18, fc="#3E5A47", lw=0))
    for (x0, y0, x1, y1, x2, y2, lw) in ((128, 140, 152, 128, 178, 134, 2.2), (132, 154, 154, 144, 176, 150, 1.8)):
        path = MPath([P(x0, y0), P(x1, y1), P(x2, y2)], [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3])
        add(PathPatch(path, fc="none", ec="white", lw=lw * size / 120, capstyle="round"))
    add(Circle(P(100, 86), 44 * s, fc="#5B7A99", lw=0))
    add(Ellipse(P(86, 100), 30 * s, 22 * s, fc="#E8907A", lw=0))
    add(Circle(P(90, 80), 9 * s, fc="white", lw=0))
    add(Circle(P(88, 80), 5.5 * s, fc=B["navy"], lw=0))
    add(Circle(P(86.5, 78), 1.8 * s, fc="white", lw=0))
    add(Polygon([P(52, 90), P(72, 80), P(72, 98)], fc="#F2B33D", lw=0))
    # tuque
    tuque = MPath([P(58, 58), P(100, 8), P(142, 58), P(58, 58)], [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3, MPath.CLOSEPOLY])
    add(PathPatch(tuque, fc=B["navy"], lw=0))
    add(FancyBboxPatch(P(54, 68), 92 * s, 16 * s, boxstyle=f"round,pad=0,rounding_size={8 * s}", fc=B["green"], lw=0))
    add(Circle(P(100, 16), 11 * s, fc=B["green"], lw=0))
    for x in (104, 132):
        add(Rectangle(P(x - 2.5, 216), 5 * s, 14 * s, fc="#F2B33D", lw=0))


# ── gabarit commun ─────────────────────────────────────────────────────────
def _canvas(kicker: str, title: str, date_fr: str, handle: str, demo: bool, mascot: bool = True):
    fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor=B["bg"])
    bg = fig.add_axes([0, 0, 1, 1])
    bg.set_xlim(0, W); bg.set_ylim(0, H); bg.axis("off")
    bg.text(0.35, H - 0.38, kicker.upper(), fontsize=7.5, fontweight="bold", color=B["green_text"], va="center")
    bg.text(0.35, H - 0.72, title, fontsize=17, fontweight="bold", color=B["ink"], va="center")
    bg.plot([0.35, W - 0.35], [0.42, 0.42], color=B["grid"], lw=0.8)
    bg.text(0.35, 0.22, f"{handle}  ·  Contenu éducatif, pas un conseil.", fontsize=6.5, color=B["muted"], va="center")
    bg.text(W - 0.35, 0.22, date_fr + ("  ·  DONNÉES DE DÉMONSTRATION" if demo else ""), fontsize=6.5,
            color=B["vorange"] if demo else B["muted"], va="center", ha="right", fontweight="bold" if demo else "normal")
    if mascot:
        draw_pinpin(bg, W - 0.78, H - 0.66, 0.95)
    return fig, bg


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor=B["bg"])
    plt.close(fig)
    return path


def _tile(bg, x, y, w, h, label, value, sub="", value_color=None):
    bg.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08", fc=B["panel"], ec="none"))
    bg.text(x + 0.14, y + h - 0.2, label, fontsize=7, color=B["muted"], va="center")
    bg.text(x + 0.14, y + h / 2 - 0.08, value, fontsize=15, fontweight="bold", color=value_color or B["ink"], va="center")
    if sub:
        bg.text(x + 0.14, y + 0.16, sub, fontsize=6.5, color=B["ink2"], va="center")


def _pill(bg, x, y, text, color, fs=6.8):
    w = 0.068 * len(text) * fs / 7 + 0.34
    bg.add_patch(FancyBboxPatch((x, y - 0.11), w, 0.22, boxstyle="round,pad=0,rounding_size=0.11", fc=color, ec="none", alpha=0.14))
    bg.add_patch(Circle((x + 0.13, y), 0.045, fc=color, ec="none"))
    bg.text(x + 0.22, y, text, fontsize=fs, color=B["ink"], va="center", fontweight="bold")
    return w


# ── 1. Météo du nid ────────────────────────────────────────────────────────
def meteo(radar: Dict[str, Any], out: Path, handle: str) -> Path:
    m = radar["marche"]
    fig, bg = _canvas("Le Pinson Boursier · météo du nid", "Météo du nid ce soir", radar["date_fr"], handle, radar["demo"])
    # jauge Fear & Greed (divergente : bleu = peur, gris = neutre, orange = avidité)
    cx, cy, R = 2.15, 1.75, 1.3
    zones = [(0, 25, "#1E4E8C"), (25, 45, "#6B9AD4"), (45, 55, "#B8C2CE"), (55, 75, "#E8956A"), (75, 100, "#B4400B")]
    for a, b, col in zones:
        bg.add_patch(Wedge((cx, cy), R, 180 - b * 1.8 + 0.6, 180 - a * 1.8 - 0.6, width=0.32, fc=col, ec="none"))
    for v, lab in ((0, "Peur\nextrême"), (100, "Avidité\nextrême")):
        ang = np.radians(180 - v * 1.8)
        bg.text(cx + (R - 0.16) * np.cos(ang), cy - 0.25, lab, fontsize=6, color=B["muted"], ha="center", va="center")
    fg = m.get("fg")
    if fg is not None:
        ang = np.radians(180 - fg * 1.8)
        bg.plot([cx, cx + (R - 0.45) * np.cos(ang)], [cy, cy + (R - 0.45) * np.sin(ang)], color=B["ink"], lw=2.4, solid_capstyle="round")
        bg.add_patch(Circle((cx, cy), 0.07, fc=B["ink"], ec="none"))
    bg.text(cx, cy - 0.42, "N/D" if fg is None else str(fg), fontsize=26, fontweight="bold", ha="center", va="center", color=B["ink"])
    bg.text(cx, cy - 0.85, m.get("meteo_label", ""), fontsize=11, fontweight="bold", ha="center", va="center", color=B["ink"])
    bg.text(cx, cy - 1.1, f"Indice Fear & Greed (CNN) : {m.get('fg_label', 'N/D')}", fontsize=7, ha="center", color=B["muted"])
    # tuiles
    x0, y0, tw, th, gap = 4.15, 2.15, 1.65, 0.98, 0.14
    vix = m.get("vix")
    _tile(bg, x0, y0, tw, th, "VIX (volatilité)", _fmt(vix, 1), "calme < 15 · nerveux > 25")
    _tile(bg, x0 + tw + gap, y0, tw, th, "Titres au-dessus MA200", _fmt(m.get("pct_au_dessus_ma200"), 0, " %"), "parmi les titres suivis")
    if m.get("aaii_date") and (pd.Timestamp(radar["date"]) - pd.Timestamp(m["aaii_date"])).days <= 10:
        _tile(bg, x0, y0 - th - gap, tw, th, "AAII : haussiers − baissiers", _pct(m.get("aaii_ecart"), 1).replace(" %", " pts"),
              f"relevé du {m['aaii_date']}")
    else:                                                        # sondage saisi à la main : périmé, on ne le publie pas
        _tile(bg, x0, y0 - th - gap, tw, th, "Titres qui accélèrent", str(sum(1 for x in radar["titres"] if x["accel"])),
              f"sur {len(radar['titres'])} suivis")
    _tile(bg, x0 + tw + gap, y0 - th - gap, tw, th, "Fear & Greed crypto", "N/D" if m.get("fg_crypto") is None else str(m["fg_crypto"]),
          m.get("fg_crypto_label") or "")
    idx = [("S&P 500", m.get("sp500_1j")), ("Nasdaq", m.get("nasdaq_1j")), ("TSX", m.get("tsx_1j"))]
    bg.text(x0, 0.72, "Séance :  " + "   ·   ".join(f"{n} {_pct(v, 2)}" for n, v in idx), fontsize=7.5, color=B["ink2"], va="center")
    return _save(fig, out)


# ── 2. Carte du buzz ───────────────────────────────────────────────────────
def buzz_rows(radar: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Titres de la carte du buzz, du plus chaud au moins chaud."""
    rows = [x for x in radar["titres"] if x["chaud"] or x["precoce"] or x["accel"]]
    return sorted(rows, key=lambda x: (-x["thermo"], -len(x["accel"])))


def buzz_map(radar: Dict[str, Any], out: Path, handle: str, n: int = 7) -> Path:
    rows = buzz_rows(radar)[:n]
    fig, bg = _canvas("Le Pinson Boursier · thermomètre du buzz", "Ce qui gazouille sur les réseaux", radar["date_fr"], handle, radar["demo"])
    top = H - 1.25
    step = min(0.36, (top - 0.3 - 0.75) / max(1, len(rows) - 1) if len(rows) > 1 else 0.36)
    seq = ["#DCE7F5", "#A9C5EA", "#6F9CD8", "#3B72BE", "#1E4E8C"]           # séquentiel bleu (intensité)
    bg.text(0.35, top + 0.02, "Titre", fontsize=6.5, color=B["muted"])
    bg.text(2.35, top + 0.02, "Thermomètre (1 à 5)", fontsize=6.5, color=B["muted"])
    bg.text(4.0, top + 0.02, "Ce qui accélère", fontsize=6.5, color=B["muted"])
    bg.text(6.2, top + 0.02, "Niveau", fontsize=6.5, color=B["muted"])
    for i, x in enumerate(rows):
        y = top - 0.3 - i * step
        if i % 2 == 0:
            bg.add_patch(Rectangle((0.3, y - step / 2), W - 0.6, step, fc=B["panel"], ec="none"))
        bg.text(0.35, y, cashtag(x["t"]), fontsize=8.5, fontweight="bold", va="center")
        bg.text(1.25, y, x["nom"][:22], fontsize=6.5, color=B["ink2"], va="center")
        for k in range(5):
            bg.add_patch(FancyBboxPatch((2.35 + k * 0.24, y - 0.07), 0.2, 0.14, boxstyle="round,pad=0,rounding_size=0.03",
                                        fc=seq[k] if k < x["thermo"] else "#EEF1F5", ec="none"))
        bg.text(3.58, y, f"{x['thermo']}/5", fontsize=7, fontweight="bold", va="center")
        from .radar import CANAL_FR
        acc = ", ".join(CANAL_FR.get(a, a) for a in x["accel"]) or "—"
        if x["precoce"]:
            acc = "Signal précoce : " + acc
        bg.text(4.0, y, acc[:38], fontsize=6.6, color=B["ink"], va="center", fontweight="bold" if x["precoce"] else "normal")
        _pill(bg, 6.2, y, VIG_FR[x["vigilance"]], VIG_COLOR[x["vigilance"]], fs=6.2)
    if not rows:
        bg.text(W / 2, H / 2, "Le nid est calme : aucun titre ne s'emballe aujourd'hui.", fontsize=11, ha="center", color=B["ink2"])
    bg.text(0.35, 0.55, "Thermomètre : mentions Reddit (ApeWisdom), tendances StockTwits, pages Wikipédia, vues YouTube. "
            "Vigilance : buzz élevé + RSI en surachat.", fontsize=5.8, color=B["muted"], va="center")
    return _save(fig, out)


# ── 3. Fiche titre ─────────────────────────────────────────────────────────
def _series_from_detail(detail: Optional[Dict[str, Any]], close: Optional[pd.Series]):
    if detail and detail.get("dates"):
        idx = pd.to_datetime(detail["dates"])
        f = lambda k: pd.Series([np.nan if v is None else v for v in detail[k]], index=idx)  # noqa: E731
        return f("close"), f("ma50"), f("ma200")
    if close is not None and len(close):
        return close, close.rolling(50).mean(), close.rolling(200).mean()
    return None, None, None


def fiche(x: Dict[str, Any], detail: Optional[Dict[str, Any]], out: Path, handle: str, date_fr: str, demo: bool,
          close: Optional[pd.Series] = None, kicker: str = "Ça gazouille fort") -> Path:
    fig, bg = _canvas(f"Le Pinson Boursier · {kicker}", f"{cashtag(x['t'])}  {x['nom'][:34]}", date_fr, handle, demo)
    c, m50, m200 = _series_from_detail(detail, close)
    wk = (detail or {}).get("wiki")
    attention = bool(wk and wk.get("v"))
    ax = fig.add_axes([0.07, 0.37, 0.6, 0.36] if attention else [0.07, 0.17, 0.6, 0.56])
    if c is not None:
        c, m50, m200 = c.iloc[-130:], m50.iloc[-130:], m200.iloc[-130:]
        lignes = [(m200, B["orange"], "MA200", 1.6), (m50, B["green"], "MA50", 1.6), (c, B["blue"], "Cours", 2.0)]
        for ser, col, lab, lw in lignes[2:] if len(c) < 100 else lignes:      # découverte : 60 séances, sans moyennes
            ax.plot(ser.index, ser.values, color=col, lw=lw, solid_capstyle="round")
            last = ser.dropna()
            if len(last):
                ax.text(last.index[-1] + pd.Timedelta(days=2), last.iloc[-1], lab, fontsize=6.2, color=B["ink2"], va="center")
        ax.set_xlim(c.index[0], c.index[-1] + pd.Timedelta(days=14))
    ax.grid(axis="y", color=B["grid"], lw=0.6)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(labelsize=6, length=0)
    _mois_axis(ax)
    court = c is not None and len(c) < 100
    ax.set_title("Cours sur 60 séances" if court else "Cours sur 6 mois, moyennes mobiles 50 et 200 jours", fontsize=7, color=B["muted"], loc="left")
    # attention : pages Wikipédia (90 jours) ou mentions
    if attention:
        ax2 = fig.add_axes([0.07, 0.12, 0.6, 0.15])
        v = pd.Series([np.nan if a is None else a for a in wk["v"]], index=pd.to_datetime(wk["d"])).iloc[-90:]
        ax2.bar(v.index, v.values, width=0.8, color="#A9C5EA", lw=0)
        ax2.bar(v.index[-7:], v.values[-7:], width=0.8, color=B["blue"], lw=0)
        ax2.set_title("Pages vues Wikipédia (90 jours, 7 derniers en foncé)", fontsize=6.5, color=B["muted"], loc="left")
        ax2.axis("off")
    # encadré
    x0, y0 = 5.75, 0.62
    bg.add_patch(FancyBboxPatch((x0, y0), 1.9, 2.7, boxstyle="round,pad=0,rounding_size=0.1", fc=B["panel"], ec="none"))
    rd = (x.get("canaux") or {}).get("reddit") or {}
    ex = (x.get("canaux") or {}).get("ext") or {}
    lines = [("Thermomètre du buzz", f"{x['thermo']}/5"), ("Mentions Reddit 24 h", _fmt(rd.get("mentions", x.get("mentions")), 0)),
             ("Articles de presse 24 h", _fmt(ex.get("gnews_n24"), 0)),
             ("RSI (14)", _fmt(x.get("rsi"), 0)), ("Tendance", x.get("tendance") or "N/D"),
             ("Variation 1 mois", _pct(x.get("chg1m"), 1))]
    conf = x.get("confluence")
    if conf and conf.get("achat") is not None:
        lines.append(("Confluence (9 signaux)", f"{conf['achat']} achat · {conf['vente']} vente"))
    if len(lines) > 6:
        lines = [l for l in lines if l[0] != "Variation 1 mois"]
    lines = [l for l in lines if l[1] != "N/D"]
    step = 1.95 / max(1, len(lines) - 1)
    for i, (k, v) in enumerate(lines):
        yy = y0 + 2.45 - i * min(0.36, step)
        bg.text(x0 + 0.14, yy, k, fontsize=6.2, color=B["muted"], va="center")
        bg.text(x0 + 0.14, yy - 0.15, v, fontsize=8.5, fontweight="bold", va="center")
    _pill(bg, x0 + 0.14, y0 + 0.2, VIG_FR[x["vigilance"]], VIG_COLOR[x["vigilance"]], fs=6.2)
    return _save(fig, out)


# ── 4. Signal précoce ──────────────────────────────────────────────────────
def precoce(x: Dict[str, Any], detail: Optional[Dict[str, Any]], out: Path, handle: str, date_fr: str, demo: bool) -> Path:
    wk = (detail or {}).get("wiki")
    if not wk or len(wk.get("v") or []) < 63:
        return fiche(x, detail, out, handle, date_fr, demo, kicker="signal précoce")
    fig, bg = _canvas("Le Pinson Boursier · signal précoce", f"Le radar capte {cashtag(x['t'])} avant la foule", date_fr, handle, demo)
    v = pd.Series([np.nan if a is None else a for a in wk["v"]], index=pd.to_datetime(wk["d"])).iloc[-120:]
    ax = fig.add_axes([0.07, 0.17, 0.58, 0.55])
    base = v.iloc[-63:-7]
    mu = float(np.nanmean(base))
    ax.axvspan(base.index[0], base.index[-1], color=B["panel"], lw=0)
    ax.axhline(mu, color=B["muted"], lw=1, ls=(0, (3, 3)))
    ax.text(base.index[0], mu, "  moyenne des 8 semaines", fontsize=6, color=B["muted"], va="bottom")
    ax.plot(v.index, v.values, color=B["blue"], lw=1.6)
    ax.plot(v.index[-7:], v.values[-7:], color=B["blue"], lw=2.6)
    ax.scatter([v.index[-1]], [v.iloc[-1]], s=16, color=B["blue"], zorder=4, edgecolor="white", linewidth=1.2)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=B["grid"], lw=0.6)
    ax.tick_params(labelsize=6, length=0)
    _mois_axis(ax)
    ax.set_title("Pages vues Wikipédia par jour (120 jours)", fontsize=7, color=B["muted"], loc="left")
    x0, y0 = 5.55, 0.62
    bg.add_patch(FancyBboxPatch((x0, y0), 2.1, 2.7, boxstyle="round,pad=0,rounding_size=0.1", fc=B["panel"], ec="none"))
    bg.text(x0 + 0.14, y0 + 2.47, "Ce que le radar capte", fontsize=7.5, fontweight="bold", va="center")
    for i, r in enumerate(x.get("raisons", [])[:4]):
        bg.text(x0 + 0.14, y0 + 2.17 - i * 0.3, "• " + r, fontsize=6.4, va="center", color=B["ink"])
    rd = x["canaux"]["reddit"]
    bg.text(x0 + 0.14, y0 + 1.05, "La foule Reddit", fontsize=6.2, color=B["muted"], va="center")
    bg.text(x0 + 0.14, y0 + 0.85, "pas encore là" if not rd.get("mentions") else f"{rd['mentions']} mentions / 24 h", fontsize=8.5,
            fontweight="bold", va="center")
    bg.text(x0 + 0.14, y0 + 0.55, f"RSI {_fmt(x.get('rsi'), 0)} · {x.get('tendance') or 'N/D'}", fontsize=6.6, va="center", color=B["ink2"])
    _pill(bg, x0 + 0.14, y0 + 0.25, VIG_FR[x["vigilance"]], VIG_COLOR[x["vigilance"]], fs=6.2)
    return _save(fig, out)


# ── 5. Couverture hebdomadaire ─────────────────────────────────────────────
def hebdo(week: Dict[str, Any], radar: Dict[str, Any], out: Path, handle: str) -> Path:
    fig, bg = _canvas("Le Pinson Boursier · radar de la semaine", "Le radar de la semaine", radar["date_fr"], handle, radar["demo"])
    cols = [("Les plus chauds", [(cashtag(c["t"]), f"{c['jours_chaud']} j chaud") for c in week["plus_chauds"][:5]]),
            ("Signaux précoces", [(cashtag(c["t"]), f"{c['jours_precoce']} j") for c in week["precoces"][:5]]),
            ("Bilan des précoces passés", [(cashtag(b["t"]), _pct(b["variation_pct"], 1)) for b in week["bilan_precoces"][:5]])]
    for i, (title, items) in enumerate(cols):
        x0 = 0.35 + i * 2.5
        bg.add_patch(FancyBboxPatch((x0, 0.65), 2.3, 2.75, boxstyle="round,pad=0,rounding_size=0.1", fc=B["panel"], ec="none"))
        bg.text(x0 + 0.15, 3.15, title, fontsize=8.5, fontweight="bold", va="center")
        for j, (a, b) in enumerate(items):
            bg.text(x0 + 0.15, 2.75 - j * 0.38, a, fontsize=8.5, fontweight="bold", va="center")
            bg.text(x0 + 2.15, 2.75 - j * 0.38, b, fontsize=7.5, va="center", ha="right", color=B["ink2"])
        if not items:
            bg.text(x0 + 0.15, 2.75, "Rien cette semaine" if i < 2 else "Historique en construction", fontsize=7, color=B["muted"], va="center")
    if week.get("bilan_moyenne_pct") is not None:
        bg.text(5.35, 0.8, f"Moyenne : {_pct(week['bilan_moyenne_pct'], 1)} depuis le signal", fontsize=6.4, color=B["ink2"], va="center")
    return _save(fig, out)
