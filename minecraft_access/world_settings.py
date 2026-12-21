"""World settings managed by the players (README, "World settings"; #15).

The admin names the owners of a world (panel, Worlds). Owners and the admin see the world's Settings page and ask for
a change of the few settings ferraglia allows (its whitelist); the admin can lock any setting of any world. The app
never touches the game: it keeps who asked what (world_setting_changes) and answers two host commands of ferraglia,
run by its scheduled workflow minecraft-world-settings through the maintenance key:

    docker exec <minecraft_web> flask --app minecraft_access.wsgi world-settings pending
        the pending changes as JSON ({"changes": [{"id", "world", "setting", "value"}]}): settings, never people
    docker exec -i <minecraft_web> flask --app minecraft_access.wsgi world-settings report < REPORT.json
        what ferraglia did with them ({"test", "commit", "results": [{"id", "result", "reason"}]})

What the page shows as the value of a setting, and whether the world already has it, comes from ferraglia's file
(MC_WORLD_SETTINGS_FILE, next to versions.json in the read-only folder): whitelist, values, what each world got at its
last start ("applied"), "game": false on develop (no world there, the test site)."""
import json
import re
import sys
from datetime import datetime, timedelta, timezone

import click
from flask import abort, current_app, flash, g, redirect, render_template, request, url_for

from . import db, notify
from .admin import ADMIN, bp as admin_bp, note
from .security import limit, login_required, role_required
from .versions import load, parse_time
from .views import WORLDS, bp as web_bp

STALE_AFTER = timedelta(hours=2)        # the workflow writes the file every 10 minutes
SETTING_RE = re.compile(r"^[a-z_]{1,40}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")
RESULTS = {"committed", "unchanged", "checked", "rejected"}
PILL = {"applied": "online", "waiting": "starting", "requested": "requested", "test": "asleep"}
TITLES = {w["name"]: w["title"] for w in WORLDS}


def cfg():
    return current_app.config["MC"]


def world_or_404(world):
    if world not in TITLES:
        abort(404)
    return {"name": world, "title": TITLES[world]}


# ------------------------------------------------------------------------------------------- ferraglia's file
def data():
    """ferraglia's file, or None (missing, too big, not JSON: the page says the settings are not available)."""
    d = load(cfg()["WORLD_SETTINGS_FILE"])
    return d if d is not None and isinstance(d.get("worlds"), dict) and isinstance(d.get("whitelist"), dict) else None


def key(value):
    """Form and text key of a value: booleans as on/off, the rest as it is."""
    return ("on" if value else "off") if isinstance(value, bool) else str(value)


def specs(d, world):
    """The settings the owners of `world` manage, in the whitelist's order: [{"name", "choices", "value"}], or None
    when the file does not know the world."""
    w = (d or {}).get("worlds", {}).get(world) if d else None
    if not isinstance(w, dict) or not isinstance(w.get("values"), dict):
        return None
    out = []
    for name, spec in d["whitelist"].items():
        if not SETTING_RE.match(name) or not isinstance(spec, dict) or name not in w["values"]:
            continue
        if spec.get("type") == "bool":
            choices = [True, False]
        elif spec.get("type") == "choice":
            choices = [v for v in spec.get("values") or [] if isinstance(v, str)]
        else:
            continue
        out.append({"name": name, "choices": choices, "value": w["values"][name]})
    return out


def parse(spec, raw):
    """The value of a form field for this setting, or None when it is not one of its choices."""
    for c in spec["choices"]:
        if key(c) == raw:
            return c
    return None


# ------------------------------------------------------------------------------------------- who may do what
def owners(world):
    return db.all_rows("""SELECT o.person_id, p.name FROM world_owners o JOIN people p ON p.id = o.person_id
                           WHERE o.world = %s ORDER BY lower(coalesce(p.name, '')), o.person_id""", (world,))


def owned(person_id):
    """Worlds the person looks after, in the order of worlds.json."""
    mine = {r["world"] for r in db.all_rows("SELECT world FROM world_owners WHERE person_id = %s", (person_id,))}
    return [{"name": w["name"], "title": w["title"]} for w in WORLDS if w["name"] in mine]


def is_admin():
    return g.user["role"] == "admin"


def may_manage(world):
    if is_admin():
        return True
    return db.one("SELECT 1 AS ok FROM world_owners WHERE world = %s AND person_id = %s",
                  (world, g.user["id"])) is not None


def locks(world):
    return {r["setting"] for r in db.all_rows("SELECT setting FROM world_setting_locks WHERE world = %s", (world,))}


