"""
radar.py — Le radar du Pinson : qui gazouille fort, qui commence à gazouiller, qui surchauffe.

Tout est calculé à partir des collectes déjà faites par le robot (ApeWisdom, StockTwits, Wikipédia, YouTube, SEC EDGAR)
et des fichiers de la plate-forme web (docs/data : univers du jour + historique par société). Aucune valeur inventée :
une source absente donne None et la règle qui en dépend ne s'applique pas.

Règles (documentées pour pouvoir les expliquer aux abonnés) :

THERMOMÈTRE DU BUZZ (1 à 5) — l'intensité de l'attention AUJOURD'HUI
  points : mentions Reddit 24 h (ApeWisdom) ≥ 25 → 1, ≥ 100 → 2, ≥ 300 → 3
           StockTwits en tendance → 1 (top 5 → 2)
           pages Wikipédia 7 j vs 7 j précédents ≥ +50 % → 1 (≥ +150 % → 2)
           vidéo YouTube la plus vue de la semaine ≥ 500 000 vues → 1
  thermo = 1 + points (plafonné à 5)

ACCÉLÉRATIONS — l'attention qui MONTE (par canal)
  reddit   : ≥ 10 mentions et (×1,8 vs il y a 24 h ou ×2,5 vs la médiane des 20 derniers relevés)
  wikipedia: moyenne 7 j ≥ 1,4 × la moyenne des 56 jours précédents et écart ≥ 1,5 écart-type (ou +40 % sur 7 j)
  youtube  : vues ≥ 2,5 × la médiane des relevés précédents (au moins 5 relevés)
  stocktwits : entrée dans les tendances (absent au relevé précédent)
  initiés  : achats en marché ouvert ≥ 100 000 $ et supérieurs aux ventes (formulaire 4, 45 jours)

SIGNAL PRÉCOCE — le radar capte avant la foule
  au moins 2 canaux « discrets » accélèrent (wikipedia, youtube, stocktwits, initiés)
  ET la foule Reddit est encore petite (< 50 mentions) ET thermo ≤ 3
  « constructif » si RSI < 70 et pas de Death Cross; sinon « à surveiller »

ÇA GAZOUILLE FORT — thermo ≥ 4, ou accélération Reddit avec ≥ 50 mentions

VIGILANCE (toujours affichée avec son libellé)
  rouge  : thermo 5 et RSI ≥ 80
  orange : (thermo ≥ 4 et RSI ≥ 70) ou ≥ 300 mentions (seuil d'excès de la matrice)
  jaune  : (thermo ≥ 3 et RSI ≥ 65) ou hausse de ≥ 35 % sur 1 mois
  calme  : sinon

NOTE DU RADAR (classement des idées, pas une recommandation)
  +2 signal précoce · +0,5 par signal ACHAT de la matrice de confluence, −0,5 par VENTE
  +1 sous-évalué, −1 surévalué · +0,5 Golden Cross · −2 vigilance orange ou rouge
"""
import json
import re
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from build_site import read_reg

# canaux « discrets » : l'attention qui monte AVANT la foule Reddit
QUIET = ("wikipedia", "youtube", "stocktwits", "initiés", "nouvelles", "hackernews", "bluesky", "13d", "analystes")
CANAL_FR = {"reddit": "Reddit", "wikipedia": "Wikipédia", "youtube": "YouTube", "stocktwits": "StockTwits",
            "initiés": "Initiés", "nouvelles": "Nouvelles", "hackernews": "Hacker News", "bluesky": "Bluesky",
            "13d": "SEC 13D", "analystes": "Analystes"}


def _num(v):
    return None if v is None or (isinstance(v, float) and v != v) else v


def _median_prev(vals: List[Any], n: int = 20, min_n: int = 5) -> Optional[float]:
    """Médiane des n relevés précédant le dernier (le dernier = aujourd'hui)."""
    prev = [v for v in vals[:-1] if v is not None][-n:]
    if len(prev) < min_n:
        return None
    return float(statistics.median(prev))


def wiki_stats(series: Optional[Dict[str, List[Any]]]) -> Dict[str, Optional[float]]:
    if not series or len(series.get("v") or []) < 63:
        return {"ratio": None, "z": None, "m7": None}
    v = np.array([x if x is not None else np.nan for x in series["v"]], dtype=float)
    last7, base = v[-7:], v[-63:-7]
    m7, mu, sd = np.nanmean(last7), np.nanmean(base), np.nanstd(base)
    if not mu or mu != mu:
        return {"ratio": None, "z": None, "m7": float(m7)}
    return {"ratio": round(float(m7 / mu), 2), "z": round(float((m7 - mu) / sd), 2) if sd else None, "m7": round(float(m7))}


