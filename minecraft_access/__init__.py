"""minecraft-access: who may join the Minecraft server of raoulrondinella.dev."""
import logging
import threading
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Flask, g, get_flashed_messages, render_template, request
from markupsafe import Markup, escape
from werkzeug.exceptions import HTTPException

from . import config as config_mod
from . import api_token, db, notify
from .security import LANG_COOKIE, csrf_token, load_user, security_headers
from .texts import TEXTS

ROME = ZoneInfo("Europe/Rome")
log = logging.getLogger("minecraft_access")


def pick_lang():
    c = request.cookies.get(LANG_COOKIE)
    if c in TEXTS:
        return c
    best = request.accept_languages.best_match(["en", "it"])
    return best or "en"


def create_app(cfg=None):
    cfg = cfg or config_mod.load()
    config_mod.check(cfg)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app = Flask(__name__)
    app.config.update(MC=cfg, SECRET_KEY=cfg["SESSION_KEY"], MAX_CONTENT_LENGTH=64 * 1024,
                      SESSION_COOKIE_NAME="__Host-mc-flash", SESSION_COOKIE_SECURE=True,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", TESTING=cfg["TESTING"])
    db.init(cfg)

    from . import admin, api, cli, console, plugin_api, versions, views  # noqa: F401 - console, versions add routes
    from . import world_settings        # adds routes to both blueprints, before they are registered
    app.register_blueprint(views.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(plugin_api.bp)
    app.register_blueprint(api.bp)      # /api/v1 with Zitadel tokens (README, "API")
    cli.register(app)
    world_settings.register(app)

    @app.before_request
    def before():
        g.lang = pick_lang()
        g.t = TEXTS[g.lang]
        if request.blueprint in ("web", "admin") and api_token.bearer(request.headers.get("Authorization")):
            # a Zitadel token is for /api/v1 only: the pages stay for a signed-in person (docs/api-access.md)
            g.user = None
            return {"error": "API_SESSION_ONLY"}, 403
        if request.blueprint not in ("plugin", "api") and request.endpoint not in ("static", "web.health",
                                                                                   "web.status_json"):
            load_user()
        else:
            g.user = None               # the plugin has its key; /api/v1 finds its person itself (api.py)

    app.after_request(security_headers)

    def t(key, **kw):
        v = g.t[key]
        return Markup(v).format(**{k: escape(x) for k, x in kw.items()}) if kw else Markup(v)

    def when(dt, fmt="%d/%m/%Y %H:%M"):
        return dt.astimezone(ROME).strftime(fmt) if dt else ""

    def ago(dt):
        if not dt:
            return ""
        s = int((datetime.now(timezone.utc) - dt).total_seconds())
        a = g.t["ago"]
        if s < 90:
            return a["now"]
        if s < 5400:
            return a["minutes"].format(n=s // 60)
        if s < 172800:
            return a["hours"].format(n=s // 3600)
        return when(dt, "%d/%m/%Y")

    @app.context_processor
    def ctx():
        flashes = [(Markup(g.t[m]) if c != "raw" and m in g.t else m) for c, m in
                   get_flashed_messages(with_categories=True)]
        user = g.get("user")
        pending = 0
        if user and user["role"]:
            pending = db.one("SELECT count(*) AS n FROM requests WHERE status = 'pending'")["n"]
        return {"t": t, "tx": lambda k: g.t[k], "lang": g.lang, "user": user, "csrf": csrf_token(),
                "when": when, "ago": ago, "env_label": cfg["ENV_LABEL"], "flashes": flashes,
                "base_url": cfg["BASE_URL"], "mail_on": notify.enabled(cfg), "pending_requests": pending}

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.blueprint in ("plugin", "api") or request.path.startswith("/api/") or request.path.endswith(".json"):
            return {"error": e.code}, e.code
        if not hasattr(g, "t"):
            g.lang, g.t, g.user = "en", TEXTS["en"], None
        return render_template("error.html", code=e.code), e.code

    @app.errorhandler(Exception)
    def any_error(e):
        log.exception("error on %s %s", request.method, request.endpoint)
        if not hasattr(g, "t"):
            g.lang, g.t, g.user = "en", TEXTS["en"], None
        if request.blueprint in ("plugin", "api"):
            return {"error": 500}, 500
        return render_template("error.html", code=500), 500

    if cfg["BACKGROUND"]:
        start_background(app)
    return app


def start_background(app):
    """Housekeeping every 5 minutes; names from Zitadel every MC_NAME_SYNC_MINUTES (the first time 1 minute after the
    start), only with a token (README, "Names follow the login")."""
    def loop():
        from . import directory, plugin_api, service
        cfg = app.config["MC"]
        next_housekeeping = time.monotonic() + 300
        next_sync = time.monotonic() + 60
        while True:
            time.sleep(30)
            now = time.monotonic()
            if now >= next_housekeeping:
                next_housekeeping = now + 300
                try:
                    with app.app_context():
                        plugin_api.housekeeping()
                except Exception:  # noqa: BLE001
                    log.exception("housekeeping failed")
            if directory.enabled(cfg) and now >= next_sync:
                next_sync = now + 60 * cfg["NAME_SYNC_MINUTES"]
                try:
                    with app.app_context():
                        service.sync_names()
                except directory.Unavailable:
                    pass                    # already logged, without names; the next round tries again
                except Exception:  # noqa: BLE001
                    log.exception("name sync failed")
    threading.Thread(target=loop, daemon=True, name="housekeeping").start()
