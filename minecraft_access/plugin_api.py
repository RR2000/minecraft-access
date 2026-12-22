"""API for the Velocity plugin minecraft-gate (README, "Plugin API"). It answers only on the internal port
(MC_PLUGIN_PORT, 8081), which is not published: it is reachable only from the overlay network `minecraft` shared with
the game. On top of that: Bearer MC_PLUGIN_TOKEN, sources in MC_PLUGIN_NETS, no proxy headers. Anything else: 404."""
import hashlib
import hmac
import ipaddress
import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, abort, current_app, jsonify, request

from . import db, game, notify

bp = Blueprint("plugin", __name__, url_prefix="/api/plugin")

WORLD_STATES = {"online", "asleep", "starting", "off"}
VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,31}$")
REASON_RE = re.compile(r"^[a-z0-9_]{1,40}$")


def cfg():
    return current_app.config["MC"]


def plugin_only(f):
    @wraps(f)
    def wrapper(*a, **k):
        if str(request.environ.get("SERVER_PORT")) != str(cfg()["PLUGIN_PORT"]):
            abort(404)
        if request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For"):
            abort(404)
        try:
            addr = ipaddress.ip_address(request.remote_addr or "")
        except ValueError:
            abort(404)
        if not any(addr in net for net in cfg()["PLUGIN_NETS"]):
            abort(404)
        auth = request.headers.get("Authorization", "")
        if not hmac.compare_digest(auth.encode(), ("Bearer " + cfg()["PLUGIN_TOKEN"]).encode()):
            abort(404)
        return f(*a, **k)
    return wrapper


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    return data


def name_json(n):
    hashed = n["password_hash"] if (n["status"] == "active" and not n["premium"]) else None
    linked = None
    if n.get("linked_name"):
        linked = {"name": n["linked_name"], "uuid": str(n["linked_uuid"])}
    return {"name": n["name"], "premium": n["premium"], "uuid": str(n["uuid"]), "status": n["status"],
            "active": n["status"] == "active", "operator": n["operator"] and n["status"] == "active",
            "password": hashed, "librelogin": game.librelogin_fields(hashed), "version": n["version"],
            "bedrock_id": str(n["bedrock_id"]) if n.get("bedrock_id") else None, "linked": linked}


@bp.get("/names")
@plugin_only
def names():
    try:
        after = int(request.args.get("after", "0"))
    except ValueError:
        abort(400)
    rows = db.all_rows("""SELECT n.*, j.name AS linked_name, j.uuid AS linked_uuid FROM names n
                            LEFT JOIN names j ON j.id = n.linked_to
                           WHERE n.version > %s ORDER BY n.version LIMIT 1000""", (after,))
    top = rows[-1]["version"] if rows else after
    return jsonify({"version": top, "more": len(rows) == 1000, "names": [name_json(n) for n in rows]})


def floodgate_id(value):
    """Floodgate's UUID of an Xbox account (upper 64 bits zero, the XUID below), or None."""
    try:
        u = uuid.UUID(str(value))
    except ValueError:
        return None
    return u if (u.int >> 64) == 0 and u.int != 0 else None


