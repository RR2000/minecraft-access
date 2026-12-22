"""Panel. Admin: everything. Approvers: requests and who is online, nothing else."""
import re

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import db, directory, game, notify, plugin_api, service
from .security import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")
ADMIN = ("admin",)
BOTH = ("admin", "approver")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")


def cfg():
    return current_app.config["MC"]


def note(key, **kw):
    """A notice for the next page, in the language of whoever is using the panel."""
    flash(g.t[key].format(**kw), "raw")


def alarms():
    t, out = g.t, []
    proxy = db.one("SELECT now() - updated_at > interval '3 minutes' AS silent FROM worlds WHERE name = '_proxy'")
    if proxy is None:
        out.append(t["a_alarm_never"])
    elif proxy["silent"]:
        out.append(t["a_alarm_silent"])
    # a message to a player who left or a console command that failed is shown in the console, not an alarm
    failed = db.one("SELECT count(*) AS n FROM commands WHERE status = 'failed' AND kind NOT IN ('say', 'console') "
                    "AND closed_at > now() - interval '1 day'")
    if failed["n"]:
        out.append(t["a_alarm_failed"].format(n=failed["n"]))
    stuck = db.one("SELECT count(*) AS n FROM commands WHERE status IN ('new', 'taken') "
                   "AND created_at < now() - interval '5 minutes'")
    if stuck["n"]:
        out.append(t["a_alarm_stuck"].format(n=stuck["n"]))
    b = plugin_api.bursts()
    if b:
        out.append(t["a_alarm_burst"].format(n=b[0]["n"], by=b[0]["by"]))
    return out


@bp.get("/")
@role_required(*BOTH)
def summary():
    if g.user["role"] != "admin":
        return redirect(url_for("admin.requests"))
    counts = db.one("""SELECT (SELECT count(*) FROM requests WHERE status = 'pending') AS pending,
                              (SELECT count(*) FROM online) AS online,
                              (SELECT count(*) FROM worlds WHERE name <> '_proxy' AND status = 'online') AS worlds,
                              (SELECT count(*) FROM people) AS people,
                              (SELECT count(*) FROM names WHERE status = 'active') AS active,
                              (SELECT count(*) FROM names WHERE status = 'reserved') AS reserved,
                              (SELECT count(*) FROM refused_logins WHERE at > now() - interval '1 day') AS refused""")
    from .views import world_states
    events = db.all_rows("""SELECT e.*, p.name AS person_name FROM events e LEFT JOIN people p ON p.id = e.person_id
                             ORDER BY e.id DESC LIMIT 8""")
    return render_template("admin/summary.html", c=counts, alarms=alarms(), st=world_states(), events=events)


# ------------------------------------------------------------------------------------------- requests
@bp.get("/requests")
@role_required(*BOTH)
def requests():
    pending = db.all_rows("""SELECT r.*, n.name, n.premium, p.name AS person_name, p.email, p.note,
                                    (SELECT string_agg(o.name, ', ' ORDER BY o.name) FROM names o
                                      WHERE o.person_id = r.person_id AND o.id <> r.name_id) AS others
                               FROM requests r JOIN names n ON n.id = r.name_id JOIN people p ON p.id = r.person_id
                              WHERE r.status = 'pending' ORDER BY r.created_at""")
    closed = db.all_rows("""SELECT r.*, n.name, a.email AS dec_email, dp.name AS dec_name
                              FROM requests r JOIN names n ON n.id = r.name_id
                              LEFT JOIN approvers a ON a.id = r.decided_by LEFT JOIN people dp ON dp.id = a.person_id
                             WHERE r.status <> 'pending' ORDER BY r.decided_at DESC NULLS LAST LIMIT 30""")
    return render_template("admin/requests.html", pending=pending, closed=closed, label=service.decider_label)


