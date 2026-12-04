"""Reads the current names of people from Zitadel (the source of truth), with a read-only machine user.

MC_ZITADEL_TOKEN is the personal access token of the machine user `minecraft-access` that the homelab creates
(README, "Names follow the login"): it may only read users. MC_ZITADEL_API is the Zitadel address (default: the issuer).
Zitadel user API v2: POST /v2/users with an inUserIdsQuery; the subject of the ID token is the Zitadel user id.
"""
import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger("minecraft_access")
BATCH = 100


class Unavailable(Exception):
    pass


def enabled(cfg):
    return bool(cfg["ZITADEL_TOKEN"])


def display_name(user):
    """The same name the sign-in gives (OIDC "name": the display name; else the given name, else the user name)."""
    profile = (user.get("human") or {}).get("profile") or {}
    name = (profile.get("displayName") or profile.get("givenName") or user.get("preferredLoginName")
            or user.get("username") or "")
    return name.strip()[:80] or None


def _post(cfg, path, body):
    req = urllib.request.Request(cfg["ZITADEL_API"] + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + cfg["ZITADEL_TOKEN"],
                                          "Content-Type": "application/json", "Accept": "application/json",
                                          "User-Agent": "minecraft-access"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read(5_000_000))
    except urllib.error.HTTPError as e:
        log.warning("name sync: HTTP %s from Zitadel", e.code)
        raise Unavailable() from None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        log.warning("name sync: %s", type(e).__name__)
        raise Unavailable() from None


def names(cfg, subs):
    """{sub: name} for the subjects Zitadel knows (and lets this user read); missing ones are not in the result."""
    subs = [s for s in dict.fromkeys(subs) if s]
    out = {}
    for i in range(0, len(subs), BATCH):
        part = subs[i:i + BATCH]
        res = _post(cfg, "/v2/users", {"query": {"limit": len(part)},
                                       "queries": [{"inUserIdsQuery": {"userIds": part}}]})
        for u in res.get("result") or []:
            uid = u.get("userId")
            if uid in part and u.get("human"):
                out[uid] = display_name(u)
    return out
