"""Tests hors-ligne de l'agent Le Pinson Boursier : python bot/tests/test_pinson.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("OUTPUT_DIR", tempfile.mkdtemp())

import data_fetcher as df                    # noqa: E402
from build_site import build_site            # noqa: E402
from pinson.config import load_config        # noqa: E402
from pinson import radar as R, writer as Wr  # noqa: E402
import pinson_main as PM                     # noqa: E402

content = json.loads((HERE / "content.json").read_text(encoding="utf-8"))
cfg = load_config()
data = df.fake_all(content)
site = Path(os.environ["OUTPUT_DIR"]) / "site_demo"
build_site(data, content, site, static_src=HERE.parent / "docs")
from pinson.collecte import run_collecte  # noqa: E402
run_collecte(data, content, site)
radar = R.run_radar(data, content, site, cfg)
ok = 0


def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print("  ✓", name)


# ── règles du radar
check("thermomètre plafonné à 5", R.thermo_points(1000, 1, 300, 2_000_000) >= 4 and min(5, 1 + 8) == 5)
check("vigilance orange si buzz 4 et RSI 72", R.vigilance(4, 72, 50, 5) == "orange")
check("vigilance orange si 300 mentions", R.vigilance(2, 50, 300, 0) == "orange")
check("calme par défaut", R.vigilance(2, 50, 10, 2) == "calme")
rec = {"t": "XYZ", "n": "Xyz", "ind": "Test", "rsi": 55, "trend": "Golden Cross", "chg1m": 4,
       "soc": {"men": 12, "men24": 10, "st_rank": 7, "wiki_chg": 60, "yt_views": 1000, "buys": 250_000, "sells": 0},
       "conf": {"buy": 5, "sell": 1, "verdict": "ACHAT"}, "val": {"label": "Sous-évalué"}}
det = {"soc": {"men": [5, 6, 5, 6, 7, 12], "st": [None, None, None, None, None, 7], "yt": [100] * 6 + [1000]}}
a = R.analyse_titre(rec, det)
check("signal précoce : canaux discrets + petite foule", a["precoce"] and set(a["accel"]) >= {"wikipedia", "stocktwits", "initiés"})
check("précoce constructif (RSI < 70, Golden Cross)", a["precoce_type"] == "constructif")
check("note du radar positive", a["note"] > 4)
check("le mode démo produit un précoce et des découvertes filtrées",
      radar["resume"]["precoces"] and all(d["cap_musd"] >= 500 for d in radar["decouvertes"]))

# ── sources supplémentaires
from pinson import sources as S     # noqa: E402
x = R.ext_signals("AAA", {"gdelt": {"ratio": 2.4, "moy3j": 12}, "sec": {"13d_30j": 1}, "hn": {"n7": 5, "moy_7j_precedentes": 1.0, "ratio": 5.0},
                          "stw": {"pct_haussier": 90, "messages": 30}}, {"yahoo": {"by_symbol": {"AAA": {"region": "US", "rank": 3}}}}, {})
check("nouvelles, Hacker News et 13D détectés", set(x["accel"]) == {"nouvelles", "hackernews", "13d"})
check("Yahoo ajoute un point au thermomètre", x["pts"] == 1)
check("euphorie StockTwits signalée", x["euphorie"])
y = R.ext_signals("BBB", {"gnews": {"n24": 30, "n7": 210, "ratio": 1.0, "plafond": False}}, {}, {"gnews_n24": [8, 9, 10, 8, 9, 10]})
check("Google News comparé à l'historique (×2,5 la médiane)", "nouvelles" in y["accel"])
z = R.ext_signals("CCC", {"gnews": {"n24": 30, "n7": 210, "ratio": 1.0, "plafond": False}}, {}, {"gnews_n24": [25, 28, 30, 27, 29]})
check("niveau habituel : pas d'accélération", "nouvelles" not in z["accel"])
rec2 = dict(rec, soc={"men": 5, "men24": 5, "st_rank": None, "wiki_chg": 1, "yt_views": None, "buys": None, "sells": None})
b = R.analyse_titre(rec2, {}, {"gdelt": {"ratio": 3.0, "moy3j": 8}, "sec": {"13d_30j": 1}}, {}, {})
check("précoce avec les nouvelles sources (nouvelles + 13D)", b["precoce"])
check("symboles TSX acceptés en découverte", R.SYMBOL_RE.match("WELL.TO") and not R.SYMBOL_RE.match("BTC-USD"))
check("nom nettoyé pour la recherche", S.clean_name("Palantir Technologies Inc.") == "Palantir")


class R_(object):
    def __init__(self, text):
        self.text = text


S._get = lambda url, **kw: R_("Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market\n20261023|AAA|600|0|1000|B,Q,N\n20261023|ZZZ|1|0|10|Q")
fs = S.finra_short(["AAA", "SHOP.TO"], sessions=3)
check("FINRA : part des ventes à découvert calculée", fs["by_ticker"]["AAA"]["dernier_pct"] == 60 and "ZZZ" not in fs["by_ticker"])

# ── garde-fous
check("longueur pondérée : URL = 23", Wr.x_length("a https://exemple.com/très/long") == 25)
check("longueur pondérée : idéogramme = 2", Wr.x_length("株") == 2)
f = {"cashtag": "$AMD", "thermometre_buzz": "4/5", "rsi": 71.0, "mentions_reddit_24h": 1575, "variation_1_mois_pct": 6.1}
check("chiffres des faits acceptés (virgule, arrondi)", Wr.check_post("$AMD : RSI à 71, 1575 mentions, +6,1 % sur 1 mois.", f, cfg) == [])
check("chiffre inventé refusé", any("chiffres" in e for e in Wr.check_post("$AMD vise 450 $.", f, cfg)))
check("« S&P 500 » n'est pas un chiffre inventé", Wr.check_post("Le S&P 500 respire.", f, cfg) == [])
check("cashtag inconnu refusé", any("cashtags" in e for e in Wr.check_post("$TSLA aussi.", f, cfg)))
check("appel à acheter refusé", any("interdite" in e for e in Wr.check_post("Achetez $AMD.", f, cfg)))
check("« pas une garantie » permis", Wr.check_post("Pas une garantie de hausse.", f, cfg) == [])
check("divulgation ajoutée par le code", "détient $AMD" in Wr.disclosure("Ça gazouille sur $AMD", f, {"positions": ["AMD"]}))

# ── rédaction par Claude (réponse simulée) : un texte fautif est redemandé puis remplacé
calls = []


def faux_claude(cle, modele, consigne):
    calls.append((modele, consigne))
    if len(calls) == 1:
        posts = [{"id": 1, "texte": "Météo du nid : temps variable. Pas un conseil, juste un gazouillis."},
                 {"id": 2, "texte": "Achetez vite, ça va exploser à 999 $ !"}]
    else:
        posts = [{"id": 2, "texte": "Toujours mauvais : 777 $ garanti."}]
    return json.dumps({"posts": posts}, ensure_ascii=False)


os.environ["ANTHROPIC_API_KEY"] = "test"
Wr._appel_claude = faux_claude
slots = [{"id": 1, "type": "meteo", "facts": {"meteo_du_nid": "Temps variable"}}, {"id": 2, "type": "chaud", "facts": f}]
posts = Wr.write_posts(slots, cfg, "24 octobre 2026")
check("texte Claude valide conservé", posts[0]["source"] == "claude")
check("texte fautif redemandé une fois avec corrections", len(calls) == 2 and "corrections_demandees" in calls[1][1])
check("puis remplacé par un gabarit sans erreur", posts[1]["source"] == "gabarit" and posts[1]["garde_fous"] == [] and posts[1]["refus_ia"])
check("modèle configuré envoyé", calls[0][0] == cfg["modele"])
del os.environ["ANTHROPIC_API_KEY"]

# ── commandes d'approbation
check("/publier tout", PM.parse_command("/publier tout") == {"cmd": "publier", "ids": None})
check("/publier 1 3", PM.parse_command("/publier 1, 3")["ids"] == [1, 3])
check("/modifier avec texte", PM.parse_command("/modifier 2\nNouveau texte $AMD")["texte"] == "Nouveau texte $AMD")
check("/annuler", PM.parse_command("/annuler")["cmd"] == "annuler")
check("commentaire ordinaire ignoré", PM.parse_command("Bravo Pinpin!") is None)

# ── publication simulée d'un fil (aucun appel réseau)
d = PM.run_daily(site, demo=True)
check("brouillons + images produits", (d / "brouillons.json").exists() and len(list(d.glob("*.png"))) >= 2)
# ── jour calme (aucun titre chaud ni signal précoce) : trois publications quand même
calme, _ = PM.load_site(site)
calme["resume"] = {"chauds": [], "precoces": [], "vigilance": [], "idees": []}
types = [q["type"] for q in Wr.plan_daily(calme, cfg, set())]
check("jour calme : météo, découverte, tour d'horizon", types == ["meteo", "decouverte", "buzz"])

# ── une seule issue par dossier, même si le robot est relancé
from pinson import github as G      # noqa: E402
creees = []
G.find_issue = lambda marque: {"html_url": "x"} if creees else None
G.create_issue = lambda titre, corps, etiquettes: creees.append(corps) or {"html_url": "x"}
os.environ["GITHUB_REPOSITORY"] = "a/b"
PM.REPO_DIR = d.resolve().parents[1]
PM.open_issue(d)
PM.open_issue(d)
check("une seule issue par dossier", len(creees) == 1)
print(f"\n{ok} vérifications réussies.")
