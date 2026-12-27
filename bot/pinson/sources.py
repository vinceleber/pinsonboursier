"""
sources.py — Sources gratuites supplémentaires du radar du Pinson (en plus d'ApeWisdom, StockTwits, Wikipédia,
Google Trends, YouTube et SEC formulaire 4, déjà collectés par le rapport).

SANS CLÉ
  Yahoo Finance « tendances »  titres les plus recherchés, États-Unis ET Canada (découvertes TSX)
  Google News (RSS)            nombre d'articles sur 24 h et 7 jours par société
  GDELT (DOC 2.0)              volume de couverture médiatique mondiale sur 21 jours (accélération des nouvelles)
  Hacker News (Algolia)        discussions techno sur 28 jours
  StockTwits (fil par titre)   part de messages haussiers / baissiers
  FINRA Reg SHO                part des ventes à découvert dans le volume (10 dernières séances, J-1)
  SEC EDGAR                    8-K (événements) et 13D/13G (prises de participation importantes) — SEC_USER_AGENT déjà configuré
  Nasdaq                       calendrier des résultats des 7 prochains jours
  CoinGecko                    cryptomonnaies en tendance
  Bluesky (recherche publique) messages contenant le cashtag exact sur 24 h
  Wikidata                     trouve l'article Wikipédia de tout titre (découvertes comprises) pour suivre ses pages vues
GRATUIT AVEC INSCRIPTION (secret facultatif; sans lui, la source est simplement ignorée)
  Finnhub        FINNHUB_API_KEY  : nouvelles de la société, tendance des recommandations d'analystes (60 appels/min)
  Alpha Vantage  ALPHAVANTAGE_API_KEY : tonalité des nouvelles (25 appels/jour : 5 titres seulement)

Chaque source est isolée : une panne donne « indisponible » et le radar continue. Aucune valeur inventée.
Les sources non officielles (Yahoo, Nasdaq, Google News RSS) peuvent changer sans préavis.
"""
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

import requests

BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/128.0 Safari/537.36")
SUFFIXES = re.compile(r",?\s+(inc\.?|corp\.?|corporation|ltd\.?|limited|plc|co\.?|company|holdings?|group|n\.v\.|s\.a\.|"
                      r"technologies|technology|platforms|\(.*?\)|class [a-c])$", re.I)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get(url: str, params=None, headers=None, timeout: int = 20) -> requests.Response:
    h = {"User-Agent": BROWSER_UA, "Accept": "application/json, text/plain, */*"}
    h.update(headers or {})
    r = requests.get(url, params=params, headers=h, timeout=timeout)
    r.raise_for_status()
    return r


def clean_name(name: str) -> str:
    n = (name or "").strip()
    for _ in range(3):
        n2 = SUFFIXES.sub("", n).strip()
        if n2 == n:
            break
        n = n2
    return n or name


def _us(t: str) -> bool:
    return "." not in t and "-" not in t and not t.startswith("^")


# ── sources globales ────────────────────────────────────────────────────────
def yahoo_trending(regions=("US", "CA"), count: int = 25) -> Dict[str, Any]:
    rows, ok = [], 0
    for reg in regions:
        try:
            j = _get(f"https://query1.finance.yahoo.com/v1/finance/trending/{reg}", params={"count": count}).json()
            quotes = ((j.get("finance") or {}).get("result") or [{}])[0].get("quotes", [])
            for i, q in enumerate(quotes, 1):
                s = str(q.get("symbol", "")).upper()
                if s:
                    rows.append({"symbol": s, "region": reg, "rank": i})
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Yahoo tendances {reg} : {e}")
        time.sleep(0.5)
    by = {}
    for r in rows:
        by.setdefault(r["symbol"], r)
    return {"available": ok > 0, "rows": rows, "by_symbol": by}


def coingecko_trending() -> Dict[str, Any]:
    try:
        j = _get("https://api.coingecko.com/api/v3/search/trending").json()
        coins = [{"symbole": c["item"].get("symbol", "").upper(), "nom": c["item"].get("name"),
                  "rang_capitalisation": c["item"].get("market_cap_rank")} for c in j.get("coins", [])][:10]
        return {"available": bool(coins), "coins": coins}
    except Exception as e:                                       # noqa: BLE001
        print(f"[WARN] CoinGecko tendances : {e}")
        return {"available": False, "coins": []}


