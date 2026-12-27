"""textes.py — Vocabulaire bilingue du site : (français, anglais)."""

INDUSTRIES = {"Automobile et robotique": "Automotive and robotics", "Commerce de détail": "Retail",
              "Cybersécurité et réseaux": "Cybersecurity and networking", "Logiciels et infonuagique": "Software and cloud",
              "Plateformes Internet": "Internet platforms", "Semi-conducteurs": "Semiconductors",
              "Spatial et télécoms": "Space and telecom", "Autres": "Other"}
METEO = {"tempete": ("Tempête de peur", "Storm of fear"), "nuageux": ("Ciel nuageux", "Cloudy skies"),
         "variable": ("Temps variable", "Changeable skies"), "soleil": ("Ensoleillé", "Sunny"),
         "canicule": ("Canicule", "Heat wave"), "nd": ("Météo indisponible", "No reading today")}
SIGNAL = {"ACHAT": ("Haussier", "Bullish"), "NEUTRE": ("Neutre", "Neutral"), "PRUDENCE": ("Fragile", "Weak"), "VENTE": ("Baissier", "Bearish")}
TENDANCE = {"Golden Cross": ("Haussière (MM50 au-dessus de la MM200)", "Up (50-day average above the 200-day)"),
            "Death Cross": ("Baissière (MM50 sous la MM200)", "Down (50-day average below the 200-day)"),
            "Neutre": ("Neutre (moyennes au même niveau)", "Flat (averages level)")}
VIGILANCE = {"calme": ("Calme", "Calm"), "jaune": ("Vigilance jaune", "Yellow alert"),
             "orange": ("Vigilance orange", "Orange alert"), "rouge": ("Vigilance rouge", "Red alert")}
CANAUX = {"reddit": ("Reddit", "Reddit"), "wikipedia": ("Wikipédia", "Wikipedia"), "youtube": ("YouTube", "YouTube"),
          "stocktwits": ("StockTwits", "StockTwits"), "initiés": ("Initiés", "Insiders"), "nouvelles": ("Nouvelles", "News"),
          "hackernews": ("Hacker News", "Hacker News"), "bluesky": ("Bluesky", "Bluesky"), "13d": ("SEC 13D", "SEC 13D"),
          "analystes": ("Analystes", "Analysts")}

# nom interne → (nom affiché, ce que la source mesure). Une source absente de cette table n'est pas montrée.
SOURCES = {
    "ApeWisdom": (("Reddit, par ApeWisdom", "Reddit, via ApeWisdom"),
                  ("Mentions de chaque titre dans les forums boursiers de Reddit, sur 24 heures", "Mentions of each stock across Reddit's investing forums over 24 hours")),
    "StockTwits": (("StockTwits, tendances", "StockTwits trending"),
                   ("Titres les plus actifs du réseau StockTwits", "Most active stocks on the StockTwits network")),
    "StockTwits (sentiment)": (("StockTwits, humeur", "StockTwits mood"),
                               ("Part de messages haussiers dans le fil de chaque titre", "Share of bullish messages in each stock's feed")),
    "Bluesky": (("Bluesky", "Bluesky"), ("Messages contenant le symbole exact, sur 24 heures", "Posts containing the exact ticker over 24 hours")),
    "Hacker News": (("Hacker News", "Hacker News"), ("Discussions de la communauté techno, sur 7 jours", "Tech community discussions over 7 days")),
    "Wikipédia": (("Wikipédia", "Wikipedia"), ("Pages vues des articles de sociétés : la curiosité du grand public", "Page views of company articles: general public curiosity")),
    "Yahoo Finance (tendances US + CA)": (("Yahoo Finance, tendances", "Yahoo Finance trending"),
                                          ("Titres les plus consultés aux États-Unis et au Canada", "Most viewed tickers in the U.S. and Canada")),
    "Google News": (("Google Actualités", "Google News"), ("Nombre d'articles par société, sur 24 heures et 7 jours", "Number of articles per company over 24 hours and 7 days")),
    "GDELT (médias mondiaux)": (("GDELT", "GDELT"), ("Couverture dans les médias du monde entier, sur 21 jours", "Coverage in media worldwide over 21 days")),
    "FINRA (ventes à découvert)": (("FINRA", "FINRA"), ("Part des ventes à découvert dans le volume", "Short sales as a share of volume")),
    "Nasdaq (calendrier des résultats)": (("Nasdaq, calendrier", "Nasdaq calendar"), ("Dates des prochains résultats financiers", "Upcoming earnings dates")),
    "Yahoo Finance (cours)": (("Yahoo Finance, cours", "Yahoo Finance prices"), ("Clôtures quotidiennes, base des indicateurs techniques", "Daily closes, the basis for technical indicators")),
    "CNN Fear & Greed": (("CNN Fear & Greed", "CNN Fear & Greed"), ("Humeur générale de la bourse américaine, de 0 à 100", "Overall U.S. market mood, from 0 to 100")),
    "Fear & Greed crypto": (("Alternative.me", "Alternative.me"), ("Humeur du marché des cryptomonnaies, de 0 à 100", "Crypto market mood, from 0 to 100")),
    "CoinGecko": (("CoinGecko", "CoinGecko"), ("Prix des cryptomonnaies", "Cryptocurrency prices")),
    "SEC EDGAR": (("SEC, initiés", "SEC insider filings"), ("Achats et ventes déclarés par les dirigeants", "Purchases and sales reported by executives")),
    "SEC (8-K, 13D/13G)": (("SEC, prises de participation", "SEC ownership filings"), ("Investisseurs qui franchissent 5 % du capital", "Investors crossing 5% ownership")),
    "YouTube": (("YouTube", "YouTube"), ("Vidéo la plus vue de la semaine sur chaque titre", "Most viewed video of the week on each stock")),
    "Finnhub": (("Finnhub", "Finnhub"), ("Nouvelles et recommandations d'analystes", "News and analyst recommendations")),
    "Alpha Vantage": (("Alpha Vantage", "Alpha Vantage"), ("Ton des nouvelles", "News sentiment")),
}
# clés gratuites que le propriétaire du site peut ajouter
AVEC_CLE = {"SEC EDGAR", "SEC (8-K, 13D/13G)", "YouTube", "Finnhub", "Alpha Vantage"}
for _k in SOURCES:
    SOURCES[_k] = {"nom": SOURCES[_k][0], "mesure": SOURCES[_k][1], "cle": _k in AVEC_CLE}


