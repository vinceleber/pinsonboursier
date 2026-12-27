"""
pinson_main.py — Agent Le Pinson Boursier : radar → brouillons (texte + images) → issue GitHub → publication sur X.

Usage :
  python bot/pinson_main.py quotidien                       → brouillons du jour, à partir de docs/data (après main.py)
  python bot/pinson_main.py hebdo [--si-absent]             → fil « Radar de la semaine » (dimanche)
  python bot/pinson_main.py issue <dossier-de-brouillons>   → ouvre l'issue d'approbation (GitHub Actions)
  python bot/pinson_main.py publier                         → exécute un commentaire /publier, /modifier ou /annuler
                                                              (variables ISSUE_NUMBER, COMMENT_BODY)
  python bot/pinson_main.py demo                            → essai complet hors-ligne (données synthétiques)

Variables : ANTHROPIC_API_KEY (rédaction; sans elle, gabarits), PINSON_MODEL (facultatif),
            X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_SECRET (publication), GITHUB_TOKEN, GITHUB_REPOSITORY.
"""
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pandas as pd                                               # noqa: E402

from pinson.config import PINSON_DIR, REPO_DIR, load_config      # noqa: E402
from pinson import radar as R                                     # noqa: E402
from pinson import visuals as V                                   # noqa: E402
from pinson import writer as Wr                                   # noqa: E402

KEEP_DRAFTS = 60
MARK = "<!-- pinson:{} -->"


def _root(demo: bool) -> Path:
    if demo:
        return Path(os.environ.get("OUTPUT_DIR", "/tmp/reports")) / "pinson_demo"
    return PINSON_DIR


def _log_path(root: Path) -> Path:
    return root / "publies.jsonl"


def read_log(root: Path) -> List[Dict[str, Any]]:
    p = _log_path(root)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def recent_tickers(root: Path, days: int = 3) -> set:
    lim = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    return {e["ticker"] for e in read_log(root) if e.get("ticker") and e.get("date", "") >= lim}


# ── images ──────────────────────────────────────────────────────────────────
def render_images(posts: List[Dict[str, Any]], radar: Dict[str, Any], details: Dict[str, Any], out: Path, handle: str,
                  week: Optional[Dict[str, Any]] = None) -> None:
    tit = {x["t"]: x for x in radar["titres"]}
    decs = {d["t"]: d for d in radar.get("decouvertes", [])}
    for p in posts:
        kind, t = p.get("image"), p.get("ticker")
        try:
            if kind == "meteo":
                f = V.meteo(radar, out / "meteo.png", handle)
            elif kind == "buzz":
                f = V.buzz_map(radar, out / "buzz.png", handle)
            elif kind == "fiche" and t in tit:
                f = V.fiche(tit[t], details.get(t), out / f"fiche_{t}.png", handle, radar["date_fr"], radar["demo"])
            elif kind == "precoce" and t in tit:
                f = V.precoce(tit[t], details.get(t), out / f"precoce_{t}.png", handle, radar["date_fr"], radar["demo"])
            elif kind == "fiche_decouverte" and t in decs and decs[t].get("_close") is not None:
                f = V.fiche(decs[t], None, out / f"decouverte_{t}.png", handle, radar["date_fr"], radar["demo"],
                            close=decs[t]["_close"], kicker="nouveau sur le radar")
            elif kind == "hebdo" and week is not None:
                f = V.hebdo(week, radar, out / "hebdo.png", handle)
            else:
                f = None
            p["image"] = f.name if f else None
        except Exception as e:                                   # noqa: BLE001
            print(f"[WARN] Pinson : image {kind} non générée ({e})")
            p["image"] = None