def nasdaq_earnings(days: int = 7) -> Dict[str, Any]:
    out: Dict[str, str] = {}
    ok = 0
    d = _now().date()
    for i in range(days + 1):
        day = d + timedelta(days=i)
        if day.weekday() >= 5:
            continue
        try:
            j = _get("https://api.nasdaq.com/api/calendar/earnings", params={"date": day.isoformat()},
                     headers={"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}).json()
            for row in ((j.get("data") or {}).get("rows") or []):
                s = str(row.get("symbol", "")).upper()
                if s and s not in out:
                    out[s] = day.isoformat()
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Nasdaq calendrier {day} : {e}")
            if not ok and i >= 1:                                # deux jours sans réponse : le site bloque le serveur
                break
        time.sleep(0.6)
    return {"available": ok > 0, "by_symbol": out}


# ── sources par titre ───────────────────────────────────────────────────────
def google_news(focus: List[Dict[str, str]]) -> Dict[str, Any]:
    res, ok = {}, 0
    for f in focus:
        q = f'"{clean_name(f["nom"])}" when:7d'
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
        try:
            root = ET.fromstring(_get(url, headers={"Accept": "application/rss+xml"}).content)
            items = root.findall("./channel/item")
            now = _now()
            n24 = n7 = 0
            top = None
            for it in items:
                try:
                    dt = parsedate_to_datetime(it.findtext("pubDate"))
                except Exception:                                # noqa: BLE001
                    continue
                age = (now - dt).total_seconds() / 3600
                if age <= 24 * 7:
                    n7 += 1
                if age <= 24:
                    n24 += 1
                    top = top or {"titre": (it.findtext("title") or "")[:160], "source": it.findtext("source") or ""}
            res[f["t"]] = {"n24": n24, "n7": n7, "plafond": len(items) >= 100,
                           "ratio": round(n24 / (n7 / 7.0), 2) if n7 else None, "une": top}
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Google News {f['t']} : {e}")
        time.sleep(1.0)
    return {"available": ok > 0, "by_ticker": res}


def gdelt(focus: List[Dict[str, str]], max_n: int = 20) -> Dict[str, Any]:
    """Articles par jour (21 jours). ratio = moyenne des 3 derniers jours ÷ moyenne des 18 jours précédents."""
    res, ok, echecs, debut = {}, 0, 0, time.time()
    for f in focus[:max_n]:
        if (echecs >= 3 and not ok) or time.time() - debut > 240:  # service saturé ou trop lent : on n'insiste pas
            break
        try:
            j = _get("https://api.gdeltproject.org/api/v2/doc/doc", timeout=30, params={
                "query": f'"{clean_name(f["nom"])}" sourcelang:english', "mode": "timelinevolraw", "timespan": "21d", "format": "json"}).json()
            pts = ((j.get("timeline") or [{}])[0]).get("data") or []
            daily: Dict[str, float] = {}
            for p in pts:
                daily[p["date"][:8]] = daily.get(p["date"][:8], 0) + float(p.get("value") or 0)
            days = [daily[k] for k in sorted(daily)]
            if len(days) >= 10:
                last, base = sum(days[-3:]) / 3, sum(days[:-3]) / max(1, len(days) - 3)
                res[f["t"]] = {"moy3j": round(last, 1), "moy_base": round(base, 1), "ratio": round(last / base, 2) if base else None,
                               "serie": days[-21:]}
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            echecs += 1
            print(f"[WARN] GDELT {f['t']} : {e}")
        time.sleep(5.5)                                          # GDELT demande au plus une requête toutes les 5 secondes
    return {"available": ok > 0, "by_ticker": res}


def hackernews(focus: List[Dict[str, str]]) -> Dict[str, Any]:
    res, ok = {}, 0
    now = int(time.time())
    for f in focus:
        try:
            j = _get("https://hn.algolia.com/api/v1/search_by_date", params={
                "query": f'"{clean_name(f["nom"])}"', "tags": "story", "hitsPerPage": 200,
                "numericFilters": f"created_at_i>{now - 28 * 86400}"}).json()
            ts = [h.get("created_at_i", 0) for h in j.get("hits", [])]
            n7 = sum(1 for t in ts if t > now - 7 * 86400)
            prev = (len(ts) - n7) / 3.0
            res[f["t"]] = {"n7": n7, "moy_7j_precedentes": round(prev, 1), "ratio": round(n7 / prev, 2) if prev else None}
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Hacker News {f['t']} : {e}")
        time.sleep(0.4)
    return {"available": ok > 0, "by_ticker": res}


def stocktwits_sentiment(focus: List[Dict[str, str]]) -> Dict[str, Any]:
    res, ok = {}, 0
    for f in focus:
        syms = [f["t"], f["t"].replace(".TO", ".CA")] if f["t"].endswith(".TO") else [f["t"]]
        try:
            j = None
            for sym in syms:
                try:
                    j = _get(f"https://api.stocktwits.com/api/2/streams/symbol/{sym}.json").json()
                    break
                except Exception:                                # noqa: BLE001
                    if sym == syms[-1]:
                        raise
            msgs = j.get("messages", [])
            bull = sum(1 for m in msgs if ((m.get("entities") or {}).get("sentiment") or {}).get("basic") == "Bullish")
            bear = sum(1 for m in msgs if ((m.get("entities") or {}).get("sentiment") or {}).get("basic") == "Bearish")
            times = sorted(datetime.strptime(m["created_at"], "%Y-%m-%dT%H:%M:%SZ") for m in msgs if m.get("created_at"))
            span_h = (times[-1] - times[0]).total_seconds() / 3600 if len(times) >= 2 else None
            res[f["t"]] = {"messages": len(msgs), "haussiers": bull, "baissiers": bear,
                           "pct_haussier": round(100 * bull / (bull + bear)) if bull + bear >= 10 else None,
                           "messages_par_heure": round(len(msgs) / span_h, 1) if span_h else None}
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] StockTwits {f['t']} : {e}")
        time.sleep(0.8)
    return {"available": ok > 0, "by_ticker": res}


def finra_short(tickers: List[str], sessions: int = 10) -> Dict[str, Any]:
    """Part des ventes à découvert dans le volume déclaré (FINRA, fichier CNMS). Le fichier du jour paraît vers 18 h : on lit J-1 et avant."""
    want = {t for t in tickers if _us(t)}
    series: Dict[str, List[Tuple[str, float]]] = {}
    got, d = 0, _now().date()
    tries = 0
    while got < sessions and tries < sessions + 8:
        d -= timedelta(days=1)
        tries += 1
        if d.weekday() >= 5:
            continue
        try:
            txt = _get(f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt", timeout=30).text
        except Exception:                                        # noqa: BLE001
            continue
        got += 1
        for line in txt.splitlines()[1:]:
            p = line.split("|")
            if len(p) >= 5 and p[1] in want:
                try:
                    sv, tv = float(p[2]), float(p[4])
                    if tv > 0:
                        series.setdefault(p[1], []).append((d.isoformat(), sv / tv))
                except ValueError:
                    pass
    res = {}
    for t, s in series.items():
        s.sort()
        vals = [v for _, v in s]
        res[t] = {"dernier_pct": round(100 * vals[-1]), "moy_pct": round(100 * sum(vals) / len(vals)), "seances": len(vals),
                  "date": s[-1][0]}
    if not got:
        print("[WARN] FINRA : aucun fichier de ventes à découvert récupéré")
    return {"available": got > 0, "by_ticker": res}


def sec_events(tickers: List[str]) -> Dict[str, Any]:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        return {"available": False, "reason": "SEC_USER_AGENT non configuré", "by_ticker": {}}
    h = {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}
    try:
        r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=h, timeout=20)
        r.raise_for_status()
        cik_by = {v["ticker"].upper(): int(v["cik_str"]) for v in r.json().values()}
    except Exception as e:                                       # noqa: BLE001
        print(f"[WARN] SEC (8-K, 13D) : {e}")
        return {"available": False, "reason": str(e), "by_ticker": {}}
    c7 = (_now() - timedelta(days=7)).strftime("%Y-%m-%d")
    c30 = (_now() - timedelta(days=30)).strftime("%Y-%m-%d")
    res, ok = {}, 0
    for t in [t for t in tickers if _us(t)]:
        cik = cik_by.get(t.upper())
        if not cik:
            continue
        try:
            time.sleep(0.12)
            sub = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=h, timeout=20)
            sub.raise_for_status()
            rec = sub.json()["filings"]["recent"]
            k8 = sum(1 for i, fm in enumerate(rec["form"]) if fm in ("8-K", "8-K/A") and rec["filingDate"][i] >= c7)
            d13 = [rec["form"][i] for i, fm in enumerate(rec["form"])
                   if (fm.startswith("SC 13D") or fm.startswith("SCHEDULE 13D")) and rec["filingDate"][i] >= c30]
            g13 = [fm for i, fm in enumerate(rec["form"])
                   if (fm.startswith("SC 13G") or fm.startswith("SCHEDULE 13G")) and rec["filingDate"][i] >= c30]
            res[t] = {"8k_7j": k8, "13d_30j": len(d13), "13g_30j": len(g13)}
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] SEC {t} : {e}")
    return {"available": ok > 0, "by_ticker": res}