def meteo(fg: Optional[int]) -> Dict[str, str]:
    """Traduction « météo » de l'indice Fear & Greed (CNN)."""
    if fg is None:
        return {"code": "nd", "label": "Météo indisponible"}
    if fg < 25:
        return {"code": "tempete", "label": "Tempête de peur"}
    if fg < 45:
        return {"code": "nuageux", "label": "Ciel nuageux (peur)"}
    if fg <= 55:
        return {"code": "variable", "label": "Temps variable"}
    if fg <= 75:
        return {"code": "soleil", "label": "Ensoleillé (avidité)"}
    return {"code": "canicule", "label": "Canicule (avidité extrême)"}


def thermo_points(men, st_rank, wiki_chg, yt_views) -> int:
    pts = 0
    if men is not None:
        pts += 3 if men >= 300 else 2 if men >= 100 else 1 if men >= 25 else 0
    if st_rank is not None:
        pts += 2 if st_rank <= 5 else 1
    if wiki_chg is not None:
        pts += 2 if wiki_chg >= 150 else 1 if wiki_chg >= 50 else 0
    if yt_views is not None and yt_views >= 500_000:
        pts += 1
    return pts


def vigilance(thermo: int, rsi: Optional[float], men: Optional[int], chg1m: Optional[float]) -> str:
    if rsi is not None and thermo >= 5 and rsi >= 80:
        return "rouge"
    if (rsi is not None and thermo >= 4 and rsi >= 70) or (men is not None and men >= 300):
        return "orange"
    if (rsi is not None and thermo >= 3 and rsi >= 65) or (chg1m is not None and chg1m >= 35):
        return "jaune"
    return "calme"


VIG_FR = {"calme": "Calme", "jaune": "Vigilance jaune", "orange": "Vigilance orange", "rouge": "Vigilance rouge"}


def _fr(v):
    return str(v).replace(".", ",")


