"""Console of the admin panel (admin only, never approvers): the live log of the proxy and of the worlds, chat, joins
and leaves, and what the admin sends to the game (messages, console commands to a world).

Data path: the plugin reads the logs of its own containers (minecraft-proxy and minecraft-<world>, read only, through
the socket-proxy it already uses) and reports them with the chat and the joins to POST /api/plugin/console. The app
has no Docker access at all. Before a line is written every IP address becomes a keyed fingerprint (the same one as
the refused logins), arguments of private messages and of password commands are hidden, and lines are kept 3 days.
Messages and commands go through the command queue (kinds `say` and `console`), the plugin's result comes back as
a line of the console."""
import ipaddress
import re
from datetime import datetime, timezone

from flask import abort, g, jsonify, redirect, render_template, request, url_for

from . import db, game, plugin_api, service
from .admin import ADMIN, bp, note
from .security import client_ip, limiter, role_required

KEEP_DAYS = 3
MAX_ROWS = 200_000
PAGE = 300
TEXT_MAX = 2000
SAY_MAX = 256                 # the length of a chat message in Minecraft
COMMAND_MAX = 200
LOBBY = "lobby"                # the always-on lobby of the proxy (MC_GATE_LOBBY_SERVER of the plugin)
KINDS = {"log", "chat", "join", "leave", "switch"}          # what the plugin may send
LEVELS = ("info", "warn", "error")
SOURCE_RE = re.compile(r"^[a-z0-9_-]{1,32}$")

# Commands the console refuses: the app and the plugin own them (operators, who may join, sleep and backups), or
# they stop or reload the server behind AutoStopper's back. A namespace ("minecraft:stop") does not get around it.
DENIED = {"stop", "restart", "reload", "rl", "op", "deop", "whitelist", "save-off", "save-on", "ban-ip", "pardon-ip"}

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]")
COLOR_RE = re.compile("\u00a7[0-9a-fk-orx]", re.I)
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# "[12:34:56 INFO]: text" (Velocity and Paper), "[12:34:56] [Server thread/WARN]: text" (vanilla style)
HEAD_RE = re.compile(r"^\[(?:\d\d:\d\d:\d\d)(?: (?P<l1>[A-Z]+))?\](?: \[[^\]]*/(?P<l2>[A-Z]+)\])?:? ?")
LEVEL_WORDS = {"INFO": "info", "DEBUG": "info", "TRACE": "info", "WARN": "warn", "WARNING": "warn",
               "ERROR": "error", "SEVERE": "error", "FATAL": "error"}
CONTINUATION_RE = re.compile(r"^(\s+at |\s*\.\.\. \d+ more|Caused by: |\tat |Suppressed: )")
# Paper's own copy of the chat ("<Name> hi", "[Not Secure] <Name> hi"): the plugin already reports the chat
WORLD_CHAT_RE = re.compile(r"^(?:\[Not Secure\] )?<\.?[A-Za-z0-9_]{1,16}> ")
IPV4_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)")
IPV6_RE = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
# "<Name> issued server command: /msg Friend hi": the words of a private message stay private, passwords hidden
COMMAND_LINE_RE = re.compile(r"(issued server command: |executed command:? |command: )/(\S+)(.*)$", re.I)
PRIVATE_CMDS = {"msg", "tell", "w", "whisper", "m", "pm", "dm", "teammsg", "tm"}
REPLY_CMDS = {"r", "reply"}
SECRET_CMDS = {"login", "l", "log", "register", "reg", "changepassword", "changepass", "cp", "passwd", "password",
               "premium", "cracked", "2fa", "totp", "setpassword", "unregister", "confirmpasswordreset", "auth"}
HIDDEN = "[hidden]"


# ------------------------------------------------------------------------------------------- cleaning a line
def fingerprint(ip):
    return "ip-" + plugin_api.source_hash(ip)[:8]


def mask_ips(text):
    """Every IPv4 or IPv6 address becomes ip-<8 hex>: the same address, the same mark; never the address."""
    def v4(m):
        try:
            ipaddress.IPv4Address(m.group(0))
        except ValueError:
            return m.group(0)
        return fingerprint(m.group(0))

    def v6(m):
        s = m.group(0)
        try:
            ipaddress.IPv6Address(s)
        except ValueError:
            return s
        return fingerprint(s.lower())
    return IPV6_RE.sub(v6, IPV4_RE.sub(v4, text))


