"""Public pages, sign-in, the game link, "My Minecraft accounts", password reset and the approvers' mail links."""
import json
import logging
import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for

from . import db, game, namecheck, notify, oidc, service
from .security import (LANG_COOKIE, LOGIN_COOKIE, SESSION_COOKIE, check_csrf, clear_cookie, create_session,
                       end_session, get_login_state, limit, limiter, client_ip, login_required, put_login_state)
from .texts import TEXTS

bp = Blueprint("web", __name__)
log = logging.getLogger("minecraft_access")

with open(os.path.join(os.path.dirname(__file__), "worlds.json"), encoding="utf-8") as _f:
    WORLDS = json.load(_f)["worlds"]


def cfg():
    return current_app.config["MC"]


def safe_next(value, default="/"):
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value or len(value) > 600:
        return default
    return value


# ------------------------------------------------------------------------------------------- worlds
def world_states():
    """Worlds of worlds.json with the last state from the plugin; '?' if the plugin is silent for 3 minutes."""
    from .world_settings import difficulties
    rows = {r["name"]: r for r in db.all_rows("SELECT * FROM worlds")}
    difficulty = difficulties()     # ferraglia's file: the owners change it (README, "World settings")
    proxy = rows.get("_proxy")
    fresh = proxy is not None and proxy["updated_at"] >= datetime.now(timezone.utc) - timedelta(minutes=3)
    out = []
    for w in WORLDS:
        r = rows.get(w["name"])
        out.append({**w, "status": r["status"] if (r and fresh) else "?", "version": r["version"] if r else None,
                    "players": r["players"] if (r and fresh) else 0, "difficulty": difficulty.get(w["name"])})
    versions = [w["version"] for w in out if w["version"]]
    version = max(set(versions), key=versions.count) if versions else None
    from .versions import home_status, load
    release = home_status(load(cfg()["VERSIONS_FILE"]))   # ferraglia's file: the version to play with, a newer one
    return {"worlds": out, "lobby": "online" if fresh else "?", "version": release["play"] if release else version,
            "release": release,
            "online": proxy["players"] if (proxy and fresh) else 0,
            "updated_at": proxy["updated_at"] if proxy else None, "fresh": fresh}


# ------------------------------------------------------------------------------------------- public pages
@bp.get("/")
def home():
    return render_template("home.html", st=world_states(), address=cfg()["SERVER_ADDRESS"])


@bp.get("/rules")
def rules():
    return render_template("page.html", kind="rules")


@bp.get("/privacy")
def privacy():
    return render_template("page.html", kind="privacy")


@bp.get("/faq")
def faq():
    return render_template("page.html", kind="faq")


@bp.get("/lang/<lang>")
def set_lang(lang):
    if lang not in TEXTS:
        abort(404)
    resp = redirect(safe_next(request.args.get("next")))
    resp.set_cookie(LANG_COOKIE, lang, max_age=365 * 86400, secure=True, httponly=True, samesite="Lax", path="/")
    return resp


@bp.get("/status.json")
def status_json():
    st = world_states()
    r = st["release"]
    data = {"address": cfg()["SERVER_ADDRESS"], "version": st["version"], "lobby": st["lobby"],
            "newer": {"release": r["release"], "paper": r["channel"], "move": r["move"]} if r and r["behind"] else None,
            "worlds": [{"name": w["name"], "title": w["title"], "status": w["status"], "players": w["players"]}
                       for w in st["worlds"]]}
    resp = jsonify(data)
    resp.headers["Access-Control-Allow-Origin"] = cfg()["CORS_ORIGIN"]
    resp.headers["Vary"] = "Origin"
    resp.headers["Cache-Control"] = "public, max-age=30"
    return resp


@bp.get("/health")
def health():
    ok = db.ping()
    return ("ok\n" if ok else "database\n"), (200 if ok else 503), {"Content-Type": "text/plain; charset=utf-8"}


# ------------------------------------------------------------------------------------------- sign-in
@bp.get("/login")
def login_page():
    nxt = safe_next(request.args.get("next"), "/account")
    if g.user:
        return redirect(nxt)
    return render_template("login.html", next=nxt, link_name=link_name_of(nxt), error=request.args.get("error"))


