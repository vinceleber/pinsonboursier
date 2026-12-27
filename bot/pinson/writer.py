"""
writer.py — Rédaction des brouillons dans la voix de Pinpin le Futé.

1. plan_daily / plan_weekly choisissent les sujets (code, pas l'IA) et réunissent les faits de chaque publication.
2. Claude (API Messages) rédige le texte à partir de ces faits seulement (persona.md).
3. Chaque texte passe les garde-fous : longueur X pondérée, chiffres présents dans les faits, cashtags connus,
   expressions interdites (appels à acheter ou vendre, promesses). Un texte refusé est redemandé une fois,
   puis remplacé par un gabarit déterministe. Sans clé ANTHROPIC_API_KEY, les gabarits sont utilisés directement.
4. La divulgation des positions (pinson.json → positions) est ajoutée par le code, jamais par l'IA.
"""
import json
import os
import re
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .visuals import buzz_rows, cashtag

PERSONA = (Path(__file__).resolve().parent / "persona.md").read_text(encoding="utf-8")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["posts"], "properties": {"posts": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "texte"],
    "properties": {"id": {"type": "integer"}, "texte": {"type": "string"}}}}}}

FORBIDDEN = [r"\bachet(?:ez|er|e)\b", r"\bvend(?:ez|re|s)\b", r"\bfoncez\b", r"\bgaranti", r"sans risque", r"\bexploser\b",
             r"to the moon", r"\bà ne pas manquer\b", r"\bne peut pas perdre\b", r"\bcertain(?:e)? de monter\b",
             r"\bobjectif de (?:cours|prix)\b", r"\bconseil d'achat\b", r"\brecommand(?:e|ons|ation) d'achat\b", r"\b100 ?% sûr"]
FORBIDDEN_RE = [re.compile(p, re.I) for p in FORBIDDEN]
CONSTANTS = {"1", "2", "3", "4", "5", "7", "8", "9", "14", "24", "30", "50", "70", "80", "200", "100", "1/5", "2/5", "3/5", "4/5", "5/5"}


# ── longueur pondérée (règles de comptage de X, twitter-text v3) ────────────
_W1 = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
URL_RE = re.compile(r"https?://\S+")


def x_length(text: str) -> int:
    n = 0
    for u in URL_RE.findall(text):
        n += 23
    text = URL_RE.sub("", text)
    for ch in text:
        cp = ord(ch)
        n += 1 if any(a <= cp <= b for a, b in _W1) else 2
    return n


def max_len(cfg: Dict[str, Any]) -> int:
    return 600 if cfg.get("x_premium") else 280


# ── faits ───────────────────────────────────────────────────────────────────
def _r(v, d=1):
    return None if v is None else round(float(v), d)


def _date_fr(iso: Optional[str]) -> Optional[str]:
    if not iso:
        return None
    from datetime import datetime
    from data_fetcher import fr_date
    d = fr_date(datetime.strptime(iso, "%Y-%m-%d"), with_weekday=True)
    return d[0].lower() + d[1:]


