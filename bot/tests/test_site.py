"""Vérifications hors-ligne du site : python bot/tests/test_site.py [dossier _site construit avec --local]"""
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

BOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT))
from horaire import TZ, a_faire          # noqa: E402


def test_horaire():
    q = lambda s: datetime.fromisoformat(s).replace(tzinfo=TZ)       # noqa: E731
    cas = [("2026-12-23T20:16", "2026-12-22T21:00", True),    # lancé avec 3 h de retard : on travaille quand même
           ("2026-12-23T22:00", "2026-12-23T20:20", False),   # déjà fait ce soir
           ("2026-12-24T04:30", "2026-12-23T20:20", False),
           ("2026-12-24T01:30", "2026-12-22T20:20", True),    # retard au-delà de minuit
           ("2026-12-23T16:20", "2026-12-22T20:00", False),   # bourse pas encore fermée
           ("2026-12-27T10:00", "2026-12-25T18:00", False),   # fin de semaine
           ("2026-12-23T18:00", "2026-12-23T12:00", True)]    # essai manuel à midi : la clôture reste à faire
    for maintenant, genere, attendu in cas:
        assert a_faire(q(maintenant), q(genere)) is attendu, (maintenant, genere)
    assert a_faire(q("2026-12-23T18:00"), None)


def test_liens(site: Path):
    pages = list(site.rglob("*.html"))
    n = 0
    for p in pages:
        html = p.read_text(encoding="utf-8")
        assert "Undefined" not in html and ">None<" not in html, p
        if p.name == "404.html":
            continue
        for u in re.findall(r'(?:href|src|data-src)="([^"]+)"', html):
            if u.startswith(("http", "#", "data:")):
                continue
            chemin, _, ancre = unquote(u.split("?")[0]).partition("#")
            cible = (p.parent / chemin).resolve()
            assert cible.is_file(), f"{p.relative_to(site)} → {u}"
            if ancre:
                assert f'id="{ancre}"' in cible.read_text(encoding="utf-8"), f"ancre absente : {u}"
            n += 1
    fr, en = len(list((site / "fr").rglob("*.html"))), len(list((site / "en").rglob("*.html")))
    assert fr == en, (fr, en)
    print(f"  {len(pages)} pages, {n} liens internes valides, {fr} pages par langue")


if __name__ == "__main__":
    test_horaire()
    if len(sys.argv) > 1:
        test_liens(Path(sys.argv[1]))
    print("[OK] vérifications du site")
