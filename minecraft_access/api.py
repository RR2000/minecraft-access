"""The JSON API for scripts, the Claude sessions and the assistant (README, "API"): /api/v1, Zitadel tokens only
(api_token.py, ferraglia docs/api-access.md), never the session cookie, so no CSRF to think of.

Only for the admin: the token's person (acts_for, else its subject) must be a person of the app with the admin role,
otherwise 403 API_NO_ACCOUNT (no such person) or API_NOT_ADMIN.

    api.read   GET  /api/v1/status                  the worlds, their state, players, the version
               GET  /api/v1/online                  who is online and where
               GET  /api/v1/console[?after=&source=&show=chat|logs&level=&q=]   the console's lines (chat, joins, logs)
               GET  /api/v1/worlds/<world>/settings the world's settings, changes waiting, its restarts
               GET  /api/v1/commands/<id>           how a queued message, wake, sleep or restart went
    api.write  POST /api/v1/say                     {"text", "target": "all"|"world"|"player", "world", "name"}
               POST /api/v1/worlds/<world>/wake     wake the world
               POST /api/v1/worlds/<world>/sleep    put it to sleep
               POST /api/v1/worlds/<world>/restart  restart it now to apply the settings saved and not yet in it

Everything else (approving people, owners and approvers, names, passwords, bans, console commands, changing settings)
stays for a signed-in person on the pages: a Zitadel token on any page gets 403 API_SESSION_ONLY (see __init__.py).
The same code as the pages does the work (console.queue_say, admin.queue_world_action, world_settings.restart_now);
every action is in the log with via=api."""
import logging
from datetime import datetime

from flask import Blueprint, current_app, g, jsonify, request

from . import api_token, console, db, world_settings
from .admin import queue_world_action
from .texts import TEXTS

bp = Blueprint("api", __name__, url_prefix="/api/v1")
log = logging.getLogger("minecraft_access")
COMMAND_KINDS = ("say", "wake", "sleep", "backup", "settings_restart")


def error(status, code, message=None):
    body = {"error": code}
    if message:
        body["message"] = message
    return jsonify(body), status


def refused(key, **kw):
    """A 400 with the text key as the code and its English text (the API speaks English)."""
    return error(400, key, TEXTS["en"][key].format(**kw))


def load_api_user():
    """Before every /api/v1 request: the admin the token acts for in g.user, or the error response."""
    g.user = None
    token = api_token.bearer(request.headers.get("Authorization"))
    if not token:
        return error(401, "unauthorized")
    try:
        who = api_token.principal(current_app.config["MC"], token)
    except api_token.ApiTokenError as e:
        if e.status == 401:
            return error(401, "unauthorized")
        log.info("api: %s", e.code)
        return error(e.status, e.code)
    person = db.one("""SELECT p.id, p.sub, p.name, a.role FROM people p LEFT JOIN approvers a ON a.person_id = p.id
                        WHERE p.sub = %s""", (who["identity"],))
    if not person:
        log.info("api: API_NO_ACCOUNT for Zitadel user %s", who["sub"])
        return error(403, "API_NO_ACCOUNT")
    if person["role"] != "admin":
        log.info("api: API_NOT_ADMIN for Zitadel user %s", who["sub"])
        return error(403, "API_NOT_ADMIN")
    if not who["write"] and request.method not in api_token.READ_METHODS:
        return error(403, "API_READ_ONLY")
    g.user = {"id": person["id"], "sub": person["sub"], "name": person["name"], "role": person["role"], "csrf": "",
              "api": "write" if who["write"] else "read"}
    return None


bp.before_request(load_api_user)