def titre_facts(x: Dict[str, Any]) -> Dict[str, Any]:
    rd = (x.get("canaux") or {}).get("reddit") or {}
    f = {"cashtag": cashtag(x["t"]), "nom": x["nom"], "industrie": x.get("ind"),
         "prix": _r(x.get("prix"), 2), "variation_jour_pct": _r(x.get("chg1d"), 1), "variation_1_mois_pct": _r(x.get("chg1m"), 1),
         "rsi": _r(x.get("rsi"), 0), "tendance": x.get("tendance"), "thermometre_buzz": f"{x['thermo']}/5",
         "vigilance": x.get("vigilance_fr"), "mentions_reddit_24h": rd.get("mentions", x.get("mentions")),
         "mentions_reddit_veille": rd.get("il_y_a_24h", x.get("il_y_a_24h")), "ce_qui_accelere": x.get("raisons") or None}
    conf = x.get("confluence")
    if conf and conf.get("achat") is not None:
        f["matrice_confluence"] = f"{conf['achat']} signaux d'achat et {conf['vente']} de vente sur 9 (verdict {conf['verdict']})"
    e = (x.get("canaux") or {}).get("ext") or {}
    f.update({"articles_24h_google_news": e.get("gnews_n24"), "discussions_hacker_news_7j": e.get("hn_n7"),
              "messages_bluesky_24h": e.get("bsky_n24"), "pct_messages_haussiers_stocktwits": e.get("stw_pct_haussier"),
              "ventes_a_decouvert_pct_volume": e.get("short_pct"), "ventes_a_decouvert_moyenne_10_seances_pct": e.get("short_moy_pct"),
              "tonalite_des_nouvelles": e.get("tonalite_nouvelles"), "resultats_prevus_le": _date_fr(e.get("resultats_le")),
              "depots_8k_7j": e.get("sec_8k_7j") or None, "contexte": x.get("contexte") or None})
    if x.get("precoce"):
        f["signal_precoce"] = x.get("precoce_type")
    if x.get("src") == "decouverte":
        f["nouveau_sur_le_radar"] = True
        f["capitalisation_millions_usd"] = x.get("cap_musd")
    return {k: v for k, v in f.items() if v is not None}


def marche_facts(m: Dict[str, Any]) -> Dict[str, Any]:
    f = {"meteo_du_nid": m.get("meteo_label"), "fear_greed": m.get("fg"), "fear_greed_libelle": m.get("fg_label"),
         "vix": _r(m.get("vix"), 1), "pct_titres_suivis_au_dessus_ma200": _r(m.get("pct_au_dessus_ma200"), 0),
         "fear_greed_crypto": m.get("fg_crypto"), "sp500_jour_pct": _r(m.get("sp500_1j"), 2),
         "nasdaq_jour_pct": _r(m.get("nasdaq_1j"), 2), "tsx_jour_pct": _r(m.get("tsx_1j"), 2)}
    return {k: v for k, v in f.items() if v is not None}


# ── plans ───────────────────────────────────────────────────────────────────
def _pick(cands: List[Dict[str, Any]], avoid: set) -> Optional[Dict[str, Any]]:
    for c in cands:
        if c["t"] not in avoid:
            return c
    return cands[0] if cands else None


def plan_daily(radar: Dict[str, Any], cfg: Dict[str, Any], recent: set) -> List[Dict[str, Any]]:
    tit = {x["t"]: x for x in radar["titres"]}
    slots = [{"id": 1, "type": "meteo", "image": "meteo", "facts": {
        **marche_facts(radar["marche"]),
        "cryptos_en_tendance_coingecko": [c["symbole"] for c in radar.get("crypto_tendance", [])      # pas de jetons obscurs
                                           if (c.get("rang_capitalisation") or 999) <= 100][:3] or None,
        "front_chaud": ({"secteur": radar["fronts"][0]["ind"], "titres": [cashtag(t) for t in radar["fronts"][0]["tickers"]]}
                        if radar["fronts"] else None)}}]
    chauds = [tit[t] for t in radar["resume"]["chauds"]]
    c = _pick(chauds, recent)
    if c:
        slots.append({"id": 2, "type": "chaud", "image": "fiche", "t": c["t"], "facts": titre_facts(c)})
    used = {s.get("t") for s in slots}
    precs = [tit[t] for t in radar["resume"]["idees"] + radar["resume"]["precoces"] if t not in used]
    decs = [d for d in radar["decouvertes"] if d["t"] not in used]
    vig = [tit[t] for t in radar["resume"]["vigilance"] if t not in used]
    third = None
    p = _pick(precs, recent)
    if p:
        third = {"type": "precoce", "image": "precoce", "t": p["t"], "facts": titre_facts(p)}
    elif decs:
        d = _pick(decs, recent)
        third = {"type": "decouverte", "image": "fiche_decouverte", "t": d["t"], "facts": titre_facts(d)}
    elif vig:
        v = _pick(vig, recent)
        third = {"type": "vigilance", "image": "buzz", "t": v["t"], "facts": titre_facts(v)}
    else:
        third = {"type": "buzz", "image": "buzz", "facts": {"titres": [titre_facts(x) for x in buzz_rows(radar)[:4]]}}
    third["id"] = len(slots) + 1
    slots.append(third)
    if len(slots) < int(cfg.get("publications_par_jour", 3)) and third["type"] != "buzz":       # jour calme : tour d'horizon
        top = [x for x in buzz_rows(radar) if x["t"] not in {q.get("t") for q in slots}][:4]
        if top:
            slots.append({"id": len(slots) + 1, "type": "buzz", "image": "buzz", "facts": {"titres": [titre_facts(x) for x in top]}})
    for s in slots:
        s["facts"] = {k: v for k, v in s["facts"].items() if v is not None}
    return slots[: int(cfg.get("publications_par_jour", 3))]