@bp.post("/requests/<int:rid>")
@role_required(*BOTH)
def request_decide(rid):
    outcome = request.form.get("decision")
    if outcome not in ("approved", "rejected"):
        abort(400)
    closed, r = service.decide(rid, g.user["approver_id"], outcome)
    if r is None:
        abort(404)
    if closed:
        note("f_decided", name=r["name"], state=g.t["req_state"][outcome])
    else:
        note("f_already", name=r["name"], state=g.t["req_state"][r["status"]], who=service.decider_label(r))
    return redirect(url_for("admin.requests"))


# ------------------------------------------------------------------------------------------- online
@bp.get("/online")
@role_required(*BOTH)
def online():
    rows = db.all_rows("""SELECT o.*, n.id AS name_id, n.premium, n.status, p.id AS person_id, p.name AS person_name
                            FROM online o LEFT JOIN names n ON lower(n.name) = lower(o.name)
                            LEFT JOIN people p ON p.id = n.person_id ORDER BY o.world NULLS FIRST, o.name""")
    return render_template("admin/online.html", rows=rows)


@bp.post("/online/<action>")
@role_required(*ADMIN)
def online_action(action):
    name = request.form.get("name", "")
    if action not in ("kick", "ban") or not game.valid_name(name):
        abort(400)
    reason = " ".join(request.form.get("reason", "").split())[:120]
    with db.tx() as cur:
        if action == "ban":
            cur.execute("UPDATE names SET status = 'suspended' WHERE lower(name) = lower(%s)", (name,))
        service.enqueue(cur, "kick", {"name": name, "reason": reason or None}, g.user["id"])
        db.event(cur, action, g.user["id"], name)
    note("f_banned" if action == "ban" else "f_kicked", name=name)
    return redirect(url_for("admin.online"))


# ------------------------------------------------------------------------------------------- people and names
@bp.get("/people")
@role_required(*ADMIN)
def people():
    q = request.args.get("q", "").strip()[:80]
    like = f"%{q.lower()}%"
    rows = db.all_rows("""SELECT p.*, a.role,
                                 (SELECT json_agg(json_build_object('id', n.id, 'name', n.name, 'status', n.status)
                                                  ORDER BY n.name) FROM names n WHERE n.person_id = p.id) AS names
                            FROM people p LEFT JOIN approvers a ON a.person_id = p.id
                           WHERE %s = '' OR lower(coalesce(p.name, '')) LIKE %s OR lower(coalesce(p.email, '')) LIKE %s
                              OR EXISTS (SELECT 1 FROM names n WHERE n.person_id = p.id AND lower(n.name) LIKE %s)
                           ORDER BY p.last_login DESC NULLS LAST LIMIT 200""", (q, like, like, like))
    unowned = db.all_rows("SELECT * FROM names WHERE person_id IS NULL ORDER BY lower(name)")
    return render_template("admin/people.html", rows=rows, q=q, unowned=unowned, sync=directory.enabled(cfg()))


@bp.post("/people/names")
@role_required(*ADMIN)
def refresh_names():
    """Names follow Zitadel: read them all now (the background does it every MC_NAME_SYNC_MINUTES)."""
    if not directory.enabled(cfg()):
        abort(404)
    try:
        checked, changed, missing = service.sync_names()
    except directory.Unavailable:
        note("f_sync_unavailable")
    else:
        note("f_synced", checked=checked, changed=changed, missing=missing)
    return redirect(url_for("admin.people"))


@bp.post("/people/<int:pid>/name")
@role_required(*ADMIN)
def refresh_name(pid):
    person_or_404(pid)
    if not directory.enabled(cfg()):
        abort(404)
    try:
        _, changed, missing = service.sync_names(pid)
    except directory.Unavailable:
        note("f_sync_unavailable")
    else:
        note("f_sync_missing" if missing else ("f_sync_changed" if changed else "f_sync_same"))
    return redirect(url_for("admin.person", pid=pid))