def wikidata_titles(tickers: List[str]) -> Dict[str, str]:
    """Titre de l'article Wikipédia anglais d'après le symbole boursier (Wikidata, propriété P249, bourses NYSE, Nasdaq, TSX)."""
    if not tickers:
        return {}
    syms = {t.split(".")[0]: t for t in tickers}
    vals = " ".join(f'"{s}"' for s in syms)
    q = f"""SELECT ?sym ?exch ?article WHERE {{
      VALUES ?sym {{ {vals} }}
      ?item p:P414 ?st . ?st pq:P249 ?sym ; ps:P414 ?exch .
      FILTER(?exch IN (wd:Q13677, wd:Q82059, wd:Q818723))
      ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> .
    }}"""
    try:
        j = _get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"}, timeout=40,
                 headers={"Accept": "application/sparql-results+json",
                          "User-Agent": "LePinsonBoursier/1.0 (radar personnel; GitHub Actions)"}).json()
    except Exception as e:                                       # noqa: BLE001
        print(f"[WARN] Wikidata : {e}")
        return {}
    out = {}
    for b in j.get("results", {}).get("bindings", []):
        s, ex = b["sym"]["value"], b["exch"]["value"].rsplit("/", 1)[-1]
        t = syms.get(s)
        if not t or t in out:
            continue
        if t.endswith(".TO") != (ex == "Q818723"):
            continue
        out[t] = urllib.parse.unquote(b["article"]["value"].rsplit("/", 1)[-1])
    return out


