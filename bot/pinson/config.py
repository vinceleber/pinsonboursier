"""Réglages et chemins de l'agent Le Pinson Boursier."""
import json
from pathlib import Path
from typing import Any, Dict

BOT_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BOT_DIR.parent
PINSON_DIR = REPO_DIR / "pinson"              # brouillons, historique du radar, journal des publications (dépôt privé)

DEFAULTS: Dict[str, Any] = {
    "poignee": "@PinsonBoursier",
    "x_premium": False,
    "signature": "Pas un conseil, juste un gazouillis.",
    "bio_divulgation": "Contenu éducatif. L'équipe peut détenir des titres mentionnés.",
    "positions": [],
    "exclure": [],
    "publications_par_jour": 3,
    "modele": "claude-sonnet-5-5",
    "decouverte": {"actif": True, "max_candidats": 12, "max_retenus": 6, "capitalisation_min_musd": 500,
                   "prix_min": 3, "exclure_fonds": []},
}

# Charte (mêmes couleurs que le rapport et le site) — palette des graphiques validée (daltonisme, contraste)
BRAND = {
    "navy": "#0B2545", "ink": "#0B2545", "ink2": "#33475F", "muted": "#5A6B80", "grid": "#E3E8EF",
    "bg": "#FFFFFF", "panel": "#F4F7FB", "sky": "#EAF2FB",
    "blue": "#2B6CB0", "green": "#0E9F6E", "orange": "#C2410C",
    "green_text": "#047857",
    # niveaux de vigilance (toujours accompagnés d'un libellé)
    "calme": "#0E9F6E", "jaune": "#CA8A04", "vorange": "#C2410C", "rouge": "#B91C1C",
}


def load_config() -> Dict[str, Any]:
    cfg = json.loads(json.dumps(DEFAULTS))
    p = REPO_DIR / "pinson.json"
    if p.exists():
        user = json.loads(p.read_text(encoding="utf-8"))
        for k, v in user.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    cfg["positions"] = [str(t).upper() for t in cfg.get("positions", [])]
    cfg["exclure"] = [str(t).upper() for t in cfg.get("exclure", [])]
    return cfg