def tell_raoul(title, message, world):
    """Home Assistant webhook (English, as every notification to Raoul)."""
    label = cfg()["ENV_LABEL"]
    notify.home_assistant(cfg(), {"title": f"Minecraft{' (' + label + ')' if label else ''}: {title}",
                                  "message": message, "link": f"{cfg()['BASE_URL']}/worlds/{world}/settings",
                                  "level": "info", "tag": "minecraft-world-settings"})


# ------------------------------------------------------------------------------------------- Settings page
def rows_for(d, world):
    """What the page shows per setting: value now, its state, a pending change, the lock."""
    s = specs(d, world)
    if s is None:
        return None
    w = d["worlds"][world]
    applied = w.get("applied") if isinstance(w.get("applied"), dict) else None
    game = d.get("game") is True
    generated = parse_time(d.get("generated_at"))
    pending = {r["setting"]: r for r in db.all_rows(
        """SELECT c.*, p.name AS who FROM world_setting_changes c LEFT JOIN people p ON p.id = c.requested_by
            WHERE c.world = %s AND c.status = 'pending'""", (world,))}
    # committed after the file was written: the file does not know it yet, the page does
    fresh = {r["setting"]: r for r in db.all_rows(
        """SELECT DISTINCT ON (setting) setting, value, closed_at FROM world_setting_changes
            WHERE world = %s AND status = 'committed' ORDER BY setting, closed_at DESC""", (world,))}
    locked = locks(world)
    t = g.t
    out = []
    for spec in s:
        name, value, newer = spec["name"], spec["value"], False
        c = fresh.get(name)
        if c and generated and c["closed_at"] > generated and c["value"] in spec["choices"]:
            value, newer = c["value"], True
        p = pending.get(name)
        if p:
            state = "requested"
        elif not game:
            state = "test"
        elif not newer and applied is not None and applied.get(name) == value:
            state = "applied"
        else:
            state = "waiting"
        values = t["ws_values"]
        out.append({"name": name, "label": t["ws_settings"].get(name, name),
                    "hint": t["ws_setting_hint"].get(name, ""), "value": value,
                    "value_label": values.get(key(value), key(value)), "state": state, "pill": PILL[state],
                    "pending": p, "pending_label": values.get(key(p["value"]), key(p["value"])) if p else None,
                    "selected": key(p["value"] if p else value), "locked": name in locked,
                    "can_change": is_admin() or name not in locked,
                    "choices": [{"key": key(v), "label": values.get(key(v), key(v))} for v in spec["choices"]]})
    return out


def history(world, n=50):
    return db.all_rows("""SELECT c.*, p.name AS who, cp.name AS closer FROM world_setting_changes c
                            LEFT JOIN people p ON p.id = c.requested_by LEFT JOIN people cp ON cp.id = c.closed_by
                           WHERE c.world = %s ORDER BY c.id DESC LIMIT %s""", (world, n))


@web_bp.get("/worlds/<world>/settings")
@login_required
def world_settings(world):
    w = world_or_404(world)
    if not may_manage(world):
        abort(404)                  # the page does not exist for the others
    d = data()
    generated = parse_time(d.get("generated_at")) if d else None
    stale = d is not None and (generated is None or datetime.now(timezone.utc) - generated > STALE_AFTER)
    values = g.t["ws_values"]
    return render_template("world_settings.html", w=w, rows=rows_for(d, world) if d else None, generated=generated,
                           stale=stale, test=d is not None and d.get("game") is not True,
                           owners=[o["name"] or f"#{o['person_id']}" for o in owners(world)],
                           history=history(world), label=lambda v: values.get(key(v), key(v)), admin=is_admin())


@web_bp.post("/worlds/<world>/settings/<setting>")
@login_required
def world_setting_change(world, setting):
    w = world_or_404(world)
    if not may_manage(world):
        abort(404)
    limit("world_settings", 30, 600)
    back = redirect(url_for("web.world_settings", world=world) + f"#s-{setting}")
    d = data()
    spec = next((s for s in specs(d, world) or [] if s["name"] == setting), None) if d else None
    if spec is None:
        flash("f_ws_not_available")
        return back
    value = parse(spec, request.form.get("value", ""))
    if value is None:
        abort(400)
    if setting in locks(world) and not is_admin():
        flash("f_ws_locked")
        return back
    current = next(r for r in rows_for(d, world) if r["name"] == setting)["value"]
    with db.tx() as cur:
        cur.execute("""UPDATE world_setting_changes SET status = 'cancelled', closed_at = now(), closed_by = %s
                        WHERE world = %s AND setting = %s AND status = 'pending' RETURNING id""",
                    (g.user["id"], world, setting))
        replaced = cur.fetchone()
        if value == current:
            if replaced:
                db.event(cur, "world_setting_withdrawn", g.user["id"], None, world=world, setting=setting,
                         change=replaced["id"])
            created = None
        else:
            cur.execute("""INSERT INTO world_setting_changes (world, setting, value, requested_by)
                           VALUES (%s, %s, %s, %s) RETURNING id""", (world, setting, db.Jsonb(value), g.user["id"]))
            created = cur.fetchone()["id"]
            db.event(cur, "world_setting_requested", g.user["id"], None, world=world, setting=setting,
                     value=value, change=created)
    if created is None:
        flash("f_ws_withdrawn" if replaced else "f_ws_same")
        return back
    if not is_admin():
        tell_raoul("world setting asked",
                   f"{g.user['name'] or 'An owner'} asked {setting} = {key(value)} on {w['title']}. ferraglia takes it "
                   "within about 10 minutes; the world gets it at its next start with nobody on it.", world)
    flash("f_ws_sent")
    return back


