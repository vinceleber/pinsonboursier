"""github.py — Brouillons dans une issue GitHub; l'approbation se fait par commentaire (application GitHub mobile ou web)."""
import os
from typing import Any, Dict, List, Optional

import requests

API = "https://api.github.com"
LABEL = "pinson-brouillons"


def _h() -> Dict[str, str]:
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if not tok:
        raise RuntimeError("GITHUB_TOKEN absent")
    return {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}


def repo() -> str:
    r = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not r:
        raise RuntimeError("GITHUB_REPOSITORY absent")
    return r


def raw_url(path: str, ref: Optional[str] = None) -> str:
    """Lien d'image qui s'affiche dans une issue, y compris dans un dépôt privé (pour les personnes qui y ont accès)."""
    ref = ref or os.environ.get("GITHUB_REF_NAME", "main")
    return f"https://github.com/{repo()}/blob/{ref}/{path}?raw=true"


def create_issue(title: str, body: str, labels: List[str]) -> Dict[str, Any]:
    r = requests.post(f"{API}/repos/{repo()}/issues", headers=_h(), timeout=30, json={"title": title, "body": body, "labels": labels})
    r.raise_for_status()
    return r.json()


def find_issue(marque: str) -> Optional[Dict[str, Any]]:
    """Issue de brouillons déjà ouverte (ou fermée) pour ce dossier : évite les doublons quand un robot est relancé."""
    r = requests.get(f"{API}/repos/{repo()}/issues", headers=_h(), timeout=30, params={"labels": LABEL, "state": "all", "per_page": 50})
    r.raise_for_status()
    return next((i for i in r.json() if marque in (i.get("body") or "")), None)


def get_issue(number: int) -> Dict[str, Any]:
    r = requests.get(f"{API}/repos/{repo()}/issues/{number}", headers=_h(), timeout=30)
    r.raise_for_status()
    return r.json()


def comment(number: int, body: str) -> None:
    r = requests.post(f"{API}/repos/{repo()}/issues/{number}/comments", headers=_h(), timeout=30, json={"body": body})
    r.raise_for_status()


def close(number: int) -> None:
    requests.patch(f"{API}/repos/{repo()}/issues/{number}", headers=_h(), timeout=30, json={"state": "closed"}).raise_for_status()