def ext_signals(t: str, ext: Dict[str, Any], gext: Dict[str, Any], base: Dict[str, List[Any]]) -> Dict[str, Any]:
    """Signaux des sources supplémentaires (pinson/sources.py). ext : données du titre par source; gext : sources globales;
    base : valeurs des jours précédents (historique du radar) pour les sources sans historique propre."""
    accel, raisons, flags, pts = [], [], [], 0
    gn, gd, hn = ext.get("gnews") or {}, ext.get("gdelt") or {}, ext.get("hn") or {}
    bs, stw, sh = ext.get("bsky") or {}, ext.get("stw") or {}, ext.get("short") or {}
    sec, fh, av = ext.get("sec") or {}, ext.get("finnhub") or {}, ext.get("av") or {}
    med = lambda k: (statistics.median([v for v in base.get(k, []) if v is not None][-20:])     # noqa: E731
                     if len([v for v in base.get(k, []) if v is not None]) >= 5 else None)
    # nouvelles (Google News, GDELT, Finnhub)
    n24 = gn.get("n24")
    gmed = med("gnews_n24")
    news = False
    if gd.get("ratio") is not None and gd["ratio"] >= 2 and (gd.get("moy3j") or 0) >= 3:
        news = True
        raisons.append(f"couverture médiatique ×{_fr(gd['ratio'])} (GDELT, 3 jours vs 18)")
    elif n24 is not None and n24 >= 5 and not gn.get("plafond") and (
            (gn.get("ratio") or 0) >= 2.5 or (gmed is not None and n24 >= 2.5 * max(gmed, 1))):
        news = True
        raisons.append(f"{n24} articles en 24 h (Google News)")
    elif (fh.get("nouvelles_24h") or 0) >= 5 and fh.get("nouvelles_7j") and fh["nouvelles_24h"] >= 2.5 * fh["nouvelles_7j"] / 7:
        news = True
        raisons.append(f"{fh['nouvelles_24h']} nouvelles en 24 h (Finnhub)")
    if news:
        accel.append("nouvelles")
    if n24 is not None and n24 >= 15:
        pts += 1
    # Hacker News
    if (hn.get("n7") or 0) >= 3 and ((hn.get("ratio") or 0) >= 2 or (not hn.get("moy_7j_precedentes") and hn["n7"] >= 4)):
        accel.append("hackernews")
        raisons.append(f"{hn['n7']} discussions Hacker News en 7 jours")
    # Bluesky
    b24, bmed = bs.get("n24"), med("bsky_n24")
    if b24 is not None and b24 >= 10 and ((bmed is not None and b24 >= 2.5 * max(bmed, 1)) or (bmed is None and b24 >= 60)):
        accel.append("bluesky")
        raisons.append(f"{b24} messages Bluesky en 24 h")
    if b24 is not None and b24 >= 50:
        pts += 1
    # SEC : prise de participation importante (13D = intention d'influencer la société)
    if (sec.get("13d_30j") or 0) >= 1:
        accel.append("13d")
        raisons.append("dépôt 13D à la SEC (prise de participation de 5 % et plus)")
    # Analystes (Finnhub)
    an = fh.get("analystes") or {}
    if (an.get("variation_achat") or 0) >= 2 and (an.get("variation_vente") or 0) <= 0:
        accel.append("analystes")
        raisons.append(f"+{an['variation_achat']} recommandations d'achat d'analystes en un mois")
    # Yahoo : parmi les plus recherchés (foule)
    y = ((gext.get("yahoo") or {}).get("by_symbol") or {}).get(t)
    if y:
        pts += 1
        flags.append(f"tendance Yahoo Finance ({y['region']})")
    # informations de contexte (pas des accélérations)
    res_date = ((gext.get("resultats") or {}).get("by_symbol") or {}).get(t)
    if res_date:
        try:
            from data_fetcher import fr_date
            flags.append(f"résultats prévus le {fr_date(datetime.strptime(res_date, '%Y-%m-%d'))}")
        except Exception:                                        # noqa: BLE001
            flags.append(f"résultats prévus le {res_date}")
    if sh.get("dernier_pct") is not None and sh["dernier_pct"] >= 60 and sh["dernier_pct"] >= (sh.get("moy_pct") or 0) + 8:
        flags.append(f"ventes à découvert à {sh['dernier_pct']} % du volume (moyenne {sh['moy_pct']} %)")
    euphorie = stw.get("pct_haussier") is not None and stw["pct_haussier"] >= 85 and (stw.get("messages") or 0) >= 20
    if euphorie:
        flags.append(f"{stw['pct_haussier']} % de messages haussiers sur StockTwits (euphorie)")
    info = {"gnews_n24": n24, "gnews_n7": gn.get("n7"), "gdelt_ratio": gd.get("ratio"), "hn_n7": hn.get("n7"),
            "bsky_n24": b24, "stw_pct_haussier": stw.get("pct_haussier"), "short_pct": sh.get("dernier_pct"),
            "short_moy_pct": sh.get("moy_pct"), "sec_8k_7j": sec.get("8k_7j"), "sec_13d_30j": sec.get("13d_30j"),
            "sec_13g_30j": sec.get("13g_30j"), "analystes": an or None, "tonalite_nouvelles": av.get("tonalite"),
            "yahoo_tendance": bool(y), "resultats_le": res_date}
    return {"accel": accel, "raisons": raisons, "flags": flags, "pts": pts, "euphorie": euphorie,
            "info": {k: v for k, v in info.items() if v not in (None, False)}}


