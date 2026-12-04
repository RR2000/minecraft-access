"""Offensive names: asks the shared name check (MC_NAME_CHECK_URL, the name-check service of the single sign-on stack).

This app never holds the word list: it sends the name and gets yes or no. Fail-closed: if the check does not answer, a
new name is not accepted now ("try again in a few minutes"); the check lives next to the single sign-on, which the
player needs anyway to get here. Empty MC_NAME_CHECK_URL = no check (development and tests without the service).
"""
import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger("minecraft_access")


class Unavailable(Exception):
    pass


def enabled(cfg):
    return bool(cfg["NAME_CHECK_URL"])


def allowed(cfg, *names):
    """True if every name (and all of them together) is acceptable. Raises Unavailable if the check does not answer."""
    if not enabled(cfg):
        return True
    body = json.dumps({"names": [n for n in names if n]}).encode()
    req = urllib.request.Request(cfg["NAME_CHECK_URL"] + "/check", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "minecraft-access"})
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read(10_000))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        # never the name in the log
        log.warning("name check unavailable: %s", type(e).__name__)
        raise Unavailable() from None
    if not isinstance(data, dict) or not isinstance(data.get("allowed"), bool):
        log.warning("name check: unexpected answer")
        raise Unavailable()
    return data["allowed"]