def link_name_of(nxt):
    """The Minecraft name of a game link that the sign-in will come back to, or None."""
    if not nxt.startswith("/c/"):
        return None
    claims, err = game.read_link_token(cfg()["LINK_KEY"], nxt[3:])
    return None if err else claims["name"]


@bp.get("/login/start")
def login_start():
    limit("login", 20, 600)
    signup = request.args.get("signup") == "1"
    nxt = safe_next(request.args.get("next"), "/account")
    try:
        url, state = oidc.start(cfg(), signup, g.lang)
    except oidc.OidcError as e:
        log.warning("sign-in unavailable: %s", e)
        return render_template("login.html", next=nxt, link_name=link_name_of(nxt), error="unavailable"), 503
    resp = redirect(url)
    put_login_state(resp, dict(state, next=nxt))
    return resp


@bp.get("/auth/callback")
def login_callback():
    limit("login", 20, 600)
    saved = get_login_state()
    nxt = (saved or {}).get("next", "/account")

    def back(error):
        resp = redirect(url_for("web.login_page", next=nxt, error=error))
        clear_cookie(resp, LOGIN_COOKIE)
        return resp

    if not saved or request.args.get("state") != saved.get("s"):
        return back("failed")
    if request.args.get("error") or not request.args.get("code"):
        return back("failed")
    try:
        claims, id_token = oidc.finish(cfg(), saved, request.args["code"])
    except oidc.OidcError as e:
        log.warning("sign-in failed: %s", e)
        return back("failed")
    if not claims["email_verified"]:
        return back("unverified")
    pid = service.sign_in(claims, g.lang)
    resp = redirect(safe_next(nxt, "/account"))
    clear_cookie(resp, LOGIN_COOKIE)
    create_session(resp, pid, id_token)
    return resp


@bp.post("/logout")
def logout():
    if g.user:
        check_csrf()
    id_token = end_session()
    url = oidc.logout_url(cfg(), id_token) if id_token else None
    resp = redirect(url or "/")
    clear_cookie(resp, SESSION_COOKIE)
    return resp


# ------------------------------------------------------------------------------------------- the game link
@bp.route("/code", methods=["GET", "POST"])
def code_page():
    """Bedrock players type here the code the waiting room shows them, and land on the page of their link: the code
    grants nothing more than the link. Once, for 10 minutes; few tries per address and in total."""
    if request.method == "GET":
        return render_template("code.html", error=None, value="")
    origin = request.headers.get("Origin")
    if origin and origin != current_app.config["MC"]["BASE_URL"]:
        abort(403)
    typed = request.form.get("code", "")
    if not limiter.allow(("code", client_ip()), 10, 600) or not limiter.allow(("code_all",), 120, 600):
        return render_template("code.html", error="code_too_many", value=typed[:20]), 429
    code = game.normal_code(typed)
    row = None
    if game.CODE_RE.match(code):
        # the hash is the key: no comparison of the code itself, and the row goes at once (used once)
        with db.tx() as cur:
            cur.execute("DELETE FROM link_codes WHERE hash = %s AND expires_at > now() RETURNING token",
                        (game.code_hash(cfg()["SIGNING_KEY"], code),))
            row = cur.fetchone()
    if not row:
        return render_template("code.html", error="code_wrong", value=typed[:20]), 400
    return redirect(url_for("web.game_link", token=row["token"]), 303)