def plan_weekly(week: Dict[str, Any], radar: Dict[str, Any]) -> List[Dict[str, Any]]:
    tit = {x["t"]: x for x in radar["titres"]}
    slots = [{"id": 1, "type": "hebdo_intro", "image": "hebdo", "facts": {
        "semaine_du": week.get("du"), "au": week.get("au"), "jours_de_releves": week.get("jours"),
        "meteo_du_nid": radar["marche"].get("meteo_label"), "fear_greed": radar["marche"].get("fg"),
        "bilan_des_signaux_passes_disponible": bool(week["bilan_precoces"])}}]
    if week["plus_chauds"]:
        slots.append({"type": "hebdo_chauds", "image": None, "facts": {"titres": [
            {"cashtag": cashtag(c["t"]), "nom": c["nom"], "jours_chaud_sur_la_semaine": c["jours_chaud"],
             "thermometre_max": f"{c['thermo_max']}/5", **({"vigilance_aujourdhui": tit[c["t"]]["vigilance_fr"]} if c["t"] in tit else {})}
            for c in week["plus_chauds"][:3]]}})
    if week["precoces"]:
        p0 = tit.get(week["precoces"][0]["t"])
        slots.append({"type": "hebdo_precoces", "image": "precoce" if p0 else None, "t": p0["t"] if p0 else None, "facts": {"titres": [
            {"cashtag": cashtag(c["t"]), "nom": c["nom"], "jours_signal_precoce": c["jours_precoce"],
             **({"ce_qui_accelere": tit[c["t"]]["raisons"]} if c["t"] in tit and tit[c["t"]]["raisons"] else {})}
            for c in week["precoces"][:3]]}})
    if radar["fronts"]:
        slots.append({"type": "hebdo_fronts", "image": "buzz", "facts": {"fronts_chauds": [
            {"secteur": f["ind"], "titres_qui_accelerent": f["n"], "sur": f["sur"], "titres": [cashtag(t) for t in f["tickers"]]}
            for f in radar["fronts"]]}})
    if week["bilan_precoces"]:
        slots.append({"type": "hebdo_bilan", "image": None, "facts": {
            "bilan": [{"cashtag": cashtag(b["t"]), "signal_du": b["date"], "variation_depuis_pct": b["variation_pct"]}
                      for b in week["bilan_precoces"][:5]],
            "moyenne_pct": week["bilan_moyenne_pct"], "note": "bilan honnête : gagnants et perdants affichés"}})
    vig = set(radar["resume"]["vigilance"])
    suivre = [t for t in dict.fromkeys(radar["resume"]["idees"] + radar["resume"]["precoces"] + radar["resume"]["chauds"]) if t not in vig]
    slots.append({"type": "hebdo_fin", "image": None, "facts": {
        "a_surveiller": [cashtag(t) for t in suivre[:3]],
        "vigilance": [cashtag(t) for t in radar["resume"]["vigilance"][:3]]}})
    for i, s in enumerate(slots, 1):
        s["id"] = i
    return slots


