"""What the pages do to the data: people, names, requests, decisions, commands for the plugin."""
import logging

from flask import current_app

from . import db, directory, game, notify
from .db import Jsonb
from .texts import TEXTS

log = logging.getLogger("minecraft_access")

DECIDE_TTL = 7 * 86400
RESET_TTL = 24 * 3600


def cfg():
    return current_app.config["MC"]


def texts(lang):
    return TEXTS.get(lang or "en", TEXTS["en"])


# ------------------------------------------------------------------------------------------- people
def sign_in(claims, lang):
    """Creates or updates the person of this Zitadel subject; binds approver rows by verified e-mail."""
    email = claims["email"] if claims["email_verified"] else None
    with db.tx() as cur:
        cur.execute(
            """INSERT INTO people (sub, email, email_verified, name, lang, last_login, name_synced_at)
               VALUES (%(sub)s, %(email)s, %(ver)s, %(name)s, %(lang)s, now(), now())
               ON CONFLICT (sub) DO UPDATE SET email = EXCLUDED.email, email_verified = EXCLUDED.email_verified,
                   name = COALESCE(EXCLUDED.name, people.name), lang = EXCLUDED.lang, last_login = now(),
                   name_synced_at = now()
               RETURNING id, (xmax = 0) AS created""",
            {"sub": claims["sub"], "email": claims["email"], "ver": claims["email_verified"], "name": claims["name"],
             "lang": lang})
        p = cur.fetchone()
        if email:
            if email.lower() in cfg()["ADMIN_EMAILS"]:
                cur.execute("""INSERT INTO approvers (email, role) VALUES (%s, 'admin')
                               ON CONFLICT ((lower(email))) DO UPDATE SET role = 'admin'""", (email,))
            cur.execute("""UPDATE approvers SET person_id = %s
                            WHERE lower(email) = lower(%s) AND person_id IS NULL
                              AND NOT EXISTS (SELECT 1 FROM approvers WHERE person_id = %s)
                        RETURNING role""", (p["id"], email, p["id"]))
            bound = cur.fetchone()
            if bound:
                db.event(cur, "approver_bound", p["id"], role=bound["role"])
        if p["created"]:
            db.event(cur, "person_created", p["id"])
        db.event(cur, "sign_in", p["id"])
    return p["id"]


def sync_names(person_id=None):
    """Names follow Zitadel: reads the current name of every person (or of one) and updates people.name.
    Returns (checked, changed, missing); missing = not found in Zitadel (deleted, or outside what the machine user may
    read): their name stays as it is. Raises directory.Unavailable. The log and the events never hold names."""
    if person_id is None:
        people = db.all_rows("SELECT id, sub, name FROM people")
    else:
        people = db.all_rows("SELECT id, sub, name FROM people WHERE id = %s", (person_id,))
    found = directory.names(cfg(), [p["sub"] for p in people])
    changed = 0
    with db.tx() as cur:
        for p in people:
            if p["sub"] not in found:
                continue
            name = found[p["sub"]]
            if name is not None and name != p["name"]:
                cur.execute("UPDATE people SET name = %s, name_synced_at = now() WHERE id = %s", (name, p["id"]))
                db.event(cur, "name_synced", p["id"])
                changed += 1
            else:
                cur.execute("UPDATE people SET name_synced_at = now() WHERE id = %s", (p["id"],))
    missing = len(people) - sum(1 for p in people if p["sub"] in found)
    if person_id is None:
        log.info("name sync: %d people, %d changed, %d not found", len(people), changed, missing)
    return len(people), changed, missing


# ------------------------------------------------------------------------------------------- linking a name
def link_status(user, name):
    """What the link page shows for this person and name before the form:
    free | claim | mine_active | mine_pending | taken | rejected | suspended."""
    n = db.one("SELECT * FROM names WHERE lower(name) = lower(%s)", (name,))
    if n is None:
        return "free"
    mine = n["person_id"] == user["id"]
    if n["status"] == "reserved":
        return "claim"
    if n["status"] == "rejected":
        return "rejected" if mine else "free"
    if not mine:
        return "taken"
    return {"active": "mine_active", "suspended": "suspended"}.get(n["status"], "mine_pending")


