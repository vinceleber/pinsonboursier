"""
horaire.py — Décide si une exécution planifiée doit travailler.

GitHub lance les tâches planifiées avec un retard qui atteint souvent plusieurs heures : exiger « 17 h pile » faisait
sauter toutes les exécutions. On compare plutôt la dernière mise à jour des données à la dernière clôture des bourses
(16 h, plus 45 minutes de marge) : si une clôture n'est pas encore couverte, on travaille; sinon, on passe.
Usage : python bot/horaire.py   → écrit « run=true » ou « run=false »
"""
import json
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Toronto")
PRET = time(16, 45)
RADAR = Path(__file__).resolve().parent.parent / "docs" / "data" / "radar.json"


def derniere_cloture(maintenant: datetime) -> datetime:
    j = maintenant.astimezone(TZ)
    d = j.date() if j.time() >= PRET else j.date() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return datetime.combine(d, PRET, TZ)


def a_faire(maintenant: datetime, genere: Optional[datetime]) -> bool:
    return genere is None or genere < derniere_cloture(maintenant)


if __name__ == "__main__":
    try:
        genere = datetime.fromisoformat(json.loads(RADAR.read_text(encoding="utf-8"))["genere"])
    except Exception:                                            # noqa: BLE001 — aucune donnée encore : on travaille
        genere = None
    print("run=" + ("true" if a_faire(datetime.now(TZ), genere) else "false"))