def iso(value):
    """Times as ISO 8601 strings, all the way down."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: iso(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [iso(v) for v in value]
    return value


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def world_or_404(world):
    if world not in world_settings.TITLES:
        return error(404, "unknown_world")
    return None


# ------------------------------------------------------------------------------------------- reads (api.read)
@bp.get("/status")
def status():
    from .views import world_states
    st = world_states()
    r = st["release"]
    return jsonify(iso({
        "access": g.user["api"], "version": st["version"], "lobby": st["lobby"], "online": st["online"],
        "updated_at": st["updated_at"], "fresh": st["fresh"],
        "newer": {"release": r["release"], "paper": r["channel"], "move": r["move"]} if r and r["behind"] else None,
        "worlds": [{"name": w["name"], "title": w["title"], "status": w["status"], "players": w["players"],
                    "version": w["version"], "difficulty": w["difficulty"],
                    "owners": [o["name"] for o in world_settings.owners(w["name"])]} for w in st["worlds"]]}))


@bp.get("/online")
def online():
    rows = db.all_rows("""SELECT o.name, o.world, o.since, p.name AS person FROM online o
                            LEFT JOIN names n ON lower(n.name) = lower(o.name) LEFT JOIN people p ON p.id = n.person_id
                           ORDER BY o.world NULLS FIRST, lower(o.name)""")
    return jsonify(iso({"players": rows}))


@bp.get("/console")
def console_lines():
    f = console.filters()
    after = request.args.get("after", type=int)
    if after is not None and after < 0:
        return error(400, "after")
    top = console.last_id()
    rows = console.query(f, after=after, upto=top)
    full = len(rows) == console.PAGE
    lines = [{"id": r["id"], "at": r["at"], "source": r["source"], "kind": r["kind"], "level": r["level"],
              "name": r["name"], "text": r["text"], "by": r["person_name"]} for r in rows]
    last = rows[-1]["id"] if (after is not None and full) else max(top, after or 0)
    return jsonify(iso({"lines": lines, "last": last, "more": full}))


@bp.get("/worlds/<world>/settings")
def settings(world):
    bad = world_or_404(world)
    if bad:
        return bad
    world_settings.expire_restarts(world)
    d = world_settings.data()
    rows = world_settings.rows_for(d, world) if d else None
    if rows is None:
        return error(503, "settings_not_available", TEXTS["en"]["f_ws_not_available"])
    state = world_settings.world_state(d, world, rows)
    out = []
    for r in rows:
        p = r["pending"]
        out.append({"name": r["name"], "label": r["label"], "group": r["group"], "type": r["type"],
                    "choices": [c["key"] for c in r["choices"]] or None, "min": r["min"], "max": r["max"],
                    "value": r["value"], "own": r["own"], "default": r["default"], "state": r["state"],
                    "locked": r["locked"],
                    "pending": {"id": p["id"], "value": p["value"], "by": p["who"], "at": p["requested_at"]}
                    if p else None})
    restart = state["restart"]
    return jsonify(iso({
        "world": world, "title": world_settings.TITLES[world], "game": d.get("game") is True,
        "generated_at": world_settings.parse_time(d.get("generated_at")),
        "state": state["state"], "since": state["at"], "can_restart": state["can_restart"],
        "restart": {k: restart[k] for k in ("id", "mode", "status", "requested_at", "started_at", "finished_at",
                                            "message")} if restart else None,
        "settings": out}))


@bp.get("/commands/<int:cid>")
def command(cid):
    row = db.one("SELECT id, kind, args, status, result, created_at, closed_at FROM commands WHERE id = %s "
                 "AND kind = ANY(%s)", (cid, list(COMMAND_KINDS)))
    if not row:
        return error(404, "unknown_command")
    row["result"] = console.mask_ips(console.clean(row["result"] or "")) or None
    row["done"] = row["status"] in ("done", "failed")
    return jsonify(iso(row))


# ------------------------------------------------------------------------------------------- writes (api.write)
@bp.post("/say")
def say():
    b = body()
    if b is None or not isinstance(b.get("text"), str):
        return error(400, "json", 'a JSON body with "text" (and "target": all, world or player)')
    target = b.get("target", "all")
    if target not in ("all", "world", "player"):
        return error(400, "target", 'target: "all", "world" or "player"')
    try:
        cid, dest = console.queue_say(g.user["id"], target, str(b.get("world") or ""), str(b.get("name") or ""),
                                      b["text"], via="api")
    except console.Refused as e:
        return refused(e.key, **e.kw)
    return jsonify({"ok": True, "command": cid, "to": dest}), 202


@bp.post("/worlds/<world>/<action>")
def world_action(world, action):
    bad = world_or_404(world)
    if bad:
        return bad
    if action == "restart":
        rid, why = world_settings.restart_now(world, g.user["id"], via="api")
        if why:
            return error(409 if why != "f_ws_not_available" else 503, why, TEXTS["en"][why])
        cid = db.one("SELECT command_id FROM world_restarts WHERE id = %s", (rid,))["command_id"]
        return jsonify({"ok": True, "restart": rid, "command": cid}), 202
    if action not in ("wake", "sleep"):
        return error(404, "unknown_action")
    cid = queue_world_action(world, action, g.user["id"], via="api")
    return jsonify({"ok": True, "command": cid}), 202