@web_bp.post("/worlds/<world>/settings/changes/<int:cid>/cancel")
@login_required
def world_setting_cancel(world, cid):
    world_or_404(world)
    if not may_manage(world):
        abort(404)
    with db.tx() as cur:
        cur.execute("""UPDATE world_setting_changes SET status = 'cancelled', closed_at = now(), closed_by = %s
                        WHERE id = %s AND world = %s AND status = 'pending' RETURNING setting""",
                    (g.user["id"], cid, world))
        row = cur.fetchone()
        if row is None:
            abort(400)              # already taken by ferraglia, or not this world's
        if row["setting"] in locks(world) and not is_admin():
            abort(400)
        db.event(cur, "world_setting_withdrawn", g.user["id"], None, world=world, setting=row["setting"], change=cid)
    flash("f_ws_withdrawn")
    return redirect(url_for("web.world_settings", world=world) + f"#s-{row['setting']}")


# ------------------------------------------------------------------------------------------- panel (admin)
@admin_bp.post("/world-settings/<world>/<setting>/<action>")
@role_required(*ADMIN)
def world_setting_lock(world, setting, action):
    world_or_404(world)
    if action not in ("lock", "unlock") or not SETTING_RE.match(setting):
        abort(400)
    with db.tx() as cur:
        if action == "lock":
            cur.execute("""INSERT INTO world_setting_locks (world, setting, locked_by) VALUES (%s, %s, %s)
                           ON CONFLICT DO NOTHING""", (world, setting, g.user["id"]))
            # an owner's change waiting for ferraglia goes away with the lock
            cur.execute("""UPDATE world_setting_changes c SET status = 'cancelled', closed_at = now(), closed_by = %s
                            WHERE c.world = %s AND c.setting = %s AND c.status = 'pending'
                              AND NOT EXISTS (SELECT 1 FROM approvers a WHERE a.person_id = c.requested_by
                                                                          AND a.role = 'admin')""",
                        (g.user["id"], world, setting))
        else:
            cur.execute("DELETE FROM world_setting_locks WHERE world = %s AND setting = %s", (world, setting))
        db.event(cur, "world_setting_" + action, g.user["id"], None, world=world, setting=setting)
    flash("f_ws_lock_done" if action == "lock" else "f_ws_unlock_done")
    return redirect(url_for("web.world_settings", world=world) + f"#s-{setting}")


@admin_bp.post("/world-owners/<world>")
@role_required(*ADMIN)
def world_owner_add(world):
    w = world_or_404(world)
    pid = request.form.get("person", type=int)
    p = db.one("SELECT id, name FROM people WHERE id = %s", (pid,)) if pid else None
    if p is None:
        abort(400)
    name = p["name"] or f"#{p['id']}"
    with db.tx() as cur:
        cur.execute("""INSERT INTO world_owners (world, person_id, added_by) VALUES (%s, %s, %s)
                       ON CONFLICT DO NOTHING RETURNING person_id""", (world, p["id"], g.user["id"]))
        added = cur.fetchone()
        if added:
            db.event(cur, "world_owner_added", g.user["id"], None, world=world, person=p["id"])
    note("f_ws_owner_added" if added else "f_ws_owner_exists", name=name, world=w["title"])
    return redirect(url_for("admin.worlds") + f"#w-{world}")


@admin_bp.post("/world-owners/<world>/<int:pid>/remove")
@role_required(*ADMIN)
def world_owner_remove(world, pid):
    w = world_or_404(world)
    with db.tx() as cur:
        cur.execute("""DELETE FROM world_owners o USING people p WHERE o.world = %s AND o.person_id = %s
                        AND p.id = o.person_id RETURNING p.name""", (world, pid))
        row = cur.fetchone()
        if row is None:
            abort(400)
        db.event(cur, "world_owner_removed", g.user["id"], None, world=world, person=pid)
    note("f_ws_owner_removed", name=row["name"] or f"#{pid}", world=w["title"])
    return redirect(url_for("admin.worlds") + f"#w-{world}")