@bp.post("/status")
@plugin_only
def status():
    data = body()
    worlds = data.get("worlds") or []
    online = data.get("online") or []
    if not isinstance(worlds, list) or not isinstance(online, list) or len(worlds) > 64 or len(online) > 500:
        abort(400)
    proxy_v = str((data.get("proxy") or {}).get("version") or "")
    with db.tx() as cur:
        cur.execute("""INSERT INTO worlds (name, status, version, players, updated_at)
                       VALUES ('_proxy', 'online', %s, %s, now())
                       ON CONFLICT (name) DO UPDATE SET status = 'online', version = EXCLUDED.version,
                       players = EXCLUDED.players, updated_at = now()""",
                    (proxy_v if VERSION_RE.match(proxy_v) else None, len(online)))
        for w in worlds:
            if not isinstance(w, dict):
                continue
            name, state, ver = str(w.get("name", "")), w.get("status"), str(w.get("version") or "")
            if not game.WORLD_RE.match(name) or name == "_proxy" or state not in WORLD_STATES:
                continue
            try:
                players = max(0, min(int(w.get("players") or 0), 1000))
            except (TypeError, ValueError):
                players = 0
            cur.execute("""INSERT INTO worlds (name, status, version, players, updated_at)
                           VALUES (%s, %s, %s, %s, now()) ON CONFLICT (name) DO UPDATE SET status = EXCLUDED.status,
                           version = COALESCE(EXCLUDED.version, worlds.version), players = EXCLUDED.players,
                           updated_at = now()""", (name, state, ver if VERSION_RE.match(ver) else None, players))
        seen = []
        for p in online:
            if not isinstance(p, dict) or not game.valid_name(str(p.get("name", ""))):
                continue
            world = str(p.get("world") or "")
            world = world if game.WORLD_RE.match(world) else None
            seen.append(p["name"])
            bid = floodgate_id(p.get("bedrock_id")) if game.is_bedrock(p["name"]) else None
            if bid:
                # the Xbox account behind a Bedrock name, the first time the plugin sees it online: a link is bound
                # to it (a gamertag taken later by another account is not the linked player)
                cur.execute("UPDATE names SET bedrock_id = %s WHERE lower(name) = lower(%s) AND bedrock_id IS NULL",
                            (bid, p["name"]))
            cur.execute("""INSERT INTO online (name, world) VALUES (%s, %s) ON CONFLICT (name) DO UPDATE
                           SET world = EXCLUDED.world, updated_at = now(),
                               since = CASE WHEN online.world IS DISTINCT FROM EXCLUDED.world
                                            THEN now() ELSE online.since END""", (p["name"], world))
        cur.execute("DELETE FROM online WHERE NOT (name = ANY(%s))", (seen,))
    return jsonify({"ok": True})


@bp.get("/commands")
@plugin_only
def commands():
    """Open commands; taken ones without a result come back after 2 minutes (the plugin restarted)."""
    with db.tx() as cur:
        cur.execute("""UPDATE commands SET status = 'taken', taken_at = now()
                        WHERE id IN (SELECT id FROM commands WHERE status = 'new'
                                        OR (status = 'taken' AND taken_at < now() - interval '2 minutes')
                                      ORDER BY id LIMIT 50 FOR UPDATE SKIP LOCKED)
                    RETURNING id, kind, args, created_at""")
        rows = sorted(cur.fetchall(), key=lambda r: r["id"])
    return jsonify({"commands": [{"id": r["id"], "kind": r["kind"], "args": r["args"],
                                  "created_at": r["created_at"].isoformat()} for r in rows]})


@bp.post("/commands/<int:cid>")
@plugin_only
def command_done(cid):
    data = body()
    result = data.get("result")
    if result not in ("done", "failed"):
        abort(400)
    msg = str(data.get("message") or "")[:500] or None
    with db.tx() as cur:
        cur.execute("""UPDATE commands SET status = %s, result = %s, closed_at = now()
                        WHERE id = %s AND status = 'taken' RETURNING kind, args""", (result, msg, cid))
        r = cur.fetchone()
        if not r:
            abort(404)
        db.event(cur, "command_" + result, None, (r["args"] or {}).get("name"), command=cid, kind=r["kind"])
        from . import console, world_settings
        console.on_result(cur, r["kind"], r["args"], result, msg)
        failed = world_settings.on_command_result(cur, r["kind"], r["args"], result, msg)
    if failed:
        world_settings.restart_failed(failed)
    return jsonify({"ok": True})


def source_hash(ip):
    """Keyed fingerprint of an address: same address, same value; the address can't be read back."""
    return hmac.new(cfg()["SIGNING_KEY"].encode(), b"ip:" + ip.encode(), hashlib.sha256).hexdigest()[:16]