def _finish(posts, radar, kind, out: Path, cfg, thread: bool) -> Path:
    drafts = {"date": radar["date"], "date_fr": radar["date_fr"], "kind": kind, "demo": radar["demo"], "poignee": cfg["poignee"],
              "fil": thread, "posts": posts, "sources": radar.get("sources", [])}
    (out / "brouillons.json").write_text(json.dumps(drafts, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "apercu.md").write_text(issue_body(drafts, None), encoding="utf-8")
    parent = out.parent
    dirs = sorted([d for d in parent.iterdir() if d.is_dir()])
    for old in dirs[:-KEEP_DRAFTS]:
        shutil.rmtree(old, ignore_errors=True)
    print(f"  [OK] Pinson : {len(posts)} brouillon(s) → {out}")
    return out


def load_site(site_dir: Path):
    """Radar du jour et détails par titre, tels que la collecte (pinson/collecte.py) les a enregistrés. Aucun appel réseau."""
    ddir = Path(site_dir) / "data"
    radar = json.loads((ddir / "radar.json").read_text(encoding="utf-8"))
    details = {x["t"]: d for x in radar["titres"] if (d := R.read_reg(ddir / "t" / f"{x['t']}.js"))}
    for d in radar["decouvertes"]:
        if d.get("spark"):
            idx = pd.to_datetime(d["spark_dates"]) if d.get("spark_dates") else pd.bdate_range(end=radar["date"], periods=len(d["spark"]))
            d["_close"] = pd.Series(d["spark"], index=idx)
    return radar, details


def run_daily(site_dir: Path, demo: bool = False) -> Path:
    cfg = load_config()
    root = _root(demo)
    radar, details = load_site(site_dir)
    slots = Wr.plan_daily(radar, cfg, recent_tickers(root))
    posts = Wr.write_posts(slots, cfg, radar["date_fr"])
    out = root / "brouillons" / f"{radar['date']}_quotidien"
    out.mkdir(parents=True, exist_ok=True)
    render_images(posts, radar, details, out, cfg["poignee"])
    return _finish(posts, radar, "quotidien", out, cfg, thread=False)


def hebdo_deja_fait(root: Path, jours: int = 4) -> bool:
    lim = (datetime.now() - timedelta(days=jours)).strftime("%Y-%m-%d")
    return any(d.name[:10] >= lim for d in (root / "brouillons").glob("*_hebdo"))


def run_weekly(site_dir: Path, demo: bool) -> Optional[Path]:
    from build_site import read_reg
    cfg = load_config()
    root = _root(demo)
    hist = R.load_history(root / "historique", days=35)
    if not hist:
        print("[WARN] Pinson : aucun historique du radar — fil de la semaine non produit")
        return None
    radar = hist[-1]
    details = {}
    for x in radar["titres"]:
        d = read_reg(Path(site_dir) / "data" / "t" / f"{x['t']}.js")
        if d:
            details[x["t"]] = d
    week = R.weekly_summary(hist, radar)
    from data_fetcher import fr_date
    now = datetime.now()
    du = datetime.strptime(week["du"] or radar["date"], "%Y-%m-%d")
    au = datetime.strptime(week["au"], "%Y-%m-%d")
    radar = dict(radar, date=now.strftime("%Y-%m-%d"), date_fr=f"semaine du {fr_date(du)} au {fr_date(au)}")
    slots = Wr.plan_weekly(week, radar)
    posts = Wr.write_posts(slots, cfg, radar["date_fr"], thread=True)
    out = root / "brouillons" / f"{radar['date']}_hebdo"
    out.mkdir(parents=True, exist_ok=True)
    render_images(posts, radar, details, out, cfg["poignee"], week=week)
    return _finish(posts, radar, "hebdo", out, cfg, thread=True)


# ── issue d'approbation ─────────────────────────────────────────────────────
def issue_body(drafts: Dict[str, Any], rel_dir: Optional[str]) -> str:
    from pinson import github as G
    kind = "Fil de la semaine" if drafts["fil"] else "Publications du jour"
    lines = [MARK.format(f"{rel_dir or ''}"),
             f"## {kind} — {drafts['date_fr']}" + ("  ·  **DÉMO (données synthétiques)**" if drafts["demo"] else ""), "",
             "**Pour publier, réponds par un commentaire :**",
             "- `/publier tout` · `/publier 1 3` (numéros des brouillons)" + (" — le fil est publié dans l'ordre" if drafts["fil"] else ""),
             "- `/modifier 2` puis, à la ligne suivante, le texte corrigé (publié tel quel, avec l'image du brouillon)",
             "- `/annuler` pour fermer sans publier", "",
             "Rien n'est publié sans ton commentaire. Les chiffres viennent des collectes du jour; vérifie-les d'un coup d'œil.", ""]
    srcs = drafts.get("sources") or []
    if srcs:
        lines += ["<details><summary>Sources du jour : " + f"{sum(1 for x in srcs if x['ok'])} sur {len(srcs)} ont répondu</summary>", ""]
        lines += [f"- {'✅' if x['ok'] else '—'} {x['n']}" + (f" ({x['note']})" if x.get("note") and not x["ok"] else "") for x in srcs]
        lines += ["", "</details>", ""]
    for p in drafts["posts"]:
        n = Wr.x_length(p["texte"])
        lines += ["---", f"### {p['id']} · {p['type'].replace('_', ' ')}" + (f" · {V.cashtag(p['ticker'])}" if p.get("ticker") else "")
                  + f"  —  {n} caractères · rédaction : {p['source']}", ""]
        lines += ["> " + l if l else ">" for l in p["texte"].split("\n")]
        lines.append("")
        if p.get("garde_fous"):
            lines.append("⚠️ **Garde-fous :** " + "; ".join(p["garde_fous"]))
        if p.get("refus_ia"):
            lines.append("ℹ️ Texte de l'IA refusé (" + "; ".join(p["refus_ia"]) + ") : gabarit utilisé.")
        if p.get("image"):
            src = G.raw_url(f"{rel_dir}/{p['image']}") if rel_dir else p["image"]
            lines.append(f"![{p['image']}]({src})")
        lines.append("")
    return "\n".join(lines)


def open_issue(draft_dir: Path) -> None:
    from pinson import github as G
    drafts = json.loads((draft_dir / "brouillons.json").read_text(encoding="utf-8"))
    rel = draft_dir.resolve().relative_to(REPO_DIR).as_posix()
    deja = G.find_issue(MARK.format(rel))
    if deja:
        print(f"  Issue déjà ouverte pour ce dossier : {deja.get('html_url')}")
        return
    title = ("Radar de la semaine" if drafts["fil"] else "Brouillons du jour") + f" — {drafts['date_fr']}"
    iss = G.create_issue(title, issue_body(drafts, rel), [G.LABEL])
    print(f"  [OK] Issue d'approbation : {iss.get('html_url')}")


# ── publication (commentaire d'approbation) ─────────────────────────────────
def parse_command(body: str) -> Optional[Dict[str, Any]]:
    body = (body or "").strip()
    m = re.match(r"^/publier\s+(tout|[\d ,]+)\s*$", body.split("\n")[0], re.I)
    if m:
        ids = None if m.group(1).lower() == "tout" else [int(x) for x in re.findall(r"\d+", m.group(1))]
        return {"cmd": "publier", "ids": ids}
    m = re.match(r"^/modifier\s+(\d+)\s*\n(.+)$", body, re.I | re.S)
    if m:
        return {"cmd": "modifier", "ids": [int(m.group(1))], "texte": m.group(2).strip()}
    if re.match(r"^/annuler\b", body, re.I):
        return {"cmd": "annuler"}
    return None


def publish_from_comment(issue_number: int, body: str) -> int:
    from pinson import github as G
    from pinson.xclient import XClient
    cmd = parse_command(body)
    if not cmd:
        print("Commentaire sans commande : rien à faire.")
        return 0
    if cmd["cmd"] == "annuler":
        G.comment(issue_number, "Fermé sans publication. Le nid reste calme. 🐦")
        G.close(issue_number)
        return 0
    issue = G.get_issue(issue_number)
    m = re.search(r"<!-- pinson:([^ ]+) -->", issue.get("body") or "")
    if not m:
        G.comment(issue_number, "Je ne trouve pas le dossier des brouillons dans cette issue.")
        return 1
    ddir = REPO_DIR / m.group(1)
    drafts = json.loads((ddir / "brouillons.json").read_text(encoding="utf-8"))
    cfg = load_config()
    log = read_log(PINSON_DIR)
    done = {e["id"]: e for e in log if e.get("dossier") == m.group(1)}
    posts = {p["id"]: p for p in drafts["posts"]}
    ids = cmd["ids"] or sorted(posts)
    unknown = [i for i in ids if i not in posts]
    if unknown:
        G.comment(issue_number, f"Brouillon(s) inconnu(s) : {', '.join(map(str, unknown))}.")
        return 1
    if cmd["cmd"] == "modifier":
        txt = cmd["texte"]
        errs = [e for e in Wr.check_post(txt, posts[ids[0]]["faits"], cfg) if not e.startswith(("chiffres", "cashtags"))]
        if errs:
            G.comment(issue_number, "Texte non publié : " + "; ".join(errs) + ".")
            return 1
        posts[ids[0]] = dict(posts[ids[0]], texte=txt, source="modifié")
    client = XClient.from_env()
    if client is None:
        G.comment(issue_number, "La publication automatique n'est pas configurée (secrets X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, "
                                "X_ACCESS_SECRET). Copie le texte ci-dessus et enregistre l'image pour publier à la main.")
        return 1
    handle = cfg["poignee"].lstrip("@")
    results, prev = [], None
    if drafts["fil"]:
        prev = next((done[i]["tweet_id"] for i in sorted(done, reverse=True) if i < min(ids)), None)
    for i in ids:
        if i in done:
            results.append(f"{i} : déjà publié → https://x.com/{handle}/status/{done[i]['tweet_id']}")
            prev = done[i]["tweet_id"]
            continue
        p = posts[i]
        try:
            mid = client.upload_image(ddir / p["image"]) if p.get("image") and (ddir / p["image"]).exists() else None
            res = client.post(p["texte"], media_id=mid, reply_to=prev if drafts["fil"] else None)
            entry = {"date": drafts["date"], "dossier": m.group(1), "id": i, "type": p["type"], "ticker": p.get("ticker"),
                     "tweet_id": res["id"], "source": p["source"], "publie_le": datetime.now().isoformat(timespec="seconds")}
            with _log_path(PINSON_DIR).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            done[i] = entry
            prev = res["id"]
            results.append(f"{i} : publié → https://x.com/{handle}/status/{res['id']}")
        except Exception as e:                                   # noqa: BLE001
            results.append(f"{i} : ÉCHEC — {e}")
            if drafts["fil"]:
                results.append("Fil interrompu pour garder l'ordre; corrige puis relance `/publier` avec les numéros restants.")
                break
    G.comment(issue_number, "\n".join(["**Résultat**", ""] + [f"- {r}" for r in results]))
    if all(i in done for i in posts):
        G.close(issue_number)
    return 0 if all("ÉCHEC" not in r for r in results) else 1


# ── essai hors-ligne ────────────────────────────────────────────────────────
def demo() -> int:
    import data_fetcher as df
    from build_site import build_site
    from pinson.collecte import run_collecte
    content = json.loads((HERE / "content.json").read_text(encoding="utf-8"))
    out_dir = Path(os.environ.get("OUTPUT_DIR", "/tmp/reports"))
    data = df.fake_all(content)
    site = out_dir / "site_demo"
    build_site(data, content, site, static_src=HERE.parent / "docs")
    run_collecte(data, content, site)
    shutil.copytree(site / "historique", _root(True) / "historique", dirs_exist_ok=True)
    d = run_daily(site, demo=True)
    w = run_weekly(site, demo=True)
    print(f"Aperçus : {d / 'apercu.md'}" + (f" et {w / 'apercu.md'}" if w else ""))
    return 0


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 0
    if args[0] == "demo":
        return demo()
    if args[0] in ("quotidien", "hebdo"):
        if args[0] == "quotidien":
            d = run_daily(REPO_DIR / "docs")
        elif "--si-absent" in args and hebdo_deja_fait(PINSON_DIR):
            print("Fil de la semaine déjà rédigé : rien à faire.")
            d = None
        else:
            d = run_weekly(REPO_DIR / "docs", demo=False)
        if d and os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
                fh.write(f"dossier={d}\n")
        return 0
    if args[0] == "issue":
        open_issue(Path(args[1]))
        return 0
    if args[0] == "publier":
        return publish_from_comment(int(os.environ["ISSUE_NUMBER"]), os.environ.get("COMMENT_BODY", ""))
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