def vues_wiki(x):
    return ((x.get("canaux") or {}).get("wikipedia") or {}).get("moy7")


def _fois(v, f):
    return ("× " if f.fr else "×") + f.nombre(v, 1)


def raisons(x, lang, f):
    """Pourquoi l'attention monte, dans la langue de la page, à partir des mesures (jamais de texte libre des sources)."""
    fr, c, a, out = lang == "fr", x.get("canaux") or {}, x.get("accel") or [], []
    r, w, e = c.get("reddit") or {}, c.get("wikipedia") or {}, c.get("ext") or {}
    if "reddit" in a:
        if (r.get("ratio_24h") or 0) >= 1.8:
            out.append(f"mentions Reddit {_fois(r['ratio_24h'], f)} en 24 heures" if fr else f"Reddit mentions {_fois(r['ratio_24h'], f)} in 24 hours")
        elif r.get("ratio_historique"):
            out.append(f"mentions Reddit {_fois(r['ratio_historique'], f)} par rapport à l'habitude" if fr else f"Reddit mentions {_fois(r['ratio_historique'], f)} versus usual")
    if "wikipedia" in a:
        if (w.get("ratio_8sem") or 0) >= 1.4:
            out.append(f"lectures Wikipédia {_fois(w['ratio_8sem'], f)} par rapport à 8 semaines" if fr else f"Wikipedia views {_fois(w['ratio_8sem'], f)} versus 8 weeks")
        elif w.get("chg7_pct") is not None:
            out.append(f"lectures Wikipédia {f.pct(w['chg7_pct'], 0)} en une semaine" if fr else f"Wikipedia views {f.pct(w['chg7_pct'], 0)} in a week")
    if "stocktwits" in a:
        out.append("entrée dans les tendances StockTwits" if fr else "newly trending on StockTwits")
    if "youtube" in a:
        out.append("vues YouTube en forte hausse" if fr else "YouTube views surging")
    if "nouvelles" in a:
        if (e.get("gdelt_ratio") or 0) >= 2:
            out.append(f"couverture médiatique {_fois(e['gdelt_ratio'], f)}" if fr else f"media coverage {_fois(e['gdelt_ratio'], f)}")
        elif e.get("gnews_n24"):
            out.append(f"{e['gnews_n24']} articles en 24 heures" if fr else f"{e['gnews_n24']} articles in 24 hours")
        else:
            out.append("nouvelles plus nombreuses" if fr else "more news than usual")
    if "hackernews" in a:
        out.append(f"{e.get('hn_n7')} discussions sur Hacker News en 7 jours" if fr else f"{e.get('hn_n7')} Hacker News threads in 7 days")
    if "bluesky" in a:
        out.append(f"{e.get('bsky_n24')} messages Bluesky en 24 heures" if fr else f"{e.get('bsky_n24')} Bluesky posts in 24 hours")
    if "initiés" in a:
        out.append("achats de dirigeants" if fr else "insider buying")
    if "13d" in a:
        out.append("prise de participation de 5 % ou plus" if fr else "new stake of 5% or more")
    if "analystes" in a:
        out.append("analystes plus favorables" if fr else "analysts turning positive")
    return out


def contexte(x, lang, f):
    """Éléments à connaître avant de s'emballer."""
    fr, e, out = lang == "fr", ((x.get("canaux") or {}).get("ext") or {}), []
    st = ((x.get("canaux") or {}).get("stocktwits") or {}).get("rang") or x.get("rang_st")
    if st:
        out.append(f"{st}{'er' if st == 1 else 'e'} rang des tendances StockTwits" if fr else f"number {st} on StockTwits trending")
    if e.get("resultats_le"):
        out.append(f"résultats prévus le {f.date(e['resultats_le'], False)}" if fr else f"earnings expected {f.date(e['resultats_le'], False)}")
    if e.get("yahoo_tendance"):
        out.append("parmi les titres les plus consultés sur Yahoo Finance" if fr else "among the most viewed on Yahoo Finance")
    s, m = e.get("short_pct"), e.get("short_moy_pct")
    if s is not None and s >= 60 and s >= (m or 0) + 8:
        out.append(f"ventes à découvert à {f.pct(s, 0, False)} du volume" if fr else f"short sales at {f.pct(s, 0, False)} of volume")
    h = e.get("stw_pct_haussier")
    if h is not None and h >= 85:
        out.append(f"{f.pct(h, 0, False)} de messages haussiers sur StockTwits, signe d'euphorie" if fr else f"{f.pct(h, 0, False)} bullish messages on StockTwits, a sign of euphoria")
    return out