@bp.post("/link-codes")
@plugin_only
def link_codes():
    """The code of a Bedrock player in the waiting room (minecraft-gate LinkCodes): kept with the token of their link
    for 10 minutes at most, one per name, or dropped when they leave or get in. Only a keyed hash of the code."""
    data = body()
    code = str(data.get("code") or "")
    if not game.CODE_RE.match(code):
        abort(400)
    h = game.code_hash(cfg()["SIGNING_KEY"], code)
    if data.get("drop") is True:
        with db.tx() as cur:
            cur.execute("DELETE FROM link_codes WHERE hash = %s", (h,))
        return jsonify({"ok": True})
    token = data.get("token")
    claims, err = game.read_link_token(cfg()["LINK_KEY"], token)
    if err or not game.is_bedrock(claims["name"]):
        abort(400)
    expires = min(claims["exp"], int(datetime.now(timezone.utc).timestamp()) + game.CODE_TTL)
    with db.tx() as cur:
        cur.execute("DELETE FROM link_codes WHERE lower(name) = lower(%s) OR expires_at < now()", (claims["name"],))
        cur.execute("""INSERT INTO link_codes (hash, token, name, expires_at) VALUES (%s, %s, %s, to_timestamp(%s))
                       ON CONFLICT (hash) DO NOTHING""", (h, token, claims["name"], expires))
        if cur.rowcount == 0:
            abort(409)          # the same code alive for someone else: the plugin shows the link instead
    return jsonify({"ok": True})


@bp.post("/refused")
@plugin_only
def refused():
    data = body()
    items = data.get("attempts") or []
    if not isinstance(items, list) or len(items) > 200:
        abort(400)
    n = 0
    with db.tx() as cur:
        for t in items:
            if not isinstance(t, dict):
                continue
            reason = str(t.get("reason") or "")
            if not REASON_RE.match(reason):
                continue
            name = str(t.get("name") or "")
            ip = str(t.get("ip") or "")
            cur.execute("INSERT INTO refused_logins (name, reason, source) VALUES (%s, %s, %s)",
                        (name if game.valid_name(name) else None, reason, source_hash(ip) if ip else None))
            n += 1
    if n:
        check_bursts()
    return jsonify({"ok": True, "saved": n})


def bursts(minutes=10):
    th = cfg()["BURST_THRESHOLD"]
    return db.all_rows(
        """SELECT 'source' AS by, source AS who, count(*) AS n, max(at) AS last FROM refused_logins
            WHERE at > now() - make_interval(mins => %s) AND source IS NOT NULL GROUP BY source
           HAVING count(*) >= %s
           UNION ALL
           SELECT 'name', name, count(*), max(at) FROM refused_logins
            WHERE at > now() - make_interval(mins => %s) AND name IS NOT NULL GROUP BY name HAVING count(*) >= %s
           ORDER BY n DESC""", (minutes, th, minutes, th))


def alarm(key, title, message):
    """Home Assistant, at most once every 30 minutes per kind of alarm."""
    if not cfg()["HA_WEBHOOK_ID"]:
        return False
    with db.tx() as cur:
        cur.execute("""INSERT INTO alarms (key, last_sent) VALUES (%s, now()) ON CONFLICT (key) DO UPDATE
                       SET last_sent = now() WHERE alarms.last_sent < now() - interval '30 minutes' RETURNING key""",
                    (key,))
        if not cur.fetchone():
            return False
        db.event(cur, "alarm", None, None, key=key)
    return notify.home_assistant(cfg(), {"title": title, "message": message,
                                         "link": cfg()["BASE_URL"] + "/admin/security"})


def check_bursts():
    b = bursts()
    if b:
        alarm("burst", "Minecraft: burst of refused logins",
              f"{b[0]['n']} refused logins in 10 minutes (by {b[0]['by']}).")


def housekeeping():
    """Every few minutes, from the background thread."""
    with db.tx() as cur:
        cur.execute("DELETE FROM sessions WHERE expires_at < now()")
        cur.execute("DELETE FROM used_links WHERE expires_at < now()")
        cur.execute("DELETE FROM link_codes WHERE expires_at < now()")
        cur.execute("DELETE FROM refused_logins WHERE at < now() - interval '30 days'")
        cur.execute("DELETE FROM commands WHERE closed_at < now() - interval '30 days'")
        cur.execute("DELETE FROM events WHERE at < now() - interval '400 days'")
        cur.execute("DELETE FROM online WHERE updated_at < now() - interval '3 minutes'")
        from . import console
        console.housekeeping(cur)
        cur.execute("SELECT updated_at FROM worlds WHERE name = '_proxy'")
        proxy = cur.fetchone()
    if proxy and proxy["updated_at"] < datetime.now(timezone.utc) - timedelta(minutes=5):
        alarm("plugin_silent", "Minecraft: the plugin is silent", "No status from the proxy for more than 5 minutes.")