@bp.route("/c/<token>", methods=["GET", "POST"])
def game_link(token):
    limit("link", 30, 600)
    claims, err = game.read_link_token(cfg()["LINK_KEY"], token)
    if not err and db.one("SELECT 1 AS x FROM used_links WHERE hash = %s", (game.link_hash(token),)):
        err = "used"
    if err:
        return render_template("message.html", heading=f"link_{err}_h", text=f"link_{err}", ok=False), 410
    name = claims["name"]
    if not g.user:
        return render_template("login.html", next=f"/c/{token}", link_name=name, error=None)
    status = service.link_status(g.user, name)
    if status == "free":
        # a new name (reserved ones were written by the admin): no offensive names in the game (README, "Offensive
        # names"); fail-closed, the check sits next to the sign-in the player just used
        try:
            if not namecheck.allowed(cfg(), game.plain_name(name)):
                status = "not_allowed"
        except namecheck.Unavailable:
            status = "check_unavailable"
    active = db.one("SELECT count(*) AS n FROM names WHERE person_id = %s AND status = 'active'", (g.user["id"],))["n"]
    ctx = {"claims": claims, "status": status, "ask_who": active == 0 and not g.user["role"],
           "errors": {}, "values": {}}
    if request.method == "POST":
        check_csrf()
    if request.method == "GET" or status not in ("free", "claim"):
        return render_template("link.html", **ctx), {"not_allowed": 409, "check_unavailable": 503}.get(status, 200)
    limit("link_post", 10, 600)
    f = request.form
    message = " ".join(f.get("who", "").split())
    errors = {}
    password = None
    if not claims["premium"]:
        password = f.get("password", "")
        problem = game.password_problem(password, name)
        if problem:
            errors["password"] = problem
        elif password != f.get("password2", ""):
            errors["password2"] = "pw_mismatch"
    if len(message) > 300:
        errors["who"] = "who_long"
    if errors:
        ctx.update(errors=errors, values={"who": message})
        return render_template("link.html", **ctx), 400
    outcome, _ = service.link_name(g.user, claims, game.link_hash(token), password, message)
    if outcome in ("requested", "active"):
        if outcome == "requested":
            heading, text = "done_h", "done"
            extras = ["done_mail" if notify.enabled(cfg()) else "done_nomail"]
        else:
            heading, text, extras = "done_active_h", "done_active", []
        if not claims["premium"]:
            extras.append("done_offline")
        return render_template("message.html", heading=heading, text=text, name=name, ok=True, extras=extras,
                               account_link=True)
    if outcome == "used":
        return render_template("message.html", heading="link_used_h", text="link_used", ok=False), 410
    ctx["status"] = outcome
    return render_template("link.html", **ctx), 409


# ------------------------------------------------------------------------------------------- my accounts
def my_names(uid):
    """The person's names, with the pending request and the Bedrock/Java link on either side."""
    return db.all_rows("""SELECT n.*, r.id AS request_id, j.name AS linked_name, b.name AS bedrock_name
                            FROM names n
                            LEFT JOIN requests r ON r.name_id = n.id AND r.status = 'pending'
                            LEFT JOIN names j ON j.id = n.linked_to
                            LEFT JOIN names b ON b.linked_to = n.id
                           WHERE n.person_id = %s ORDER BY n.created_at""", (uid,))


def render_account(names, errors=None, open_pw=None, add=None, add_error=None):
    # Java names a Bedrock name of the same person can be linked to: active, not linked yet
    javas = [n for n in names if not game.is_bedrock(n["name"]) and n["status"] == "active" and not n["bedrock_name"]]
    from .world_settings import owned
    return render_template("account.html", names=names, javas=javas, add=add, add_error=add_error, errors=errors or {},
                           open_pw=open_pw, manage_url=cfg()["OIDC_ISSUER"] + "/ui/console/users/me",
                           address=cfg()["SERVER_ADDRESS"], owned=owned(g.user["id"]))


@bp.get("/account")
@login_required
def account():
    add = request.args.get("name", "").strip()
    ok = game.valid_name(add)
    return render_account(my_names(g.user["id"]), add=add if ok else None,
                          add_error="name_invalid" if add and not ok else None)


@bp.post("/account/password/<int:name_id>")
@login_required
def account_password(name_id):
    limit("password", 10, 600)
    names = my_names(g.user["id"])
    n = next((x for x in names if x["id"] == name_id and not x["premium"]), None)
    if n is None:
        abort(404)
    pw = request.form.get("password", "")
    problem = game.password_problem(pw, n["name"])
    if not problem and pw != request.form.get("password2", ""):
        problem = "pw_mismatch"
    if problem:
        return render_account(names, errors={name_id: problem}, open_pw=name_id), 400
    service.set_password(name_id, g.user["id"], pw)
    flash("pw_saved")
    return redirect(url_for("web.account"))


@bp.post("/account/cancel/<int:rid>")
@login_required
def account_cancel(rid):
    if not service.cancel_request(g.user["id"], rid):
        abort(404)
    flash("request_cancelled")
    return redirect(url_for("web.account"))