def analyse_titre(rec: Dict[str, Any], detail: Dict[str, Any], ext: Optional[Dict[str, Any]] = None,
                  gext: Optional[Dict[str, Any]] = None, base: Optional[Dict[str, List[Any]]] = None) -> Dict[str, Any]:
    soc = rec.get("soc") or {}
    men, men24 = _num(soc.get("men")), _num(soc.get("men24"))
    st_rank, wiki_chg, yt = _num(soc.get("st_rank")), _num(soc.get("wiki_chg")), _num(soc.get("yt_views"))
    buys, sells = _num(soc.get("buys")), _num(soc.get("sells"))
    hist = (detail or {}).get("soc") or {}
    wk = wiki_stats((detail or {}).get("wiki"))

    accel: List[str] = []
    # Reddit
    men_med = _median_prev(hist.get("men") or [])
    r24 = round(men / men24, 2) if men is not None and men24 else None
    rhist = round(men / max(men_med, 1.0), 2) if men is not None and men_med is not None else None
    if men is not None and men >= 10 and ((r24 is not None and r24 >= 1.8) or (rhist is not None and rhist >= 2.5)):
        accel.append("reddit")
    # Wikipédia
    if (wk["ratio"] is not None and wk["ratio"] >= 1.4 and (wk["z"] or 0) >= 1.5) or (wiki_chg is not None and wiki_chg >= 40):
        accel.append("wikipedia")
    # YouTube
    yt_med = _median_prev(hist.get("yt") or [])
    yratio = round(yt / max(yt_med, 1.0), 2) if yt is not None and yt_med is not None else None
    if yratio is not None and yratio >= 2.5:
        accel.append("youtube")
    # StockTwits : entrée dans les tendances
    st_hist = hist.get("st") or []
    st_new = st_rank is not None and len(st_hist) >= 2 and st_hist[-2] is None
    if st_new:
        accel.append("stocktwits")
    # Initiés
    if buys is not None and buys >= 100_000 and buys > (sells or 0):
        accel.append("initiés")

    xs = ext_signals(rec["t"], ext or {}, gext or {}, base or {})
    accel += [a for a in xs["accel"] if a not in accel]
    pts = thermo_points(men, st_rank, wiki_chg, yt) + xs["pts"]
    thermo = min(5, 1 + pts)
    rsi, trend = _num(rec.get("rsi")), rec.get("trend")
    chg1m = _num(rec.get("chg1m"))
    vig = vigilance(thermo, rsi, men, chg1m)
    if xs["euphorie"] and vig == "calme":
        vig = "jaune"
    quiet = [c for c in accel if c in QUIET]
    precoce = len(quiet) >= 2 and (men is None or men < 50) and thermo <= 3
    precoce_type = None
    if precoce:
        precoce_type = "constructif" if (rsi is None or rsi < 70) and trend != "Death Cross" else "à surveiller"
    chaud = thermo >= 4 or ("reddit" in accel and (men or 0) >= 50)

    conf = rec.get("conf") or {}
    val = (rec.get("val") or {}).get("label", "N/D")
    note = (2 if precoce else 0) + 0.5 * conf.get("buy", 0) - 0.5 * conf.get("sell", 0)
    note += 1 if val == "Sous-évalué" else -1 if val == "Surévalué" else 0
    note += 0.5 if trend == "Golden Cross" else 0
    note -= 2 if vig in ("orange", "rouge") else 0

    fr = _fr
    raisons = []
    if "reddit" in accel:
        raisons.append(f"mentions Reddit ×{fr(r24 if r24 and r24 >= 1.8 else rhist)}")
    if "wikipedia" in accel:
        raisons.append("pages Wikipédia " + (f"×{fr(wk['ratio'])} vs 8 semaines" if wk["ratio"] and wk["ratio"] >= 1.4 else f"+{round(wiki_chg)} % sur 7 jours"))
    if "youtube" in accel:
        raisons.append(f"vues YouTube ×{fr(yratio)}")
    if "stocktwits" in accel:
        raisons.append("entrée dans les tendances StockTwits")
    if "initiés" in accel:
        raisons.append("achats d'initiés en marché ouvert")
    raisons += xs["raisons"]

    return {
        "t": rec["t"], "nom": rec.get("n", rec["t"]), "ind": rec.get("ind", "Autres"), "src": "univers",
        "prix": _num(rec.get("price")), "chg1d": _num(rec.get("chg1d")), "chg1m": chg1m, "chg3m": _num(rec.get("chg3m")),
        "rsi": rsi, "tendance": trend, "signal_tech": rec.get("signal"),
        "confluence": {"achat": conf.get("buy"), "vente": conf.get("sell"), "verdict": conf.get("verdict")},
        "valorisation": val,
        "canaux": {"reddit": {"mentions": men, "il_y_a_24h": men24, "ratio_24h": r24, "ratio_historique": rhist, "rang": _num(soc.get("ape_rank"))},
                   "stocktwits": {"rang": st_rank, "nouveau": st_new},
                   "wikipedia": {"chg7_pct": wiki_chg, "ratio_8sem": wk["ratio"], "z": wk["z"], "moy7": wk["m7"]},
                   "youtube": {"vues": yt, "ratio": yratio, "titre": soc.get("yt_title")},
                   "inities": {"achats": buys, "ventes": sells}, "ext": xs["info"]},
        "contexte": xs["flags"],
        "thermo": thermo, "accel": accel, "precoce": precoce, "precoce_type": precoce_type, "chaud": chaud,
        "vigilance": vig, "vigilance_fr": VIG_FR[vig], "note": round(note, 2), "raisons": raisons,
    }