@bp.post("/reserve")
@role_required(*ADMIN)
def reserve():
    names = [x for x in re.split(r"[\s,;]+", request.form.get("names", "")) if x][:200]
    bad = [x for x in names if not game.valid_name(x)]
    if bad:
        note("f_invalid_names", names=", ".join(bad[:10]))
        return redirect(url_for("admin.people"))
    added, updated, unchanged = service.reserve_names(names, request.form.get("premium") == "1", by=g.user["id"])
    note("f_reserved", added=added, updated=updated, existing=unchanged)
    return redirect(url_for("admin.people"))


def person_or_404(pid):
    p = db.one("SELECT p.*, a.role FROM people p LEFT JOIN approvers a ON a.person_id = p.id WHERE p.id = %s", (pid,))
    if not p:
        abort(404)
    return p


@bp.get("/people/<int:pid>")
@role_required(*ADMIN)
def person(pid):
    p = person_or_404(pid)
    names = db.all_rows("""SELECT n.*, j.name AS linked_name, b.name AS bedrock_name FROM names n
                            LEFT JOIN names j ON j.id = n.linked_to LEFT JOIN names b ON b.linked_to = n.id
                           WHERE n.person_id = %s ORDER BY lower(n.name)""", (pid,))
    reqs = db.all_rows("""SELECT r.*, n.name FROM requests r JOIN names n ON n.id = r.name_id
                           WHERE r.person_id = %s ORDER BY r.id DESC LIMIT 20""", (pid,))
    return render_template("admin/person.html", p=p, names=names, reqs=reqs, reset=request.args.get("reset"),
                           sync=directory.enabled(cfg()))


@bp.post("/people/<int:pid>/note")
@role_required(*ADMIN)
def person_note(pid):
    person_or_404(pid)
    text = " ".join(request.form.get("note", "").split())[:300] or None
    with db.tx() as cur:
        cur.execute("UPDATE people SET note = %s WHERE id = %s", (text, pid))
        db.event(cur, "note", g.user["id"], None, person=pid)
    note("f_note")
    return redirect(url_for("admin.person", pid=pid))


@bp.post("/names/<int:nid>/<action>")
@role_required(*ADMIN)
def name_action(nid, action):
    n = db.one("SELECT * FROM names WHERE id = %s", (nid,))
    if not n:
        abort(404)
    back = url_for("admin.person", pid=n["person_id"]) if n["person_id"] else url_for("admin.people")
    if action == "separate":
        # a Bedrock name that plays as a Java one becomes a player of its own again (the plugin hears of it)
        if service.unlink_bedrock(nid, g.user["id"]) is None:
            abort(400)
        note("f_name_done", name=n["name"], action=action)
        return redirect(back)
    with db.tx() as cur:
        if action == "suspend" and n["status"] == "active":
            cur.execute("UPDATE names SET status = 'suspended' WHERE id = %s", (nid,))
            service.enqueue(cur, "kick", {"name": n["name"], "reason": None}, g.user["id"])
        elif action == "reactivate" and n["status"] == "suspended" and n["person_id"]:
            cur.execute("UPDATE names SET status = 'active' WHERE id = %s", (nid,))
        elif action == "unlink" and n["person_id"]:
            cur.execute("UPDATE requests SET status = 'cancelled', decided_at = now() "
                        "WHERE name_id = %s AND status = 'pending'", (nid,))
            cur.execute("""UPDATE names SET status = 'reserved', person_id = NULL, password_hash = NULL,
                                  operator = false WHERE id = %s""", (nid,))
            service.enqueue(cur, "kick", {"name": n["name"], "reason": None}, g.user["id"])
        elif action == "operator" and n["status"] == "active":
            cur.execute("UPDATE names SET operator = NOT operator WHERE id = %s", (nid,))
        elif action == "release" and n["person_id"] is None and n["status"] == "reserved":
            cur.execute("UPDATE names SET status = 'rejected' WHERE id = %s", (nid,))
        elif action == "reset" and not n["premium"] and n["person_id"] and n["status"] in ("active", "suspended"):
            pass
        else:
            abort(400)
        db.event(cur, "name_" + action, g.user["id"], n["name"])
    if action == "reset":
        link = service.reset_link(n)
        owner = db.one("SELECT email, lang FROM people WHERE id = %s", (n["person_id"],))
        t = service.texts(owner["lang"])
        notify.mail(cfg(), owner["email"], t["mail_reset_subject"].format(name=n["name"]),
                    t["mail_reset"].format(name=n["name"], link=link))
        return redirect(url_for("admin.person", pid=n["person_id"], reset=link))
    note("f_name_done", name=n["name"], action=action)
    return redirect(back)