# ── garde-fous ──────────────────────────────────────────────────────────────
NUM_RE = re.compile(r"(?<![\w$])[-+−]?\d+(?:[  ]\d{3})*(?:[.,]\d+)?")


def _norm_num(s: str) -> str:
    s = s.replace("−", "-").replace("+", "").replace(" ", "").replace(" ", "").replace(",", ".").lstrip("-")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def allowed_numbers(facts: Any, date_fr: str = "") -> set:
    out = set(CONSTANTS)

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, bool):
            return
        elif isinstance(o, (int, float)):
            v = abs(float(o))
            for d in (0, 1, 2):
                out.add(_norm_num(f"{round(v, d):.{d}f}"))
        elif isinstance(o, str):
            for m in NUM_RE.findall(o):
                out.add(_norm_num(m))
    walk(facts)
    for m in NUM_RE.findall(date_fr):
        out.add(_norm_num(m))
    return out


def check_post(text: str, facts: Any, cfg: Dict[str, Any], date_fr: str = "", reserve: int = 0) -> List[str]:
    errs = []
    lim = max_len(cfg) - reserve
    if x_length(text) > lim:
        errs.append(f"trop long ({x_length(text)} caractères pondérés, maximum {lim})")
    if not text.strip():
        errs.append("texte vide")
    allowed = allowed_numbers(facts, date_fr)
    clean = re.sub(r"\$[A-Z][A-Z0-9.]*|\bS&P 500\b", "", text)
    bad = sorted({m for m in NUM_RE.findall(clean) if _norm_num(m) not in allowed})
    if bad:
        errs.append("chiffres absents des faits : " + ", ".join(bad))
    tags = set(re.findall(r"\$[A-Z][A-Z0-9]*", text))
    known = set(re.findall(r"\$[A-Z][A-Z0-9]*", json.dumps(facts, ensure_ascii=False)))
    if tags - known:
        errs.append("cashtags inconnus : " + ", ".join(sorted(tags - known)))
    for rx in FORBIDDEN_RE:
        for m in rx.finditer(text):
            before = text[max(0, m.start() - 20):m.start()].lower()
            if re.search(r"\b(pas|aucune?|ni|sans|jamais)\s+(de\s+|d'|une?\s+)?$", before):
                continue                                   # « pas une garantie », « aucune promesse » : formulation prudente
            errs.append(f"expression interdite : « {m.group(0)} »")
            break
    if len(re.findall(r"#\w+", text)) > 1:
        errs.append("plus d'un mot-clic")
    return errs


def disclosure(text: str, facts: Any, cfg: Dict[str, Any]) -> str:
    held = [t for t in cfg.get("positions", []) if cashtag(t) in json.dumps(facts, ensure_ascii=False) and cashtag(t).split(" ")[0] in text]
    if not held:
        return ""
    return "\n\nDivulgation : l'équipe détient " + ", ".join(cashtag(t).split(" ")[0] for t in held) + "."


DISC_RESERVE = 50


# ── gabarits de repli (déterministes) ───────────────────────────────────────
def _v(variants: List[str], key: str) -> str:
    return variants[zlib.crc32(key.encode()) % len(variants)]


def _p(v):
    return ("+" if v > 0 else "") + f"{v:.1f}".replace(".", ",") + " %"