# ── découvertes : titres qui gazouillent mais ne sont pas suivis ────────────
def _quality_live(tickers: List[str]) -> Dict[str, Dict[str, Any]]:
    """Capitalisation, prix et clôtures 1 an (Yahoo Finance). Sans capitalisation connue : exclu (prudence)."""
    out: Dict[str, Dict[str, Any]] = {}
    try:
        import yfinance as yf
        from indicators import analyze
    except Exception as e:                                       # noqa: BLE001
        print(f"[WARN] Pinson : découvertes impossibles ({e})")
        return out
    for t in tickers:
        try:
            tk = yf.Ticker(t)
            fi = tk.fast_info
            cap = fi.get("marketCap") if hasattr(fi, "get") else getattr(fi, "market_cap", None)
            qtype = (fi.get("quoteType") if hasattr(fi, "get") else None) or ""
            hist = tk.history(period="1y", interval="1d", auto_adjust=True)
            close = hist["Close"].dropna() if hist is not None and not hist.empty else None
            if close is None or len(close) < 60:
                continue
            name = None
            try:
                info = tk.get_info() if hasattr(tk, "get_info") else {}
                name = info.get("shortName") or info.get("longName")
            except Exception:                                    # noqa: BLE001
                pass
            out[t] = {"cap": float(cap) if cap else None, "type": str(qtype).upper(), "close": close, "tech": analyze(close),
                      "nom": name}
        except Exception:                                        # noqa: BLE001
            continue
    return out


def _quality_demo(tickers: List[str]) -> Dict[str, Dict[str, Any]]:
    from indicators import analyze
    out = {}
    for i, t in enumerate(tickers):
        rng = np.random.default_rng(100 + i)
        idx = pd.bdate_range(end=datetime.now().date(), periods=260)
        close = pd.Series(float(rng.uniform(8, 120)) * np.exp(np.cumsum(rng.normal(0.001, 0.025, 260))), index=idx)
        cap = 150e6 if i == 0 else float(rng.choice([2e9, 8e9, 40e9]))       # le premier montre le filtre de capitalisation
        out[t] = {"cap": cap, "type": "EQUITY", "close": close, "tech": analyze(close)}
    return out


SYMBOL_RE = re.compile(r"^[A-Z]{1,5}(\.TO|\.V)?$")