def link_name(user, claims, token_hash, password, message):
    """Links the name of a game link to this person. Returns (outcome, request id or None).
    outcome: requested | active | used | taken | rejected | suspended | mine_active | mine_pending"""
    name, premium = claims["name"], claims["premium"] or game.is_bedrock(claims["name"])
    pw_hash = None if premium else game.hash_password(password)
    with db.tx() as cur:
        cur.execute("INSERT INTO used_links (hash, expires_at) VALUES (%s, to_timestamp(%s)) ON CONFLICT DO NOTHING",
                    (token_hash, claims["exp"] + 60))
        if cur.rowcount == 0:
            return "used", None
        cur.execute("SELECT * FROM names WHERE lower(name) = lower(%s) FOR UPDATE", (name,))
        n = cur.fetchone()
        kind = "new"
        if n is None:
            cur.execute("""INSERT INTO names (name, premium, uuid, status, person_id, password_hash)
                           VALUES (%s, %s, %s, 'requested', %s, %s) RETURNING *""",
                        (name, premium, claims["uuid"], user["id"], pw_hash))
            n = cur.fetchone()
        else:
            mine = n["person_id"] == user["id"]
            if n["status"] == "reserved":
                kind = "claim"
            elif n["status"] == "rejected" and not mine:
                pass
            elif not mine:
                return "taken", None
            elif n["status"] == "rejected":
                return "rejected", None
            elif n["status"] == "suspended":
                return "suspended", None
            elif n["status"] == "active":
                return "mine_active", None
            else:
                return "mine_pending", None
            # the spelling follows the game (case), the account type follows the server's check
            # operator set at the reservation survives only the admin's own claim
            cur.execute("""UPDATE names SET name = %s, premium = %s, status = 'requested', person_id = %s,
                                  password_hash = %s, operator = operator AND %s WHERE id = %s RETURNING *""",
                        (name, premium, user["id"], pw_hash, user["role"] == "admin", n["id"]))
            n = cur.fetchone()
        if message:
            cur.execute("UPDATE people SET note = COALESCE(note, %s) WHERE id = %s", (message, user["id"]))
        cur.execute("""INSERT INTO requests (name_id, person_id, kind, message) VALUES (%s, %s, %s, %s)
                       RETURNING id""", (n["id"], user["id"], kind, message or None))
        rid = cur.fetchone()["id"]
        db.event(cur, "request", user["id"], name, kind=kind, premium=premium)
        if user["role"] == "admin":
            # the admin's own names need nobody's approval
            _close(cur, rid, user["approver_id"], "approved")
            outcome = "active"
        else:
            outcome = "requested"
    if outcome == "requested":
        notify_approvers(rid)
    else:
        after_decision(rid, "approved", user["approver_id"])
    return outcome, rid


# ------------------------------------------------------------------------------------------- Bedrock and Java as one player
def bedrock_link_problem(bedrock, java, person_id):
    """None if this person may link the Bedrock name to the Java name, otherwise a text key. Both names must be theirs
    and active (approved: no new name, no new access), the Bedrock one known to the plugin (its Xbox account seen
    online), and neither linked already. Reserved names belong to nobody yet: never linkable."""
    if bedrock is None or java is None or bedrock["person_id"] != person_id or java["person_id"] != person_id:
        return "bl_not_yours"
    if not game.is_bedrock(bedrock["name"]) or game.is_bedrock(java["name"]):
        return "bl_kinds"
    if bedrock["status"] != "active" or java["status"] != "active":
        return "bl_not_active"
    if bedrock["bedrock_id"] is None:
        return "bl_not_seen"
    if bedrock["linked_to"] is not None:
        return "bl_already"
    return None


def link_bedrock(person_id, bedrock_name_id, java_name_id):
    """Links a Bedrock name to a Java name of the same person: from the next join the Bedrock player plays as the Java
    name (same UUID: inventory, position, XP, operator). Returns None when done, otherwise a text key."""
    with db.tx() as cur:
        cur.execute("SELECT * FROM names WHERE id IN (%s, %s) ORDER BY id FOR UPDATE", (bedrock_name_id, java_name_id))
        rows = {r["id"]: r for r in cur.fetchall()}
        bedrock, java = rows.get(bedrock_name_id), rows.get(java_name_id)
        problem = bedrock_link_problem(bedrock, java, person_id)
        if problem is None:
            cur.execute("SELECT 1 FROM names WHERE linked_to = %s", (java_name_id,))
            if cur.fetchone():
                problem = "bl_java_taken"
        if problem:
            return problem
        cur.execute("UPDATE names SET linked_to = %s WHERE id = %s", (java_name_id, bedrock_name_id))
        db.event(cur, "bedrock_linked", person_id, bedrock["name"], java=java["name"])
    return None


def unlink_bedrock(bedrock_name_id, by, owner_id=None):
    """Separates a Bedrock name from its Java name (owner_id: only if it belongs to that person; None = the admin).
    Returns the Java name it was linked to, or None if there was no link."""
    with db.tx() as cur:
        cur.execute("""SELECT b.name, b.person_id, j.name AS java FROM names b JOIN names j ON j.id = b.linked_to
                        WHERE b.id = %s FOR UPDATE OF b""", (bedrock_name_id,))
        r = cur.fetchone()
        if r is None or (owner_id is not None and r["person_id"] != owner_id):
            return None
        cur.execute("UPDATE names SET linked_to = NULL WHERE id = %s", (bedrock_name_id,))
        db.event(cur, "bedrock_unlinked", by, r["name"], java=r["java"])
    return r["java"]


