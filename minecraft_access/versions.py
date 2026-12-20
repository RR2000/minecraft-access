"""Versions page of the admin panel (admin only, read only): which Minecraft clients can join through the proxy and
which version each world runs, against the newest releases.

Data path: a cron job of ferraglia on the host (tools/minecraft_versions.py, hourly) writes one JSON file: newest
Mojang release and snapshot, newest Bedrock release, newest Paper, the ViaVersion and Geyser pins with what they
accept, and per world the configured version, its channel and the version in level.dat. The folder is mounted read
only (MC_VERSIONS_FILE). The app adds the version the plugin reports for each world (table worlds). No buttons, no
writes, no calls to the internet from the app."""
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from flask import render_template

from .admin import ADMIN, bp, cfg
from .security import role_required

STALE_AFTER = timedelta(hours=3)   # the cron runs every hour: three missed runs and the page says so
MAX_BYTES = 1024 * 1024
RELEASE = re.compile(r"\d+(\.\d+){1,2}")


def parse_time(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def load(path):
    """The generator's file, or None when it is missing, too big or not valid JSON (the page then says so)."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read(MAX_BYTES + 1)
        if len(text) > MAX_BYTES:
            return None
        data = json.loads(text)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def vkey(v):
    return tuple(int(p) if p.isdigit() else 0 for p in str(v).split("."))


def older(a, b):
    """Release a older than release b (26.3 = 26.3.0)."""
    x, y = [int(p) for p in a.split(".")], [int(p) for p in b.split(".")]
    n = max(len(x), len(y))
    return x + [0] * (n - len(x)) < y + [0] * (n - len(y))


def followers(d):
    """The version the worlds that follow Paper are configured on (the most common one; pinned worlds left out):
    the version players should use. None when no world names a release (e.g. LATEST)."""
    n = Counter(str(w["configured"]) for w in d.get("worlds") or []
                if w.get("channel") != "pinned" and RELEASE.fullmatch(str(w.get("configured") or "")))
    return max(n, key=lambda v: (n[v], tuple(int(p) for p in v.split(".")))) if n else None


def paper_channel(pap, version):
    """What Paper has of a version: STABLE, BETA, ALPHA... or None (no build)."""
    ch = (pap.get("channels") or {}).get(version)
    if ch is None and pap.get("newest") == version:
        ch = pap.get("newest_channel")
    if ch is None and pap.get("stable") == version:
        ch = "STABLE"
    return ch


def move(channel, via_accepts):
    """When the worlds move to the newer release, as paper-update decides it (ferraglia, tools/paper_update.py):
    soon once Paper has it stable, or when ViaVersion cannot let that client in and Paper has any build; otherwise
    when Paper has a build at all (no ViaVersion) or marks it stable."""
    gap = via_accepts is False
    if channel in ("STABLE", "RECOMMENDED") or (gap and channel is not None):
        return "soon"
    return "any_build" if gap else "stable"


def home_status(d, now=None):
    """What the public home page (and status.json) says about versions, the same as /version and the lobby line of
    the gate: the version to play with and, while Mojang has a newer release, what Paper has of it and when the
    worlds move. None when the file is missing, stale or names no version: the page then shows the version the
    plugin reports, as before."""
    if d is None:
        return None
    generated = parse_time(d.get("generated_at"))
    if generated is None or (now or datetime.now(timezone.utc)) - generated > STALE_AFTER:
        return None
    play = followers(d)
    if play is None:
        return None
    release = str((d.get("mojang") or {}).get("release") or "")
    if not RELEASE.fullmatch(release) or not older(play, release):
        return {"play": play, "behind": False, "newest": release == play}
    channel = paper_channel(d.get("paper") or {}, release)
    return {"play": play, "behind": True, "release": release, "channel": channel,
            "build": "none" if channel is None else ("stable" if channel in ("STABLE", "RECOMMENDED") else "test"),
            "move": move(channel, (d.get("viaversion") or {}).get("release_supported"))}


def java_status(d):
    """Can a player with the newest Minecraft Java release join? ok / ko / unknown, plus what explains it."""
    moj, via = d.get("mojang") or {}, d.get("viaversion") or {}
    release, clients = moj.get("release"), via.get("clients") or []
    out = {"release": release, "release_time": parse_time(moj.get("release_time")), "pin": via.get("version"),
           "enabled": via.get("enabled", True), "oldest": clients[0] if clients else None,
           "newest": clients[-1] if clients else None, "latest": via.get("latest"), "fix": via.get("fix"),
           "since": parse_time(moj.get("release_time")) or parse_time(via.get("since"))}
    supported = via.get("release_supported")
    out["state"] = "unknown" if not release or supported is None else ("ok" if supported else "ko")
    return out


def bedrock_status(d):
    """Can a player with the newest Bedrock release join through Geyser? ok / ko / unknown."""
    bed, gey = d.get("bedrock") or {}, d.get("geyser") or {}
    listed = sorted(gey.get("bedrock") or [], key=vkey)
    out = {"release": bed.get("release"), "preview": bed.get("preview"), "pin": gey.get("version"),
           "build": gey.get("build"), "enabled": gey.get("enabled", True), "match": gey.get("release_match"),
           "installed": gey.get("installed_here", False), "oldest": listed[0] if listed else None,
           "newest": listed[-1] if listed else None, "latest_build": gey.get("latest_build"),
           "latest_build_time": parse_time(gey.get("latest_build_time")), "since": parse_time(gey.get("since"))}
    supported = gey.get("release_supported")
    out["state"] = "unknown" if not out["release"] or supported is None else ("ok" if supported else "ko")
    out["newer_build"] = bool(out["latest_build"] and out["build"] and out["latest_build"] > out["build"])
    return out


def world_rows(d, states):
    """Worlds of the file with the title and the running version from the app (worlds.json and the plugin)."""
    by_name = {w["name"]: w for w in states["worlds"]}
    rows = []
    for w in d.get("worlds") or []:
        s = by_name.get(w.get("name"), {})
        configured = str(w.get("configured") or "LATEST")
        latest = configured.upper() == "LATEST"
        channel = w.get("channel") or "latest-stable"
        rows.append({**w, "title": s.get("title", w.get("name")), "running": s.get("version"),
                     "latest": latest, "channel": channel, "saved_at": parse_time(w.get("saved_at")),
                     # phase 2 aligns them; until then the page says where compose.yml and the channel disagree
                     "differs": (channel == "latest-stable") != latest})
    return rows


@bp.get("/versions")
@role_required(*ADMIN)
def versions():
    from .views import world_states
    d = load(cfg()["VERSIONS_FILE"])
    if d is None:
        return render_template("admin/versions.html", d=None)
    generated = parse_time(d.get("generated_at"))
    stale = generated is None or datetime.now(timezone.utc) - generated > STALE_AFTER
    moj, pap = d.get("mojang") or {}, d.get("paper") or {}
    return render_template("admin/versions.html", d=d, generated=generated, stale=stale, java=java_status(d),
                           bedrock=bedrock_status(d), paper=pap, snapshot=moj.get("snapshot"), release=home_status(d),
                           snapshot_time=parse_time(moj.get("snapshot_time")),
                           worlds=world_rows(d, world_states()), errors=[str(e) for e in d.get("errors") or []])
