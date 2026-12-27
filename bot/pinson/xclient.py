"""
xclient.py — Publication sur X (API v2, OAuth 1.0a « contexte utilisateur »), sans dépendance externe.

Secrets requis (dépôt → Settings → Secrets and variables → Actions) :
  X_API_KEY, X_API_SECRET           : clés de l'application (Developer Console → Keys and tokens → Consumer keys)
  X_ACCESS_TOKEN, X_ACCESS_SECRET   : jeton du compte @PinsonBoursier (Access Token and Secret, permissions Read and write)

Coûts (paiement à l'usage, vérifier la page officielle) : environ 0,015 $ US par publication, 0,20 $ US si elle contient un lien.
Les images sont envoyées par POST /2/media/upload (repli sur l'ancien point d'accès v1.1 si refusé).
"""
import base64
import hashlib
import hmac
import os
import secrets
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional

import requests

TWEETS_URL = "https://api.x.com/2/tweets"
MEDIA_URL_V2 = "https://api.x.com/2/media/upload"
MEDIA_URL_V1 = "https://upload.twitter.com/1.1/media/upload.json"


def _q(s: str) -> str:
    return urllib.parse.quote(str(s), safe="~-._")


class XClient:
    def __init__(self, api_key: str, api_secret: str, token: str, token_secret: str):
        self.k, self.ks, self.t, self.ts = api_key, api_secret, token, token_secret

    @classmethod
    def from_env(cls) -> Optional["XClient"]:
        vals = [os.environ.get(n, "").strip() for n in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")]
        return cls(*vals) if all(vals) else None

    def _auth(self, method: str, url: str, params: Optional[Dict[str, str]] = None) -> str:
        """En-tête OAuth 1.0a (HMAC-SHA1). Seuls les paramètres de requête/formulaire signés; un corps JSON ou multipart ne l'est pas."""
        oauth = {"oauth_consumer_key": self.k, "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
                 "oauth_timestamp": str(int(time.time())), "oauth_token": self.t, "oauth_version": "1.0"}
        allp = {**(params or {}), **oauth}
        norm = "&".join(f"{_q(k)}={_q(v)}" for k, v in sorted(allp.items()))
        base = "&".join([method.upper(), _q(url), _q(norm)])
        key = f"{_q(self.ks)}&{_q(self.ts)}"
        oauth["oauth_signature"] = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
        return "OAuth " + ", ".join(f'{_q(k)}="{_q(v)}"' for k, v in sorted(oauth.items()))

    def upload_image(self, path: Path) -> str:
        data = Path(path).read_bytes()
        r = requests.post(MEDIA_URL_V2, timeout=60, headers={"Authorization": self._auth("POST", MEDIA_URL_V2)},
                          files={"media": (Path(path).name, data, "image/png")}, data={"media_category": "tweet_image"})
        if r.ok:
            j = r.json().get("data") or {}
            if j.get("id"):
                return str(j["id"])
        v2_err = f"{r.status_code} {r.text[:200]}"
        r = requests.post(MEDIA_URL_V1, timeout=60, headers={"Authorization": self._auth("POST", MEDIA_URL_V1)},
                          files={"media": (Path(path).name, data, "image/png")})
        if r.ok and r.json().get("media_id_string"):
            return r.json()["media_id_string"]
        raise RuntimeError(f"téléversement de l'image refusé (v2 : {v2_err}; v1.1 : {r.status_code} {r.text[:200]})")

    def post(self, text: str, media_id: Optional[str] = None, reply_to: Optional[str] = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {"text": text}
        if media_id:
            body["media"] = {"media_ids": [media_id]}
        if reply_to:
            body["reply"] = {"in_reply_to_tweet_id": reply_to}
        r = requests.post(TWEETS_URL, timeout=30, json=body, headers={"Authorization": self._auth("POST", TWEETS_URL)})
        if not r.ok:
            raise RuntimeError(f"publication refusée par X : {r.status_code} {r.text[:300]}")
        return r.json()["data"]