def bluesky(focus: List[Dict[str, str]]) -> Dict[str, Any]:
    """Messages contenant le cashtag exact ($TICKER) sur 24 h, par la recherche publique de Bluesky (sans compte)."""
    since = (_now() - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    res, ok = {}, 0
    for f in focus:
        sym = f["t"].split(".")[0]
        exact = re.compile(r"\$" + re.escape(sym) + r"(?![A-Za-z0-9])", re.I)    # la recherche ignore le « $ » : on refiltre
        try:
            n, seen, cursor = 0, 0, None
            for _ in range(3):                                   # au plus 300 messages lus
                params = {"q": "$" + sym, "sort": "latest", "since": since, "limit": 100}
                if cursor:
                    params["cursor"] = cursor
                r = requests.get("https://api.bsky.app/xrpc/app.bsky.feed.searchPosts", params=params, timeout=20,
                                 headers={"User-Agent": "LePinsonBoursier/1.0 (radar public; GitHub Actions)"})
                r.raise_for_status()
                j = r.json()
                posts = j.get("posts", [])
                seen += len(posts)
                n += sum(1 for p in posts if exact.search((p.get("record") or {}).get("text") or ""))
                cursor = j.get("cursor")
                if not cursor or not posts:
                    break
                time.sleep(0.4)
            res[f["t"]] = {"n24": n, "plafond": seen >= 300}
            ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Bluesky {f['t']} : {e}")
            if ok == 0 and len(res) == 0 and f is focus[min(2, len(focus) - 1)]:
                break                                            # trois refus d'affilée : inutile d'insister
        time.sleep(0.4)
    return {"available": ok > 0, "by_ticker": res}


def finnhub(focus: List[Dict[str, str]]) -> Dict[str, Any]:
    key = os.environ.get("FINNHUB_API_KEY", "").strip()
    if not key:
        return {"available": False, "reason": "FINNHUB_API_KEY non configurée", "by_ticker": {}}
    res, ok = {}, 0
    to, fr = _now().date(), _now().date() - timedelta(days=7)
    for f in [x for x in focus if _us(x["t"])]:
        rec: Dict[str, Any] = {}
        try:
            news = requests.get("https://finnhub.io/api/v1/company-news", timeout=20,
                                params={"symbol": f["t"], "from": fr.isoformat(), "to": to.isoformat(), "token": key}).json()
            if isinstance(news, list):
                cut = time.time() - 86400
                rec["nouvelles_7j"] = len(news)
                rec["nouvelles_24h"] = sum(1 for n in news if n.get("datetime", 0) >= cut)
            time.sleep(1.1)
            reco = requests.get("https://finnhub.io/api/v1/stock/recommendation", timeout=20,
                                params={"symbol": f["t"], "token": key}).json()
            if isinstance(reco, list) and len(reco) >= 2:
                a, b = reco[0], reco[1]
                pos = lambda r: (r.get("strongBuy", 0) or 0) + (r.get("buy", 0) or 0)       # noqa: E731
                neg = lambda r: (r.get("strongSell", 0) or 0) + (r.get("sell", 0) or 0)     # noqa: E731
                rec["analystes"] = {"periode": a.get("period"), "achat": pos(a), "conserver": a.get("hold"), "vente": neg(a),
                                    "variation_achat": pos(a) - pos(b), "variation_vente": neg(a) - neg(b)}
            time.sleep(1.1)
            if rec:
                res[f["t"]] = rec
                ok += 1
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Finnhub {f['t']} : {e}")
    return {"available": ok > 0, "by_ticker": res}


def alphavantage(focus: List[Dict[str, str]], max_n: int = 5) -> Dict[str, Any]:
    key = os.environ.get("ALPHAVANTAGE_API_KEY", "").strip()
    if not key:
        return {"available": False, "reason": "ALPHAVANTAGE_API_KEY non configurée", "by_ticker": {}}
    res, ok = {}, 0
    for f in [x for x in focus if _us(x["t"])][:max_n]:
        try:
            j = requests.get("https://www.alphavantage.co/query", timeout=30, params={
                "function": "NEWS_SENTIMENT", "tickers": f["t"], "limit": 50, "apikey": key}).json()
            scores = []
            for art in j.get("feed", []):
                for ts in art.get("ticker_sentiment", []):
                    if ts.get("ticker") == f["t"] and float(ts.get("relevance_score", 0)) >= 0.3:
                        scores.append(float(ts.get("ticker_sentiment_score", 0)))
            if scores:
                avg = sum(scores) / len(scores)
                lab = ("haussière" if avg >= 0.35 else "plutôt haussière" if avg >= 0.15 else
                       "baissière" if avg <= -0.35 else "plutôt baissière" if avg <= -0.15 else "neutre")
                res[f["t"]] = {"articles": len(scores), "score": round(avg, 2), "tonalite": lab}
                ok += 1
            elif "Note" in j or "Information" in j:
                print("[WARN] Alpha Vantage : limite quotidienne atteinte")
                break
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Alpha Vantage {f['t']} : {e}")
        time.sleep(13)                                           # 5 appels par minute au plus
    return {"available": ok > 0, "by_ticker": res}


# ── orchestration ───────────────────────────────────────────────────────────
GLOBAL_NAMES = {"yahoo": "Yahoo Finance (tendances US + CA)", "crypto": "CoinGecko (cryptos en tendance)",
                "resultats": "Nasdaq (calendrier des résultats)"}
TICKER_NAMES = {"gnews": "Google News", "gdelt": "GDELT (médias mondiaux)", "hn": "Hacker News", "stw": "StockTwits (sentiment)",
                "short": "FINRA (ventes à découvert)", "sec": "SEC (8-K, 13D/13G)", "bsky": "Bluesky", "finnhub": "Finnhub",
                "av": "Alpha Vantage", "wikidata": "Wikidata → Wikipédia"}


def fetch_global() -> Dict[str, Any]:
    print("  → Pinson : Yahoo tendances, CoinGecko, calendrier des résultats ...")
    return {"yahoo": yahoo_trending(), "crypto": coingecko_trending(), "resultats": nasdaq_earnings()}


def fetch_focus(focus: List[Dict[str, str]], wiki_known: Dict[str, str]) -> Dict[str, Any]:
    """focus : [{"t", "nom"}] — les titres qui méritent un examen approfondi aujourd'hui (≈ 25)."""
    import social_fetcher as sf
    ticks = [f["t"] for f in focus]
    print(f"  → Pinson : examen approfondi de {len(focus)} titres (nouvelles, discussions, ventes à découvert, SEC) ...")
    out = {"gnews": google_news(focus), "gdelt": gdelt(focus), "hn": hackernews(focus), "stw": stocktwits_sentiment(focus),
           "short": finra_short(ticks), "sec": sec_events(ticks), "bsky": bluesky(focus), "finnhub": finnhub(focus),
           "av": alphavantage(focus)}
    missing = [t for t in ticks if t not in wiki_known]
    titles = wikidata_titles(missing)
    out["wikidata"] = {"available": bool(titles), "titles": titles,
                       "series": sf.fetch_wikipedia_series(titles, days=120) if titles else {}}
    return out


def status(glob: Dict[str, Any], foc: Dict[str, Any]) -> List[Dict[str, Any]]:
    st = [{"n": GLOBAL_NAMES[k], "ok": bool(v.get("available"))} for k, v in glob.items() if k in GLOBAL_NAMES]
    for k, v in foc.items():
        if k in TICKER_NAMES:
            st.append({"n": TICKER_NAMES[k], "ok": bool(v.get("available")), "note": v.get("reason", "")})
    return st


# ── démonstration (hors-ligne) ──────────────────────────────────────────────
def fake_global(tickers: List[str]) -> Dict[str, Any]:
    import numpy as np
    rng = np.random.default_rng(31)
    rows = [{"symbol": s, "region": "US" if i < 6 else "CA", "rank": i + 1}
            for i, s in enumerate(list(rng.choice(tickers, 5, replace=False)) + ["SOFI", "HOOD", "WELL.TO", "DOL.TO", "BB.TO"])]
    d = _now().date()
    return {"yahoo": {"available": True, "rows": rows, "by_symbol": {r["symbol"]: r for r in rows}},
            "crypto": {"available": True, "coins": [{"symbole": "BTC", "nom": "Bitcoin", "rang_capitalisation": 1},
                                                    {"symbole": "SOL", "nom": "Solana", "rang_capitalisation": 5}]},
            "resultats": {"available": True, "by_symbol": {t: (d + timedelta(days=int(rng.integers(1, 7)))).isoformat()
                                                            for t in rng.choice(tickers, 6, replace=False)}}}


def fake_focus(focus: List[Dict[str, str]]) -> Dict[str, Any]:
    import numpy as np
    rng = np.random.default_rng(32)
    g, gd, hn, st, sh, sec, bs = {}, {}, {}, {}, {}, {}, {}
    for i, f in enumerate(focus):
        t = f["t"]
        boost = 3.0 if i == 1 else 1.0
        n7 = int(rng.integers(10, 90))
        n24 = int(n7 / 7 * rng.uniform(0.6, 1.6) * boost)
        g[t] = {"n24": n24, "n7": n7, "plafond": False, "ratio": round(n24 / (n7 / 7), 2), "une": None}
        base = float(rng.uniform(5, 60))
        gd[t] = {"moy3j": round(base * rng.uniform(0.7, 1.5) * boost, 1), "moy_base": round(base, 1), "ratio": None, "serie": []}
        gd[t]["ratio"] = round(gd[t]["moy3j"] / base, 2)
        hn[t] = {"n7": int(rng.integers(0, 6)), "moy_7j_precedentes": round(float(rng.uniform(0, 4)), 1), "ratio": None}
        b, s = int(rng.integers(5, 40)), int(rng.integers(2, 20))
        st[t] = {"messages": 30, "haussiers": b, "baissiers": s, "pct_haussier": round(100 * b / (b + s)), "messages_par_heure": 4.0}
        if "." not in t:
            v = int(rng.integers(30, 65))
            sh[t] = {"dernier_pct": v, "moy_pct": v - int(rng.integers(-5, 12)), "seances": 10, "date": "2026-10-23"}
            sec[t] = {"8k_7j": int(rng.integers(0, 3)), "13d_30j": 1 if i == 1 else 0, "13g_30j": 0}
        bs[t] = {"n24": int(rng.integers(0, 60)), "plafond": False}
    return {"gnews": {"available": True, "by_ticker": g}, "gdelt": {"available": True, "by_ticker": gd},
            "hn": {"available": True, "by_ticker": hn}, "stw": {"available": True, "by_ticker": st},
            "short": {"available": True, "by_ticker": sh}, "sec": {"available": True, "by_ticker": sec},
            "bsky": {"available": True, "by_ticker": bs},
            "finnhub": {"available": False, "reason": "démo", "by_ticker": {}}, "av": {"available": False, "reason": "démo", "by_ticker": {}},
            "wikidata": {"available": False, "titles": {}, "series": {}}}
