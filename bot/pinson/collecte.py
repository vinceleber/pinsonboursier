"""
collecte.py — Radar social du site public : interroge les sources, calcule le radar, écrit docs/data/radar.json.

Le rendu HTML (bot/web/build.py) lit ensuite ce fichier et ceux de la plate-forme : il ne fait aucun appel réseau.
"""
import json
from pathlib import Path
from typing import Any, Dict, List

from .config import PINSON_DIR, load_config
from . import radar as R


def choisir_titres(r0: Dict[str, Any], n: int = 25) -> List[Dict[str, str]]:
    """Titres examinés en profondeur : découvertes, puis ce qui chauffe ou accélère, puis les meilleures notes."""
    rangs = sorted(r0["titres"], key=lambda x: (-(x["chaud"] or bool(x["accel"])), -x["thermo"], -len(x["accel"]), -x["note"]))
    vus, out = set(), []
    for x in r0["decouvertes"] + rangs:
        if x["t"] not in vus and len(out) < n:
            vus.add(x["t"])
            out.append({"t": x["t"], "nom": x["nom"]})
    return out


def run_collecte(data: Dict[str, Any], content: Dict[str, Any], site_dir: Path) -> Path:
    from . import sources as S
    cfg = load_config()
    demo = bool(data.get("demo"))
    ddir = Path(site_dir) / "data"
    hist_dir = (Path(site_dir) / "historique") if demo else PINSON_DIR / "historique"
    hist = R.load_history(hist_dir, days=45)

    tickers = [c["t"] for c in (R.read_reg(ddir / "universe.js") or {}).get("companies", [])]
    gl = S.fake_global(tickers) if demo else S.fetch_global()
    r0 = R.run_radar(data, content, site_dir, cfg, extra={"global": gl}, hist=hist)
    focus = choisir_titres(r0, int(cfg.get("titres_examines", 25)))
    connus = {t: "" for t, d in r0["_details"].items() if d.get("wiki")}
    fo = S.fake_focus(focus) if demo else S.fetch_focus(focus, connus)
    meta = R.read_reg(ddir / "meta.js") or {}
    extra = {"global": gl, "focus": fo, "status": (meta.get("status") or []) + S.status(gl, fo)}
    radar = R.run_radar(data, content, site_dir, cfg, extra=extra, hist=hist, decs=r0["decouvertes"])
    R.save_radar(radar, hist_dir)

    ape = (data.get("social") or {}).get("ape") or {}
    st = (data.get("social") or {}).get("stocktwits") or {}
    pub = {k: v for k, v in radar.items() if not k.startswith("_")}
    pub["decouvertes"] = []
    for d in radar["decouvertes"]:
        x = {k: v for k, v in d.items() if not k.startswith("_")}
        close = d.get("_close")
        if close is not None:
            x["spark"] = [round(float(v), 2) for v in close.iloc[-60:]]
            x["spark_dates"] = [d.strftime("%Y-%m-%d") for d in close.index[-60:]]
        pub["decouvertes"].append(x)
    pub["genere"] = data["generated_at"].isoformat(timespec="minutes")
    pub["reddit_top"] = (ape.get("stocks") or [])[:15]
    pub["stocktwits_top"] = [{k: r.get(k) for k in ("rank", "symbol", "title", "watchlist")} for r in (st.get("rows") or [])[:15]]
    p = ddir / "radar.json"
    p.write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  [OK] Radar social : {len(pub['titres'])} titres suivis, {len(pub['decouvertes'])} découvertes, "
          f"{sum(1 for s in pub['sources'] if s['ok'])}/{len(pub['sources'])} sources")
    return p