def decouvertes(data: Dict[str, Any], connus: set, cfg: Dict[str, Any], gext: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    dc = cfg.get("decouverte", {})
    if not dc.get("actif", True):
        return []
    soc = data.get("social") or {}
    ape, stw = soc.get("ape") or {}, soc.get("stocktwits") or {}
    banned = set(dc.get("exclure_fonds", [])) | set(cfg.get("exclure", []))
    base = {t.split(".")[0] for t in connus}
    cands: Dict[str, Dict[str, Any]] = {}
    for r in sorted((ape.get("by_ticker") or {}).values(), key=lambda r: -(r.get("mentions") or 0)):
        t = r["ticker"]
        if t in base or t in banned or not t.isalpha():
            continue
        m, m24 = r.get("mentions") or 0, r.get("mentions_24h")
        cands[t] = {"t": t, "nom": r.get("name") or t, "mentions": m, "il_y_a_24h": m24,
                    "ratio_24h": round(m / m24, 2) if m24 else None, "rang_ape": r.get("rank"), "rang_st": None}
    for r in stw.get("rows") or []:
        t = r["symbol"]
        if t in base or t in banned or not t.replace(".", "").isalpha() or "." in t:
            continue
        c = cands.setdefault(t, {"t": t, "nom": r.get("title") or t, "mentions": None, "il_y_a_24h": None,
                                 "ratio_24h": None, "rang_ape": None, "rang_st": None})
        c["rang_st"] = r.get("rank")
    # Yahoo Finance : les plus recherchés aux États-Unis et au Canada (inclut la TSX et la TSX-V)
    for r in ((gext or {}).get("yahoo") or {}).get("rows") or []:
        t = r["symbol"]
        if t.split(".")[0] in base or t in banned or not SYMBOL_RE.match(t):
            continue
        c = cands.setdefault(t, {"t": t, "nom": t, "mentions": None, "il_y_a_24h": None, "ratio_24h": None,
                                 "rang_ape": None, "rang_st": None})
        c["rang_yahoo"] = r["rank"]
        c["region_yahoo"] = r["region"]

    if data.get("demo") and not cands:                           # DÉMO : candidats fictifs pour tester la chaîne
        for i, (t, n) in enumerate([("PNNY", "Penny Démo"), ("RKLB", "Rocket Lab (démo)"), ("IONQ", "IonQ (démo)")]):
            cands[t] = {"t": t, "nom": n, "mentions": 180 - 40 * i, "il_y_a_24h": 60, "ratio_24h": round((180 - 40 * i) / 60, 2),
                        "rang_ape": 20 + i, "rang_st": 3 + i}

    def prio(c):
        return (-(c["mentions"] or 0) * (1 + min(c["ratio_24h"] or 1, 5)) - (60 - (c["rang_st"] or 60)) * 10
                - (30 - (c.get("rang_yahoo") or 30)) * 12)
    pool = sorted(cands.values(), key=prio)[: int(dc.get("max_candidats", 12))]
    if not pool:
        return []
    q = _quality_demo([c["t"] for c in pool]) if data.get("demo") else _quality_live([c["t"] for c in pool])
    out = []
    capmin = float(dc.get("capitalisation_min_musd", 500)) * 1e6
    for c in pool:
        info = q.get(c["t"])
        if not info or not info["cap"] or info["cap"] < capmin:
            continue
        if info["type"] and info["type"] not in ("EQUITY", ""):
            continue
        tech = info["tech"]
        if not tech or (tech.get("price") or 0) < float(dc.get("prix_min", 3)):
            continue
        men = c["mentions"]
        pts = thermo_points(men, c["rang_st"], None, None) + (1 if c.get("rang_yahoo") else 0)
        thermo = min(5, 1 + pts)
        close = info["close"]
        chg1m = round(float(close.iloc[-1] / close.iloc[-22] - 1) * 100, 2) if len(close) > 22 else None
        vig = vigilance(thermo, tech.get("rsi"), men, chg1m)
        if info.get("nom") and c["nom"] == c["t"]:
            c["nom"] = info["nom"]
        out.append({**c, "src": "decouverte", "cap_musd": round(info["cap"] / 1e6), "prix": round(tech["price"], 2),
                    "chg1d": round(tech["chg_1d"], 2), "chg1m": chg1m, "rsi": round(tech["rsi"], 1) if tech.get("rsi") is not None else None,
                    "tendance": tech.get("trend"), "signal_tech": tech.get("signal"), "thermo": thermo, "vigilance": vig,
                    "vigilance_fr": VIG_FR[vig], "_close": close})
        if len(out) >= int(dc.get("max_retenus", 6)):
            break
    return out


def _demo_signals(titres: List[Dict[str, Any]]) -> None:
    """MODE DÉMO SEULEMENT : les données synthétiques n'ont pas d'historique; on simule un signal précoce
    sur un titre calme pour pouvoir tester les brouillons et les visuels. Jamais appelé en production."""
    calmes = sorted([x for x in titres if x["thermo"] <= 3 and x["vigilance"] == "calme" and (x["rsi"] or 50) < 70],
                    key=lambda x: x["t"])
    for x in calmes[:1]:
        x["accel"] = sorted(set(x["accel"]) | {"wikipedia", "youtube"})
        x["canaux"]["wikipedia"].update({"ratio_8sem": 1.9, "z": 2.4})
        x["canaux"]["youtube"]["ratio"] = 3.1
        x["raisons"] = ["pages Wikipédia ×1,9 vs 8 semaines", "vues YouTube ×3,1"]
        x["precoce"], x["precoce_type"] = True, "constructif"
        x["note"] = round(x["note"] + 2, 2)


# ── assemblage ──────────────────────────────────────────────────────────────
def _ext_for(t: str, focus: Dict[str, Any]) -> Dict[str, Any]:
    return {k: ((v or {}).get("by_ticker") or {}).get(t) for k, v in (focus or {}).items() if k != "wikidata"}


def baselines(hist: Optional[List[Dict[str, Any]]], today: str) -> Dict[str, Dict[str, List[Any]]]:
    """Valeurs des jours précédents des sources sans historique propre (Google News, Bluesky), par titre."""
    out: Dict[str, Dict[str, List[Any]]] = {}
    for h in hist or []:
        if h.get("date") == today:
            continue
        for x in h.get("titres", []) + h.get("decouvertes", []):
            e = ((x.get("canaux") or {}).get("ext")) or {}
            for k in ("gnews_n24", "bsky_n24"):
                out.setdefault(x["t"], {}).setdefault(k, []).append(e.get(k))
    return out


def enrich_decouverte(d: Dict[str, Any], ext: Dict[str, Any], gext: Dict[str, Any], base: Dict[str, List[Any]],
                      wiki: Optional[Dict[str, Any]]) -> None:
    xs = ext_signals(d["t"], ext, gext, base)
    wk = wiki_stats(wiki)
    d.setdefault("_thermo0", d["thermo"])
    accel = list(xs["accel"])
    raisons = []
    if d.get("ratio_24h") and d["ratio_24h"] >= 1.8 and (d.get("mentions") or 0) >= 10:
        accel.insert(0, "reddit")
        raisons.append(f"mentions Reddit ×{_fr(d['ratio_24h'])}")
    if wk["ratio"] is not None and wk["ratio"] >= 1.4 and (wk["z"] or 0) >= 1.5:
        accel.append("wikipedia")
        raisons.append(f"pages Wikipédia ×{_fr(wk['ratio'])} vs 8 semaines")
    d["accel"], d["raisons"], d["contexte"] = accel, raisons + xs["raisons"], xs["flags"]
    d["thermo"] = min(5, d["_thermo0"] + xs["pts"])
    d["canaux"] = {"reddit": {"mentions": d.get("mentions"), "il_y_a_24h": d.get("il_y_a_24h"), "ratio_24h": d.get("ratio_24h")},
                   "wikipedia": {"ratio_8sem": wk["ratio"], "z": wk["z"], "moy7": wk["m7"]}, "ext": xs["info"]}
    if xs["euphorie"] and d["vigilance"] == "calme":
        d["vigilance"], d["vigilance_fr"] = "jaune", VIG_FR["jaune"]
    d["precoce"], d["chaud"] = False, d["thermo"] >= 4


def run_radar(data: Dict[str, Any], content: Dict[str, Any], site_dir: Path, cfg: Dict[str, Any],
              extra: Optional[Dict[str, Any]] = None, hist: Optional[List[Dict[str, Any]]] = None,
              decs: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """extra = {"global": sources globales, "focus": sources par titre, "status": [...]} (pinson/sources.py).
    Sans extra : radar de base (premier passage, sert à choisir les titres à examiner en profondeur)."""
    ddir = Path(site_dir) / "data"
    uni = read_reg(ddir / "universe.js") or {}
    market = read_reg(ddir / "market.js") or {}
    excl = set(cfg.get("exclure", []))
    gext = (extra or {}).get("global") or {}
    focus = (extra or {}).get("focus") or {}
    wd = focus.get("wikidata") or {}
    base = baselines(hist, data["date_iso"])
    titres, details = [], {}
    for rec in uni.get("companies", []):
        if rec["t"] in excl:
            continue
        det = read_reg(ddir / "t" / f"{rec['t']}.js") or {}
        if not det.get("wiki") and (wd.get("series") or {}).get(rec["t"]):
            det["wiki"] = wd["series"][rec["t"]]               # article trouvé par Wikidata
        details[rec["t"]] = det
        titres.append(analyse_titre(rec, det, _ext_for(rec["t"], focus), gext, base.get(rec["t"])))

    if data.get("demo"):
        _demo_signals(titres)

    fg = data["fg_stocks"]["score"]
    vixq = (data.get("indices") or {}).get("^VIX")
    daily = (market.get("daily") or [{}])[-1]
    aa = content.get("aaii") or {}
    marche = {"fg": fg, "fg_label": data["fg_stocks"]["label"], "fg_hist": data["fg_stocks"].get("history", []),
              "fg_crypto": data["fg_crypto"]["score"], "fg_crypto_label": data["fg_crypto"]["label"],
              "vix": round(vixq["price"], 2) if vixq else None, "pct_au_dessus_ma200": daily.get("pct200"),
              "aaii_ecart": round(aa["bull"] - aa["bear"], 1) if aa.get("bull") is not None else None,
              "aaii_date": aa.get("as_of"), **{"meteo_" + k: v for k, v in meteo(fg).items()}}
    for k in ("^GSPC", "^IXIC", "^GSPTSE"):
        q = (data.get("indices") or {}).get(k)
        marche[{"^GSPC": "sp500_1j", "^IXIC": "nasdaq_1j", "^GSPTSE": "tsx_1j"}[k]] = round(q["chg_1d"], 2) if q else None

    # fronts chauds par industrie : au moins 2 titres qui accélèrent ou gazouillent fort
    fronts = []
    by_ind: Dict[str, List[Dict[str, Any]]] = {}
    for x in titres:
        by_ind.setdefault(x["ind"], []).append(x)
    for ind, xs in by_ind.items():
        hot = [x for x in xs if x["accel"] or x["chaud"]]
        if len(hot) >= 2:
            fronts.append({"ind": ind, "n": len(hot), "sur": len(xs), "thermo_moy": round(sum(x["thermo"] for x in xs) / len(xs), 1),
                           "tickers": [x["t"] for x in sorted(hot, key=lambda x: -x["thermo"])][:4]})
    fronts.sort(key=lambda f: (-f["n"], -f["thermo_moy"]))

    if decs is None:
        decs = decouvertes(data, {x["t"] for x in titres}, cfg, gext)
    for d in decs:
        w = (wd.get("series") or {}).get(d["t"])
        if w:
            details[d["t"]] = {"wiki": w}
        enrich_decouverte(d, _ext_for(d["t"], focus), gext, base.get(d["t"], {}), w)
    chauds = sorted([x for x in titres if x["chaud"]], key=lambda x: (-x["thermo"], -(x["canaux"]["reddit"]["mentions"] or 0)))
    precoces = sorted([x for x in titres if x["precoce"]], key=lambda x: (-len(x["accel"]), -x["note"]))
    vigil = sorted([x for x in titres if x["vigilance"] in ("orange", "rouge")], key=lambda x: (-x["thermo"], -(x["rsi"] or 0)))
    idees = sorted([x for x in titres if x["precoce"] and x["vigilance"] in ("calme", "jaune")
                    and (x["confluence"]["verdict"] or "") not in ("VENTE", "FORT VENTE")], key=lambda x: -x["note"])[:3]
    return {
        "date": data["date_iso"], "date_fr": data["date_fr"], "demo": bool(data.get("demo")),
        "marche": marche, "titres": sorted(titres, key=lambda x: (-x["thermo"], x["t"])), "fronts": fronts[:3],
        "decouvertes": decs, "crypto_tendance": (gext.get("crypto") or {}).get("coins", [])[:5],
        "sources": (extra or {}).get("status", []),
        "resume": {"chauds": [x["t"] for x in chauds[:5]], "precoces": [x["t"] for x in precoces[:5]],
                   "vigilance": [x["t"] for x in vigil[:5]], "idees": [x["t"] for x in idees]},
        "_details": details,
    }


def save_radar(radar: Dict[str, Any], hist_dir: Path, keep: int = 400) -> Path:
    """Historique quotidien du radar (sert au fil de la semaine et au bilan des signaux précoces)."""
    hist_dir.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in radar.items() if not k.startswith("_")}
    clean["decouvertes"] = [{k: v for k, v in d.items() if not k.startswith("_")} for d in radar["decouvertes"]]
    p = hist_dir / f"radar_{radar['date']}.json"
    p.write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")
    files = sorted(hist_dir.glob("radar_*.json"))
    for old in files[:-keep]:
        old.unlink()
    return p


def load_history(hist_dir: Path, days: int = 35) -> List[Dict[str, Any]]:
    out = []
    lim = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    for p in sorted(Path(hist_dir).glob("radar_*.json")):
        if p.stem.split("_")[1] >= lim:
            try:
                out.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception:                                    # noqa: BLE001
                pass
    return out


def weekly_summary(hist: List[Dict[str, Any]], radar_now: Dict[str, Any]) -> Dict[str, Any]:
    """Synthèse de la semaine (5 derniers relevés) + bilan honnête des signaux précoces émis il y a 1 à 4 semaines."""
    week = [h for h in hist if h["date"] > (datetime.strptime(radar_now["date"], "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d")]
    count: Dict[str, Dict[str, Any]] = {}
    for h in week:
        for x in h["titres"]:
            c = count.setdefault(x["t"], {"t": x["t"], "nom": x["nom"], "jours_chaud": 0, "jours_precoce": 0, "thermo_max": 0, "ind": x["ind"]})
            c["jours_chaud"] += 1 if x["chaud"] else 0
            c["jours_precoce"] += 1 if x["precoce"] else 0
            c["thermo_max"] = max(c["thermo_max"], x["thermo"])
    now_px = {x["t"]: x["prix"] for x in radar_now["titres"]}
    # bilan : premier signal précoce de chaque titre entre J-28 et J-7, comparé au prix d'aujourd'hui
    lo = (datetime.strptime(radar_now["date"], "%Y-%m-%d") - timedelta(days=28)).strftime("%Y-%m-%d")
    hi = (datetime.strptime(radar_now["date"], "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d")
    first: Dict[str, Dict[str, Any]] = {}
    for h in hist:
        if not (lo <= h["date"] <= hi):
            continue
        for x in h["titres"]:
            if x["precoce"] and x["t"] not in first and x.get("prix"):
                first[x["t"]] = {"t": x["t"], "date": h["date"], "prix_signal": x["prix"]}
    bilan = []
    for t, f in first.items():
        if now_px.get(t):
            bilan.append({**f, "prix_aujourdhui": now_px[t], "variation_pct": round((now_px[t] / f["prix_signal"] - 1) * 100, 1)})
    bilan.sort(key=lambda b: b["date"])
    return {"jours": len(week), "du": week[0]["date"] if week else None, "au": radar_now["date"],
            "plus_chauds": sorted([c for c in count.values() if c["jours_chaud"]], key=lambda c: (-c["jours_chaud"], -c["thermo_max"]))[:5],
            "precoces": sorted([c for c in count.values() if c["jours_precoce"]], key=lambda c: -c["jours_precoce"])[:5],
            "bilan_precoces": bilan,
            "bilan_moyenne_pct": round(sum(b["variation_pct"] for b in bilan) / len(bilan), 1) if bilan else None}