# ------------------------------------------------------------------------------------------- Bedrock and Java as one
@bp.route("/account/bedrock/<int:bedrock_id>/link", methods=["GET", "POST"])
@login_required
def bedrock_link(bedrock_id):
    """Linking a Bedrock name to a Java name of the same person: a page that says what happens (whose inventory) and
    asks to confirm; the POST does it."""
    limit("bedrock_link", 20, 600)
    java_id = request.values.get("java", type=int)
    names = {n["id"]: n for n in my_names(g.user["id"])}
    bedrock, java = names.get(bedrock_id), names.get(java_id)
    problem = service.bedrock_link_problem(bedrock, java, g.user["id"])
    if problem is None and request.method == "POST":
        problem = service.link_bedrock(g.user["id"], bedrock_id, java_id)
        if problem is None:
            flash(g.t["bl_done"].format(bedrock=bedrock["name"], java=java["name"]), "raw")
            return redirect(url_for("web.account"))
    if problem:
        flash(problem)
        return redirect(url_for("web.account"))
    return render_template("bedrock_link.html", bedrock=bedrock, java=java)


@bp.post("/account/bedrock/<int:bedrock_id>/unlink")
@login_required
def bedrock_unlink(bedrock_id):
    java = service.unlink_bedrock(bedrock_id, g.user["id"], owner_id=g.user["id"])
    if java is None:
        abort(404)
    names = {n["id"]: n for n in my_names(g.user["id"])}
    flash(g.t["bl_separated"].format(bedrock=names[bedrock_id]["name"], java=java), "raw")
    return redirect(url_for("web.account"))


# ------------------------------------------------------------------------------------------- password reset link
@bp.route("/password/<token>", methods=["GET", "POST"])
def password_reset(token):
    limit("reset", 20, 600)
    data, _ = game.unsign(cfg()["SIGNING_KEY"], "reset", token)
    n = db.one("SELECT * FROM names WHERE id = %s", (data["n"],)) if data else None
    if not n or n["version"] != data["v"] or n["premium"] or n["person_id"] is None:
        return render_template("message.html", heading="err_h", text="reset_invalid", ok=False), 410
    if not g.user:
        return redirect(url_for("web.login_page", next=f"/password/{token}"))
    if n["person_id"] != g.user["id"]:
        return render_template("message.html", heading="err_h", text="reset_not_yours", ok=False), 403
    errors = {}
    if request.method == "POST":
        check_csrf()
        pw = request.form.get("password", "")
        problem = game.password_problem(pw, n["name"])
        if not problem and pw != request.form.get("password2", ""):
            problem = "pw_mismatch"
        if not problem:
            service.set_password(n["id"], g.user["id"], pw, by_admin_link=True)
            flash("pw_saved")
            return redirect(url_for("web.account"))
        errors["password"] = problem
    return render_template("reset.html", name=n["name"], errors=errors), 400 if errors else 200


# ------------------------------------------------------------------------------------------- approvers' mail links
@bp.route("/decide/<token>", methods=["GET", "POST"])
def decide_link(token):
    limit("decide", 30, 600)
    data, err = game.unsign(cfg()["SIGNING_KEY"], "decide", token)
    if err:
        return render_template("message.html", heading="err_h", text="decide_invalid", ok=False), 410
    if not g.user:
        return redirect(url_for("web.login_page", next=f"/decide/{token}"))
    if g.user["approver_id"] != data["a"]:
        return render_template("message.html", heading="err_h", text="decide_not_yours", ok=False), 403
    outcome = "approved" if data["d"] == "a" else "rejected"
    with db.tx() as cur:
        r = service.request_row(cur, data["r"])
    if r is None:
        return render_template("message.html", heading="err_h", text="decide_invalid", ok=False), 410
    if request.method == "POST":
        check_csrf()
        if request.form.get("decision") in ("approved", "rejected"):
            outcome = request.form["decision"]
        closed, r = service.decide(r["id"], g.user["approver_id"], outcome)
        if closed:
            return render_template("message.html", heading="done_active_h",
                                   text="decide_done_ok" if outcome == "approved" else "decide_done_ko",
                                   name=r["name"], ok=True, panel_link=True)
    if r["status"] != "pending":
        return render_template("message.html", heading="err_h", text="decide_closed_by",
                               state=g.t["req_state"][r["status"]], who=service.decider_label(r), ok=False,
                               panel_link=True), 409
    others = db.all_rows("SELECT name, status FROM names WHERE person_id = %s AND id <> %s ORDER BY name",
                         (r["person_id"], r["name_id"]))
    return render_template("decide.html", r=r, outcome=outcome, others=others)
