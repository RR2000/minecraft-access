"""API access with Zitadel tokens (ferraglia docs/api-access.md), the same checks as the other apps of raoulrondinella.dev
(the code of chat-archive-backend, chat_archive/auth.py, as quiz-backend has it): a script, a Claude session or the
assistant calls /api/v1 (api.py) with `Authorization: Bearer <Zitadel token>`.

- Introspection (RFC 7662) with the API application of this app (Basic auth): MC_API_CLIENT_ID,
  MC_API_CLIENT_SECRET and MC_API_PROJECT_ID, written by ferraglia's deploy from the file of its auth config.
  Empty = API access off: every token is a 401.
- Cached 60 s by the SHA-256 of the token (never the token); Zitadel unreachable = 401, nothing cached.
- Required: active, iss = MC_OIDC_ISSUER, aud contains the project id of "api", a role api.read or api.write
  (no role: 403 API_NO_ROLE).
- Identity: acts_for of the token's metadata (the machine user raoul-claude acts for Raoul), else the subject.
- Never the token or its hash in the logs: at most the Zitadel user id.
"""
import base64
import hashlib
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROLES = {"api.read", "api.write"}
READ_METHODS = {"GET", "HEAD"}
CACHE_SECONDS = 60
CACHE_MAX = 256
_cache = {}
_lock = threading.Lock()


class ApiTokenError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def bearer(authorization):
    """The token of an `Authorization: Bearer` header, or None."""
    auth = authorization or ""
    if not auth.lower().startswith("bearer ") or len(auth) > 4096:
        return None
    return auth[7:].strip() or None


def api_client(cfg):
    """The API application of this app, or None (API access off)."""
    c = {"client_id": cfg.get("API_CLIENT_ID") or "", "client_secret": cfg.get("API_CLIENT_SECRET") or "",
         "project_id": str(cfg.get("API_PROJECT_ID") or "")}
    return c if c["client_id"] and c["client_secret"] and c["project_id"].isdigit() else None


def introspect(cfg, client, token):
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    basic = base64.b64encode(f"{client['client_id']}:{client['client_secret']}".encode()).decode()
    req = urllib.request.Request(f"{cfg['OIDC_ISSUER']}/oauth/v2/introspect", method="POST",
                                 data=urllib.parse.urlencode({"token": token}).encode(),
                                 headers={"Authorization": "Basic " + basic,
                                          "Content-Type": "application/x-www-form-urlencoded",
                                          "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - issuer from the settings
            data = json.load(r)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    result = data if isinstance(data, dict) else {}
    with _lock:
        if len(_cache) >= CACHE_MAX:
            for k in [k for k, v in _cache.items() if v[0] <= now] or list(_cache)[:CACHE_MAX // 2]:
                _cache.pop(k, None)
        _cache[key] = (now + CACHE_SECONDS, result)
    return result


def principal(cfg, token):
    """{"sub", "identity", "write"} of a good token; ApiTokenError otherwise (401 = stays unauthenticated)."""
    client = api_client(cfg)
    if not client or not cfg.get("OIDC_ISSUER"):
        raise ApiTokenError(401, "login")
    data = introspect(cfg, client, token)
    if not data or data.get("active") is not True or str(data.get("iss", "")).rstrip("/") != cfg["OIDC_ISSUER"]:
        raise ApiTokenError(401, "login")
    aud = data.get("aud") or []
    if isinstance(aud, str):
        aud = [aud]
    pid = str(client["project_id"])
    if pid not in aud:
        raise ApiTokenError(401, "login")
    roles = data.get(f"urn:zitadel:iam:org:project:{pid}:roles") or data.get("urn:zitadel:iam:org:project:roles") or {}
    if not ROLES.intersection(roles):
        raise ApiTokenError(403, "API_NO_ROLE")
    acts_for = ""
    meta = data.get("urn:zitadel:iam:user:metadata") or {}
    if isinstance(meta, dict) and meta.get("acts_for"):
        try:
            acts_for = base64.b64decode(meta["acts_for"]).decode()
        except ValueError:
            acts_for = ""
    sub = str(data.get("sub") or "")
    identity = acts_for or sub
    if not identity:
        raise ApiTokenError(403, "API_NO_ACCOUNT")
    return {"sub": sub, "identity": identity, "write": "api.write" in roles}


def clear_cache():
    with _lock:
        _cache.clear()