def template(slot: Dict[str, Any], cfg: Dict[str, Any], key: str) -> str:
    f, t, sig = slot["facts"], slot["type"], cfg.get("signature", "")
    if t == "meteo":
        s = f"Météo du nid ce soir : {f.get('meteo_du_nid', 'indisponible').lower()}"
        if "fear_greed" in f:
            s += f" (Fear & Greed à {f['fear_greed']})"
        s += "."
        if "vix" in f:
            s += f" VIX à {str(f['vix']).replace('.', ',')}" + (", les pinsons restent zen." if f["vix"] < 15 else
                                                                  ", le nid est nerveux." if f["vix"] > 25 else ".")
        fc = f.get("front_chaud")
        if fc:
            s += f" Front chaud sur {fc['secteur'].lower()} : {', '.join(fc['titres'][:3])}."
        return s
    if t == "chaud":
        s = _v(["Ça gazouille fort sur {c} : thermomètre du buzz à {th}.", "{c} fait jaser le nid : thermomètre du buzz à {th}."], key)
        s = s.format(c=f["cashtag"], th=f.get("thermometre_buzz", "N/D"))
        if "mentions_reddit_24h" in f:
            s += f" {f['mentions_reddit_24h']} mentions Reddit en 24 h."
        if "rsi" in f:
            s += f" Avant de sauter du nid : RSI à {int(f['rsi'])}" + (", zone de surchauffe." if f["rsi"] >= 70 else ".")
        if f.get("vigilance", "Calme") != "Calme":
            s += f" {f['vigilance']}."
        if f.get("resultats_prevus_le"):
            s += f" Résultats attendus {f['resultats_prevus_le']} : turbulences possibles."
        return s + " " + sig
    if t == "precoce":
        acc = " et ".join((f.get("ce_qui_accelere") or [])[:2])
        s = f"Signal précoce sur {f['cashtag']} : {acc}, alors que Reddit en parle encore peu. "
        s += "Un signal d'attention, pas une garantie de hausse. On garde un œil (et un bec) dessus."
        return s
    if t == "decouverte":
        s = f"Nouveau sur le radar : {f['cashtag']} ({f['nom']})"
        if "mentions_reddit_24h" in f:
            s += f", {f['mentions_reddit_24h']} mentions Reddit en 24 h"
        s += "."
        if "rsi" in f:
            s += f" RSI à {int(f['rsi'])}, {f.get('tendance', 'tendance N/D')}."
        return s + " On le picosse avant d'en dire plus. " + sig
    if t == "vigilance":
        return (f"{f.get('vigilance', 'Vigilance')} sur {f['cashtag']} : thermomètre du buzz à {f['thermometre_buzz']}"
                + (f" et RSI à {int(f['rsi'])}" if "rsi" in f else "") + ". Quand tout le monde vole vers le même nid, gare à la grêle.")
    if t == "buzz":
        tags = ", ".join(x["cashtag"] for x in f.get("titres", [])[:4])
        return f"Ce qui gazouille ce soir : {tags}. La carte du buzz est juste en dessous. " + sig
    if t == "hebdo_intro":
        fin = " et le bilan de nos signaux passés" if f.get("bilan_des_signaux_passes_disponible") else ""
        return f"Le radar de la semaine du Pinson est arrivé : ce qui a chauffé, ce qui commence à gazouiller{fin}. Un fil ⬇️"
    if t == "hebdo_chauds":
        return "Les plus chauds de la semaine : " + ", ".join(f"{x['cashtag']} ({x['jours_chaud_sur_la_semaine']} j)" for x in f["titres"]) + "."
    if t == "hebdo_precoces":
        return ("Signaux précoces de la semaine : " + ", ".join(x["cashtag"] for x in f["titres"])
                + ". L'attention monte avant la foule. Ce n'est pas une garantie de hausse.")
    if t == "hebdo_fronts":
        fr = f["fronts_chauds"][0]
        return f"Front chaud : {fr['secteur'].lower()}, {fr['titres_qui_accelerent']} titres sur {fr['sur']} accélèrent ({', '.join(fr['titres'][:3])})."
    if t == "hebdo_bilan":
        parts = ", ".join(f"{b['cashtag']} {_p(b['variation_depuis_pct'])}" for b in f["bilan"][:4])
        return f"Bilan honnête de nos signaux précoces passés : {parts}. Les bons comme les moins bons, on montre tout."
    if t == "hebdo_fin":
        s = "Cette semaine, on garde un œil sur " + (", ".join(f["a_surveiller"]) or "le marché") + "."
        if f.get("vigilance"):
            s += " Vigilance sur " + ", ".join(f["vigilance"]) + "."
        return s + " Prévisions, pas promesses."
    return ""