@bp.route("/people/<int:pid>/merge", methods=["GET", "POST"])
@role_required(*ADMIN)
def merge(pid):
    """Moves names and requests of person `pid` to another person, then deletes `pid`."""
    src = person_or_404(pid)
    target_id = request.values.get("into", type=int)
    target = person_or_404(target_id) if target_id else None
    if target and target["id"] == src["id"]:
        abort(400)
    if request.method == "POST" and target and request.form.get("confirm") == "1":
        with db.tx() as cur:
            cur.execute("UPDATE names SET person_id = %s WHERE person_id = %s", (target["id"], src["id"]))
            cur.execute("UPDATE requests SET person_id = %s WHERE person_id = %s", (target["id"], src["id"]))
            if src["role"] and not target["role"]:
                cur.execute("UPDATE approvers SET person_id = %s WHERE person_id = %s", (target["id"], src["id"]))
            cur.execute("UPDATE people SET note = COALESCE(note, %s) WHERE id = %s", (src["note"], target["id"]))
            from .world_settings import merge_people
            merge_people(cur, src["id"], target["id"])
            cur.execute("DELETE FROM people WHERE id = %s", (src["id"],))
            db.event(cur, "people_merged", g.user["id"], None, source=src["id"], target=target["id"])
        note("f_merged")
        return redirect(url_for("admin.person", pid=target["id"]))
    candidates = db.all_rows("SELECT id, name, email FROM people WHERE id <> %s ORDER BY lower(coalesce(name, email))",
                             (pid,))
    names = db.all_rows("SELECT name, status FROM names WHERE person_id = %s ORDER BY name", (pid,))
    return render_template("admin/merge.html", p=src, target=target, candidates=candidates, names=names)


# ------------------------------------------------------------------------------------------- worlds
@bp.get("/worlds")
@role_required(*ADMIN)
def worlds():
    from .views import world_states
    from .world_settings import owners_by_world
    recent = db.all_rows("SELECT * FROM commands WHERE kind IN ('wake', 'sleep', 'backup') ORDER BY id DESC LIMIT 15")
    people = db.all_rows("SELECT id, name FROM people ORDER BY lower(coalesce(name, '')), id")
    return render_template("admin/worlds.html", st=world_states(), recent=recent, owners=owners_by_world(),
                           people=people)


WORLD_ACTIONS = ("wake", "sleep", "backup")


def queue_world_action(world, action, person_id, **event):
    """Wake, put to sleep or back up a world through the command queue (the panel's buttons and the API, api.py).
    Returns the command id; ValueError for an unknown world or action."""
    from .views import WORLDS
    if action not in WORLD_ACTIONS or world not in {w["name"] for w in WORLDS}:
        raise ValueError(action)
    with db.tx() as cur:
        cid = service.enqueue(cur, action, {"world": world}, person_id)
        db.event(cur, "world_" + action, person_id, None, world=world, **event)
    return cid


@bp.post("/worlds/<world>/<action>")
@role_required(*ADMIN)
def world_action(world, action):
    try:
        queue_world_action(world, action, g.user["id"])
    except ValueError:
        abort(400)
    note("f_world_cmd", world=world, action=g.t["a_" + action])
    return redirect(url_for("admin.worlds"))