def hide_private(text):
    m = COMMAND_LINE_RE.search(text)
    if not m:
        return text
    cmd = m.group(2).split(":")[-1].lower()
    rest = m.group(3)
    if cmd in SECRET_CMDS and rest.strip():
        rest = " " + HIDDEN
    elif cmd in PRIVATE_CMDS:
        parts = rest.split(None, 1)
        rest = (" " + parts[0] + (" " + HIDDEN if len(parts) > 1 else "")) if parts else ""
    elif cmd in REPLY_CMDS and rest.strip():
        rest = " " + HIDDEN
    else:
        return text
    return text[:m.start(3)] + rest


def clean(text):
    """Plain text: no terminal or Minecraft colours, no control characters, at most 2000 characters."""
    text = ANSI_RE.sub("", str(text))
    text = COLOR_RE.sub("", text).replace("\t", "    ")
    return CONTROL_RE.sub("", text).rstrip()[:TEXT_MAX]


def parse_log(text, previous_level):
    """(level, text without the "[time LEVEL]:" head). Lines of a stack trace keep the level of the line before."""
    m = HEAD_RE.match(text)
    if m:
        word = m.group("l1") or m.group("l2") or "INFO"
        return LEVEL_WORDS.get(word, "info"), text[m.end():]
    if previous_level != "info" and CONTINUATION_RE.match(text):
        return previous_level, text
    if text.startswith(("Exception in thread", "java.", "Caused by")):
        return "error", text
    return "info", text


def parse_time(value):
    try:
        s = str(value)
        # Docker gives nanoseconds: Python takes microseconds
        s = re.sub(r"(\.\d{6})\d+", r"\1", s.replace("Z", "+00:00"))
        t = datetime.fromisoformat(s)
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)


def prepare(items):
    """The plugin's lines as rows for console_lines; wrong items are skipped, nothing raw is kept."""
    rows, last_level = [], {}
    for it in items:
        if not isinstance(it, dict):
            continue
        kind, source = it.get("kind"), str(it.get("source") or "")
        if kind not in KINDS or not SOURCE_RE.match(source):
            continue
        name = str(it.get("name") or "")
        name = name if game.valid_name(name) else None
        if kind != "log" and not name:
            continue
        text = clean(it.get("text") or "")
        level = "info"
        if kind == "log":
            if not text:
                continue
            level, text = parse_log(text, last_level.get(source, "info"))
            if level == "info" and it.get("level") in LEVELS:      # the plugin's own notes say their level
                level = it["level"]
            last_level[source] = level
            if source != "proxy" and WORLD_CHAT_RE.match(text):
                continue
        if kind not in ("log", "chat"):
            text = ""
        text = mask_ips(hide_private(text)) if kind == "log" else mask_ips(text)
        rows.append({"at": parse_time(it.get("at")), "source": source, "kind": kind, "level": level,
                     "name": name, "text": text})
    rows.sort(key=lambda r: r["at"])
    return rows