# ------------------------------------------------------------------------------------------- reserved names
def reserve_names(names, premium, operator=False, by=None):
    """Reserves names of the old crew with their account type. premium=False means an offline name: the plugin keeps
    it offline in LibreLogin, so a Microsoft account with the same name is never asked for. A name that already
    exists stays as it is, except a reserved name nobody has claimed yet, whose type (and operator flag) is updated.
    operator: kept when the admin claims the name (their own names need no approval), dropped for anyone else.
    Returns (added, updated, unchanged). The names must be valid (game.valid_name)."""
    added = updated = 0
    with db.tx() as cur:
        for n in names:
            premium_n = premium or game.is_bedrock(n)      # a Bedrock name is never offline: Xbox proves it
            cur.execute("""INSERT INTO names (name, premium, uuid, status, operator) VALUES (%s, %s, %s, 'reserved', %s)
                           ON CONFLICT ((lower(name))) DO NOTHING""",
                        (n, premium_n, game.offline_uuid(n), operator))
            if cur.rowcount:
                added += 1
                continue
            cur.execute("""UPDATE names SET premium = %s, operator = %s
                            WHERE lower(name) = lower(%s) AND status = 'reserved' AND person_id IS NULL
                              AND (premium <> %s OR operator <> %s)""", (premium_n, operator, n, premium_n, operator))
            updated += cur.rowcount
        if added or updated:
            db.event(cur, "names_reserved", by, None, count=added, updated=updated, premium=premium)
    return added, updated, len(names) - added - updated


# ------------------------------------------------------------------------------------------- requests and decisions
def request_row(cur, rid):
    cur.execute("""SELECT r.*, n.name, n.premium, n.status AS name_status, p.name AS person_name, p.email,
                          p.note, p.lang, a.email AS dec_email, dp.name AS dec_name, dp.id AS dec_pid
                     FROM requests r JOIN names n ON n.id = r.name_id JOIN people p ON p.id = r.person_id
                     LEFT JOIN approvers a ON a.id = r.decided_by LEFT JOIN people dp ON dp.id = a.person_id
                    WHERE r.id = %s""", (rid,))
    return cur.fetchone()


def decider_label(r):
    """How a decision is signed: the profile name of the approver, otherwise the part of the e-mail before the @."""
    if r.get("dec_name"):
        return r["dec_name"]
    if r.get("dec_email"):
        return r["dec_email"].split("@")[0]
    return "?"


def _close(cur, rid, approver_id, outcome):
    """Closes a pending request; returns False if somebody else closed it first."""
    cur.execute("""UPDATE requests SET status = %s, decided_at = now(), decided_by = %s
                    WHERE id = %s AND status = 'pending' RETURNING name_id, kind""", (outcome, approver_id, rid))
    r = cur.fetchone()
    if not r:
        return False
    if outcome == "approved":
        cur.execute("UPDATE names SET status = 'active' WHERE id = %s RETURNING name", (r["name_id"],))
        name = cur.fetchone()["name"]
        enqueue(cur, "lobby", {"name": name}, None)
    elif r["kind"] == "claim":
        # the claim is refused: the name stays reserved for whoever really had it
        cur.execute("""UPDATE names SET status = 'reserved', person_id = NULL, password_hash = NULL
                        WHERE id = %s RETURNING name""", (r["name_id"],))
        name = cur.fetchone()["name"]
    else:
        cur.execute("UPDATE names SET status = 'rejected', password_hash = NULL WHERE id = %s RETURNING name",
                    (r["name_id"],))
        name = cur.fetchone()["name"]
    cur.execute("SELECT person_id FROM approvers WHERE id = %s", (approver_id,))
    a = cur.fetchone()
    db.event(cur, "request_" + outcome, a["person_id"] if a else None, name, request=rid)
    return True


def decide(rid, approver_id, outcome):
    """Returns (True, row) if this approver closed it, (False, row) if it was already closed."""
    assert outcome in ("approved", "rejected")
    with db.tx() as cur:
        closed = _close(cur, rid, approver_id, outcome)
        row = request_row(cur, rid)
    if closed:
        after_decision(rid, outcome, approver_id)
    return closed, row