# ------------------------------------------------------------------------------------------- security and log
@bp.get("/security")
@role_required(*ADMIN)
def security():
    recent = db.all_rows("SELECT * FROM refused_logins ORDER BY id DESC LIMIT 100")
    by_reason = db.all_rows("""SELECT reason, count(*) AS n FROM refused_logins WHERE at > now() - interval '7 days'
                               GROUP BY reason ORDER BY n DESC""")
    return render_template("admin/security.html", recent=recent, by_reason=by_reason, bursts=plugin_api.bursts(60),
                           ha=bool(cfg()["HA_WEBHOOK_ID"]), threshold=cfg()["BURST_THRESHOLD"])


@bp.post("/security/test")
@role_required(*ADMIN)
def security_test():
    ok = notify.home_assistant(cfg(), {"title": "Minecraft: test alarm", "message": "Test from the panel.",
                                       "link": cfg()["BASE_URL"] + "/admin/security"})
    note("f_ha_sent" if ok else "f_ha_off")
    return redirect(url_for("admin.security"))


@bp.get("/log")
@role_required(*ADMIN)
def log_page():
    name = request.args.get("name", "").strip()
    if name and game.valid_name(name):
        rows = db.all_rows("""SELECT e.*, p.name AS person_name FROM events e LEFT JOIN people p ON p.id = e.person_id
                               WHERE lower(e.name) = lower(%s) ORDER BY e.id DESC LIMIT 300""", (name,))
    else:
        name = ""
        rows = db.all_rows("""SELECT e.*, p.name AS person_name FROM events e LEFT JOIN people p ON p.id = e.person_id
                               ORDER BY e.id DESC LIMIT 300""")
    return render_template("admin/log.html", events=rows, name=name)


# ------------------------------------------------------------------------------------------- approvers
@bp.get("/approvers")
@role_required(*ADMIN)
def approvers():
    return render_template("admin/approvers.html", rows=service.approvers())


@bp.post("/approvers")
@role_required(*ADMIN)
def approver_add():
    email = request.form.get("email", "").strip()
    if not EMAIL_RE.match(email):
        note("f_bad_email")
        return redirect(url_for("admin.approvers"))
    with db.tx() as cur:
        cur.execute("""INSERT INTO approvers (email, role, added_by) VALUES (%s, 'approver', %s)
                       ON CONFLICT ((lower(email))) DO NOTHING RETURNING id""", (email, g.user["id"]))
        added = cur.fetchone()
        if added:
            # already a person with this verified e-mail: bind now
            cur.execute("""UPDATE approvers a SET person_id = p.id FROM people p
                            WHERE a.id = %s AND lower(p.email) = lower(%s) AND p.email_verified
                              AND NOT EXISTS (SELECT 1 FROM approvers x WHERE x.person_id = p.id)""",
                        (added["id"], email))
            db.event(cur, "approver_added", g.user["id"], None, approver=added["id"])
    if not added:
        note("f_approver_exists")
        return redirect(url_for("admin.approvers"))
    # the language of the invitee is not known yet: English, then Italian
    link = f"{cfg()['BASE_URL']}/login?next=/admin/requests"
    en, it = service.texts("en"), service.texts("it")
    notify.mail(cfg(), email, f"{en['mail_invite_subject']} / {it['mail_invite_subject']}",
                en["mail_invite"].format(email=email, link=link) + "\n----\n\n"
                + it["mail_invite"].format(email=email, link=link))
    note("f_approver_added", email=email)
    return redirect(url_for("admin.approvers"))


@bp.post("/approvers/<int:aid>/remove")
@role_required(*ADMIN)
def approver_remove(aid):
    with db.tx() as cur:
        cur.execute("DELETE FROM approvers WHERE id = %s AND role = 'approver' RETURNING id", (aid,))
        if not cur.fetchone():
            abort(400)
        db.event(cur, "approver_removed", g.user["id"], None, approver=aid)
    note("f_approver_removed")
    return redirect(url_for("admin.approvers"))