def insert(cur, rows):
    for r in rows:
        cur.execute("""INSERT INTO console_lines (at, source, kind, level, name, text, person_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (r["at"], r["source"], r["kind"], r.get("level", "info"), r.get("name"), r["text"],
                     r.get("person_id")))


def housekeeping(cur):
    cur.execute("DELETE FROM console_lines WHERE at < now() - make_interval(days => %s)", (KEEP_DAYS,))
    cur.execute("DELETE FROM console_lines WHERE id <= (SELECT max(id) - %s FROM console_lines)", (MAX_ROWS,))


def on_result(cur, kind, args, result, message):
    """The plugin's answer to a `say` or `console` command becomes a line of the console."""
    if kind not in ("say", "console"):
        return
    args = args or {}
    source = args.get("world") or "proxy"
    insert(cur, [{"at": datetime.now(timezone.utc), "source": source if SOURCE_RE.match(source) else "proxy",
                  "kind": "result", "level": "info" if result == "done" else "error",
                  "name": args.get("name") if game.valid_name(args.get("name") or "") else None,
                  "text": mask_ips(clean(message or result))}])


# ------------------------------------------------------------------------------------------- plugin API
@plugin_api.bp.post("/console")
@plugin_api.plugin_only
def plugin_console():
    data = plugin_api.body()
    items = data.get("lines") or []
    if not isinstance(items, list) or len(items) > 500:
        abort(400)
    rows = prepare(items)
    if rows:
        with db.tx() as cur:
            insert(cur, rows)
    return jsonify({"ok": True, "saved": len(rows)})


# ------------------------------------------------------------------------------------------- the page
def world_names():
    from .views import WORLDS
    return [w["name"] for w in WORLDS]


def filters():
    a = request.args
    worlds = world_names()
    source = a.get("source", "")
    source = source if source in ("proxy", "lobby", *worlds) else ""
    show = a.get("show", "")
    show = show if show in ("chat", "logs") else ""
    level = a.get("level", "")
    level = level if level in ("warn", "error") else ""
    q = " ".join(a.get("q", "").split())[:80]
    return {"source": source, "show": show, "level": level, "q": q}


def query(f, after=None, before=None, upto=None, limit_n=PAGE):
    where, params = [], []
    if f["source"]:
        where.append("c.source = %s")
        params.append(f["source"])
    if f["show"] == "chat":
        where.append("c.kind IN ('chat', 'join', 'leave', 'switch', 'say')")
    elif f["show"] == "logs":
        where.append("c.kind IN ('log', 'command', 'result')")
    if f["level"] == "warn":
        where.append("c.level IN ('warn', 'error')")
    elif f["level"] == "error":
        where.append("c.level = 'error'")
    if f["q"]:
        like = "%" + f["q"].lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(lower(c.text) LIKE %s OR lower(coalesce(c.name, '')) LIKE %s)")
        params += [like, like]
    if after is not None:
        where.append("c.id > %s")
        params.append(after)
    if before is not None:
        where.append("c.id < %s")
        params.append(before)
    if upto is not None:
        where.append("c.id <= %s")
        params.append(upto)
    sql = ("SELECT c.*, p.name AS person_name FROM console_lines c LEFT JOIN people p ON p.id = c.person_id"
           + (" WHERE " + " AND ".join(where) if where else ""))
    if after is not None:
        rows = db.all_rows(sql + " ORDER BY c.id LIMIT %s", (*params, limit_n))
    else:
        rows = list(reversed(db.all_rows(sql + " ORDER BY c.id DESC LIMIT %s", (*params, limit_n))))
    return rows


def when(dt, fmt):
    from . import ROME
    return dt.astimezone(ROME).strftime(fmt)


def last_id():
    row = db.one("SELECT max(id) AS m FROM console_lines")
    return row["m"] or 0


@bp.get("/console")
@role_required(*ADMIN)
def console():
    f = filters()
    top = last_id()
    rows = query(f, upto=top)
    online = online_now()
    from .views import world_states
    return render_template("admin/console.html", rows=rows, f=f, fa={k: v for k, v in f.items() if v},
                           worlds=world_states()["worlds"], online=online, last=top,
                           first=rows[0]["id"] if rows else 0, page=PAGE, keep_days=KEEP_DAYS, say_max=SAY_MAX,
                           command_max=COMMAND_MAX, denied=sorted(DENIED))


def online_now():
    return db.all_rows("SELECT name, world FROM online ORDER BY lower(name)")


@bp.get("/console/lines.json")
@role_required(*ADMIN)
def console_lines():
    f = filters()
    after = request.args.get("after", type=int)
    before = request.args.get("before", type=int)
    if after is not None and after < 0 or before is not None and before < 0:
        abort(400)
    top = last_id()             # first: a line written during the query is not skipped by the next poll
    rows = query(f, after=after, before=before, upto=top)
    full = len(rows) == PAGE
    html = render_template("admin/_console_lines.html", rows=rows)
    # the next poll asks after `last`: the last line sent if the page is full, else everything up to `top` was seen
    last = rows[-1]["id"] if (after is not None and full) else max(top, after or 0)
    out = {"html": html, "count": len(rows), "first": rows[0]["id"] if rows else None, "last": last, "more": full}
    if after is not None:       # the polls also refresh who can get a private message
        out["online"] = [{"name": o["name"], "world": o["world"]} for o in online_now()]
    return jsonify(out)


def back():
    f = {k: v for k, v in filters().items() if v}
    return redirect(url_for("admin.console", **f))


def wants_json():
    return request.accept_mimetypes.best == "application/json"


def answer(ok, key, field=None, command=None, status=None, **kw):
    """JSON for console.js (with the field to fix and the queued command to follow), else a note and back."""
    msg = g.t[key].format(**kw)
    if wants_json():
        code = status or (200 if ok else 400)
        return jsonify({"ok": ok, "message": msg, "field": field, "command": command}), code
    note(key, **kw)
    return back()


def too_many(name, n, window):
    """The limit of the forms, answered like their other errors (a bare 429 would read as a lost connection). Never for
    the admin (Raoul, 22/12/2026: several messages in a row were refused): the console is the admin's own tool; the
    limit stays for any other role that may get the console one day."""
    if g.user and g.user["role"] == "admin":
        return False
    return not limiter.allow((name, client_ip()), n, window)


def one_line(text, n):
    return " ".join(CONTROL_RE.sub(" ", COLOR_RE.sub("", str(text or ""))).split())[:n]


class Refused(Exception):
    """A message or a command the console does not send: the text key, the field to fix, the values of the text."""

    def __init__(self, key, field=None, **kw):
        super().__init__(key)
        self.key, self.field, self.kw = key, field, kw


def queue_say(person_id, target, world, name, text, **event):
    """A chat message for the game (to everyone, one world or the lobby, or one online player), through the command
    queue, and its line in the console. Used by the console's form and by the API (api.py). Returns (command id,
    the destination as the text c_say_queued says it); Refused otherwise; ValueError for an unknown target."""
    text = one_line(text, SAY_MAX)
    world = world or ""
    name = (name or "").strip()
    if not text:
        raise Refused("c_say_empty", "say-text")
    if target == "world":
        if world not in (LOBBY, *world_names()):
            raise Refused("c_bad_world", "say-world")
        args, source, who = {"target": "world", "world": world, "text": text}, world, None
    elif target == "player":
        if not game.valid_name(name):
            raise Refused("c_bad_player", "say-name")
        if not any(o["name"].lower() == name.lower() for o in online_now()):
            raise Refused("c_player_offline", "say-name", name=name)
        args, source, who = {"target": "player", "name": name, "text": text}, "proxy", name
    elif target == "all":
        args, source, who = {"target": "all", "text": text}, "proxy", None
    else:
        raise ValueError(target)
    with db.tx() as cur:
        cid = service.enqueue(cur, "say", args, person_id)
        insert(cur, [{"at": datetime.now(timezone.utc), "source": source, "kind": "say", "name": who,
                      "text": text, "person_id": person_id}])
        db.event(cur, "console_say", person_id, who, command=cid, target=target, world=args.get("world"),
                 text=text, **event)
    dest = {"all": g.t["c_to_all"], "world": g.t["c_source_lobby"] if world == LOBBY else world, "player": name}[target]
    return cid, dest


@bp.post("/console/say")
@role_required(*ADMIN)
def console_say():
    if too_many("console_say", 30, 60):
        return answer(False, "c_too_many", status=429)
    try:
        cid, dest = queue_say(g.user["id"], request.form.get("target", "all"), request.form.get("world", ""),
                              request.form.get("name", ""), request.form.get("text"))
    except Refused as e:
        return answer(False, e.key, field=e.field, **e.kw)
    except ValueError:
        abort(400)
    return answer(True, "c_say_queued", command=cid, to=dest)


def denied_word(command):
    """The refused word of a command, if any: its first word and every word after "run" (execute ... run stop)."""
    words = command.split()
    checked = words[:1] + [words[i + 1] for i, w in enumerate(words[:-1]) if w.lower() == "run"]
    for w in checked:
        w = w.split(":")[-1].lower()
        if w in DENIED:
            return w
    return None


@bp.post("/console/command")
@role_required(*ADMIN)
def console_command():
    if too_many("console_command", 20, 60):
        return answer(False, "c_too_many", status=429)
    world = request.form.get("world", "")
    command = one_line(request.form.get("command"), COMMAND_MAX).lstrip("/").strip()
    if world not in world_names():
        return answer(False, "c_bad_world", field="cmd-world")
    if not command:
        return answer(False, "c_command_empty", field="cmd-text")
    word = denied_word(command)
    if word:
        return answer(False, "c_command_denied", field="cmd-text", word=word)
    from .views import world_states
    state = next((w["status"] for w in world_states()["worlds"] if w["name"] == world), "?")
    if state in ("asleep", "off"):
        return answer(False, "c_world_asleep", field="cmd-world", world=world)
    with db.tx() as cur:
        cid = service.enqueue(cur, "console", {"world": world, "command": command}, g.user["id"])
        insert(cur, [{"at": datetime.now(timezone.utc), "source": world, "kind": "command", "name": None,
                      "text": "/" + command, "person_id": g.user["id"]}])
        db.event(cur, "console_command", g.user["id"], None, command_id=cid, world=world, command=command)
    return answer(True, "c_command_queued", command=cid, world=world)


@bp.get("/console/queued/<int:cid>.json")
@role_required(*ADMIN)
def console_queued(cid):
    """How a message or a command sent from this page went: console.js asks for a few seconds and shows the answer
    under the form, so it is read even when the filters hide it in the console."""
    row = db.one("SELECT status, result FROM commands WHERE id = %s AND kind IN ('say', 'console')", (cid,))
    if not row:
        abort(404)
    done = row["status"] in ("done", "failed")
    return jsonify({"done": done, "ok": row["status"] == "done",
                    "message": mask_ips(clean(row["result"] or "")) if done else None})


__all__ = ["prepare", "mask_ips", "hide_private", "parse_log", "housekeeping", "on_result", "DENIED"]