def cancel_request(user_id, rid):
    with db.tx() as cur:
        cur.execute("""UPDATE requests SET status = 'cancelled', decided_at = now()
                        WHERE id = %s AND person_id = %s AND status = 'pending' RETURNING name_id, kind""",
                    (rid, user_id))
        r = cur.fetchone()
        if not r:
            return False
        # a claim goes back to reserved; a new name becomes free again
        status = "reserved" if r["kind"] == "claim" else "rejected"
        cur.execute("""UPDATE names SET status = %s, person_id = NULL, password_hash = NULL
                        WHERE id = %s RETURNING name""", (status, r["name_id"]))
        db.event(cur, "request_cancelled", user_id, cur.fetchone()["name"], request=rid)
    return True


def approvers():
    return db.all_rows("""SELECT a.id, a.email, a.role, a.person_id, p.name, p.email AS p_email, p.lang
                            FROM approvers a LEFT JOIN people p ON p.id = a.person_id ORDER BY a.id""")


def decision_link(approver_id, rid, outcome):
    tok = game.sign(cfg()["SIGNING_KEY"], "decide", {"a": approver_id, "r": rid, "d": outcome[0]}, DECIDE_TTL)
    return f"{cfg()['BASE_URL']}/decide/{tok}"


def notify_approvers(rid):
    """One mail per approver, in their language, each with links that only work for them."""
    with db.tx() as cur:
        r = request_row(cur, rid)
        cur.execute("SELECT name, status FROM names WHERE person_id = %s AND id <> %s ORDER BY name",
                    (r["person_id"], r["name_id"]))
        others = cur.fetchall()
    panel = f"{cfg()['BASE_URL']}/admin/requests"
    for a in approvers():
        t = texts(a["lang"])
        body = t["mail_req"].format(
            name=r["name"], kind=t["mail_req_kind"]["premium" if r["premium"] else "offline"],
            what=t["mail_req_what"][r["kind"]], who=r["person_name"] or t["mail_req_noname"],
            message=r["message"] or r["note"] or t["mail_req_none"],
            others=", ".join(f"{o['name']} ({t['name_state'][o['status']]})" for o in others) or t["mail_req_none"],
            approve=decision_link(a["id"], rid, "approved"), reject=decision_link(a["id"], rid, "rejected"),
            panel=panel)
        notify.mail(cfg(), a["p_email"] or a["email"], t["mail_req_subject"].format(name=r["name"]), body)
    notify.home_assistant(cfg(), {"title": f"Minecraft: {r['name']} asks to join",
                                  "message": f"{r['name']} ({'original' if r['premium'] else 'offline'}, {r['kind']})",
                                  "link": panel})


def after_decision(rid, outcome, approver_id):
    """Mail to the player, and to the other approvers "already decided by X"."""
    with db.tx() as cur:
        r = request_row(cur, rid)
    t = texts(r["lang"])
    base = cfg()["BASE_URL"]
    if outcome == "approved":
        notify.mail(cfg(), r["email"], t["mail_ok_subject"].format(name=r["name"]),
                    t["mail_ok"].format(name=r["name"], address=cfg()["SERVER_ADDRESS"], base=base,
                                        offline="" if r["premium"] else t["mail_ok_offline"]))
    else:
        notify.mail(cfg(), r["email"], t["mail_ko_subject"].format(name=r["name"]),
                    t["mail_ko"].format(name=r["name"], base=base))
    if r["dec_pid"] == r["person_id"]:
        return                       # the admin linking their own name: nobody else to tell
    by = decider_label(r)
    for a in approvers():
        if a["id"] == approver_id:
            continue
        ta = texts(a["lang"])
        state = ta["req_state"][outcome]
        notify.mail(cfg(), a["p_email"] or a["email"],
                    ta["mail_closed_subject"].format(name=r["name"], state=state, who=by),
                    ta["mail_closed"].format(name=r["name"], state=state, who=by, panel=f"{base}/admin/requests"))


# ------------------------------------------------------------------------------------------- game passwords
def set_password(name_id, user_id, password, by_admin_link=False):
    with db.tx() as cur:
        cur.execute("""UPDATE names SET password_hash = %s WHERE id = %s AND person_id = %s AND NOT premium
                       RETURNING name""", (game.hash_password(password), name_id, user_id))
        r = cur.fetchone()
        if r:
            db.event(cur, "password_reset" if by_admin_link else "password_changed", user_id, r["name"])
    return r is not None


def reset_link(n):
    tok = game.sign(cfg()["SIGNING_KEY"], "reset", {"n": n["id"], "v": n["version"]}, RESET_TTL)
    return f"{cfg()['BASE_URL']}/password/{tok}"


# ------------------------------------------------------------------------------------------- commands for the plugin
def enqueue(cur, kind, args, person_id):
    cur.execute("INSERT INTO commands (kind, args, person_id) VALUES (%s, %s, %s) RETURNING id",
                (kind, Jsonb(args), person_id))
    return cur.fetchone()["id"]