def owners_by_world():
    out = {w["name"]: [] for w in WORLDS}
    for r in db.all_rows("""SELECT o.world, o.person_id, p.name FROM world_owners o JOIN people p ON p.id = o.person_id
                             ORDER BY lower(coalesce(p.name, '')), o.person_id"""):
        out.setdefault(r["world"], []).append(r)
    return out


def merge_people(cur, src, target):
    """Merging two people (panel): the worlds and the changes of `src` go to `target`."""
    cur.execute("""INSERT INTO world_owners (world, person_id, added_at, added_by)
                   SELECT world, %s, added_at, added_by FROM world_owners WHERE person_id = %s
                   ON CONFLICT DO NOTHING""", (target, src))
    for table, column in (("world_owners", "added_by"), ("world_setting_locks", "locked_by"),
                          ("world_setting_changes", "requested_by"), ("world_setting_changes", "closed_by")):
        cur.execute(f"UPDATE {table} SET {column} = %s WHERE {column} = %s", (target, src))


def difficulties():
    """Difficulty of each world from ferraglia's file (home page), {} without the file."""
    d = data()
    if d is None:
        return {}
    return {w: v["values"]["difficulty"] for w, v in d["worlds"].items()
            if isinstance(v, dict) and isinstance(v.get("values"), dict)
            and isinstance(v["values"].get("difficulty"), str)}


# ------------------------------------------------------------------------------------------- host commands
def pending():
    return [{"id": r["id"], "world": r["world"], "setting": r["setting"], "value": r["value"]}
            for r in db.all_rows("SELECT id, world, setting, value FROM world_setting_changes "
                                 "WHERE status = 'pending' ORDER BY id")]


def report(doc):
    """ferraglia's answer. committed / unchanged: the value is in ferraglia (a change withdrawn meanwhile is committed
    all the same: git is the truth); checked (test site) and rejected: only changes still pending.
    Returns the counts."""
    if not isinstance(doc, dict) or not isinstance(doc.get("results"), list) or len(doc["results"]) > 500:
        raise ValueError("not a report of ferraglia")
    sha = doc.get("commit") if isinstance(doc.get("commit"), str) and COMMIT_RE.match(doc["commit"]) else None
    counts = {"committed": 0, "checked": 0, "rejected": 0, "ignored": 0}
    refused = []
    with db.tx() as cur:
        for r in doc["results"]:
            cid = r.get("id") if isinstance(r, dict) else None
            result = r.get("result") if isinstance(r, dict) else None
            if not isinstance(cid, int) or isinstance(cid, bool) or result not in RESULTS:
                counts["ignored"] += 1
                continue
            if result in ("committed", "unchanged"):
                cur.execute("""UPDATE world_setting_changes SET status = 'committed', closed_at = now(),
                                      closed_by = NULL, commit_sha = %s
                                WHERE id = %s AND status IN ('pending', 'cancelled') RETURNING *""", (sha, cid))
                status = "committed"
            else:
                reason = (str(r.get("reason") or "")[:300] or None) if result == "rejected" else None
                cur.execute("""UPDATE world_setting_changes SET status = %s, closed_at = now(), reason = %s
                                WHERE id = %s AND status = 'pending' RETURNING *""", (result, reason, cid))
                status = result
            row = cur.fetchone()
            if row is None:
                counts["ignored"] += 1
                continue
            counts[status] += 1
            db.event(cur, "world_setting_" + status, None, None, world=row["world"], setting=row["setting"],
                     value=row["value"], change=cid)
            if status == "rejected":
                refused.append(row)
    for row in refused:
        tell_raoul("world setting refused",
                   f"ferraglia refused {row['setting']} = {key(row['value'])} on {TITLES.get(row['world'], row['world'])}"
                   f": {row['reason'] or 'no reason given'}.", row["world"])
    return counts


def register(app):
    @app.cli.group("world-settings")
    def group():
        """World settings of the owners, for the workflow minecraft-world-settings of ferraglia."""

    @group.command("pending")
    def pending_cmd():
        """The pending changes as JSON (settings and worlds, never people)."""
        click.echo(json.dumps({"changes": pending()}, separators=(",", ":")))

    @group.command("report")
    def report_cmd():
        """Reads ferraglia's report (JSON, stdin) and closes the changes."""
        text = sys.stdin.read(65537)
        if len(text) > 65536:
            raise click.ClickException("report too big")
        try:
            counts = report(json.loads(text))
        except ValueError as e:
            raise click.ClickException(str(e) or "not JSON") from None
        click.echo("WORLD_SETTINGS " + " ".join(f"{k}={v}" for k, v in counts.items()))