# ── Claude ─────────────────────────────────────────────────────────────────
def _appel_claude(key: str, modele: str, consigne: str) -> str:
    """Un appel à l'API Claude; renvoie le JSON {"posts": [{"id", "texte"}]} (format imposé par le schéma)."""
    import anthropic
    r = anthropic.Anthropic(api_key=key, timeout=180).messages.create(
        model=modele, max_tokens=16000, system=PERSONA,          # la réflexion du modèle compte dans max_tokens
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": consigne}])
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"réponse incomplète ({r.stop_reason})")
    return "".join(b.text for b in r.content if b.type == "text")


def _ask_claude(slots: List[Dict[str, Any]], cfg: Dict[str, Any], date_fr: str, feedback: Optional[Dict[int, List[str]]] = None,
                thread: bool = False) -> Dict[int, str]:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return {}
    lim = max_len(cfg) - DISC_RESERVE
    briefs = []
    for s in slots:
        b = {"id": s["id"], "type": s["type"], "faits": s["facts"]}
        if feedback and s["id"] in feedback:
            b["corrections_demandees"] = feedback[s["id"]]
        briefs.append(b)
    consigne = (f"Date : {date_fr}. Rédige une publication X par élément ci-dessous, en français, dans la voix de Pinpin. "
                f"Longueur maximale : {lim} caractères. "
                + ("Ces publications forment UN FIL dans l'ordre : la première accroche, la dernière conclut avec la signature. "
                   if thread else "Ce sont des publications indépendantes de la journée; mets la signature sur une seule d'entre elles. ")
                + "Types : meteo = humeur du marché; chaud = titre qui gazouille fort; precoce = signal précoce; decouverte = nouveau titre "
                  "sur le radar (pas suivi d'habitude, souligne la prudence); vigilance = surchauffe; buzz = tour d'horizon. "
                  "Si un élément a des corrections_demandees, corrige exactement ces problèmes.\n\n"
                + json.dumps(briefs, ensure_ascii=False, indent=1))
    try:
        txt = _appel_claude(key, os.environ.get("PINSON_MODEL") or cfg.get("modele", "claude-sonnet-5-5"), consigne)
        return {int(p["id"]): str(p["texte"]).strip() for p in json.loads(txt)["posts"]}
    except Exception as e:                                       # noqa: BLE001
        print(f"[WARN] Pinson : rédaction Claude indisponible ({e}) — gabarits utilisés")
        return {}


def write_posts(slots: List[Dict[str, Any]], cfg: Dict[str, Any], date_fr: str, thread: bool = False) -> List[Dict[str, Any]]:
    texts = _ask_claude(slots, cfg, date_fr, thread=thread)
    source = {s["id"]: "claude" for s in slots if s["id"] in texts}
    errs = {s["id"]: check_post(texts[s["id"]], s["facts"], cfg, date_fr, DISC_RESERVE) for s in slots if s["id"] in texts}
    retry = {k: v for k, v in errs.items() if v}
    if retry:
        again = _ask_claude([s for s in slots if s["id"] in retry], cfg, date_fr, feedback=retry, thread=thread)
        for k, t in again.items():
            if not check_post(t, next(s for s in slots if s["id"] == k)["facts"], cfg, date_fr, DISC_RESERVE):
                texts[k], errs[k] = t, []
    out = []
    for s in slots:
        txt, src, notes = texts.get(s["id"]), source.get(s["id"], "gabarit"), []
        if txt is None or errs.get(s["id"]):
            if txt is not None:
                notes = errs[s["id"]]
            txt, src = template(s, cfg, f"{date_fr}-{s['id']}"), "gabarit"
        txt += disclosure(txt, s["facts"], cfg)
        final_errs = check_post(txt, s["facts"], cfg, date_fr)
        out.append({"id": s["id"], "type": s["type"], "texte": txt, "source": src, "ticker": s.get("t"),
                    "image": s.get("image"), "faits": s["facts"], "garde_fous": final_errs, "refus_ia": notes})
    return out
