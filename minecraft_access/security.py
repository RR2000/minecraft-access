"""Cookies, sessions, CSRF, limits per address, security headers."""
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import abort, current_app, g, request

from . import db
from .game import b64d, b64e

SESSION_COOKIE = "__Host-mc-session"
LOGIN_COOKIE = "__Host-mc-login"
LANG_COOKIE = "__Host-mc-lang"


# ------------------------------------------------------------------------------------------- signed cookie values
def _key(purpose):
    return hmac.new(current_app.config["MC"]["SESSION_KEY"].encode(), b"cookie:" + purpose.encode(),
                    hashlib.sha256).digest()


def sign_value(purpose, value):
    return f"{value}.{b64e(hmac.new(_key(purpose), value.encode(), hashlib.sha256).digest())}"


def unsign_value(purpose, signed):
    if not signed or "." not in signed or len(signed) > 4096:
        return None
    value, sig = signed.rsplit(".", 1)
    want = b64e(hmac.new(_key(purpose), value.encode(), hashlib.sha256).digest())
    return value if hmac.compare_digest(want, sig) else None


def set_cookie(resp, name, value, max_age):
    # __Host-: Secure, Path=/, no Domain. Lax: the return from the login (a top-level GET) still carries it.
    resp.set_cookie(name, value, max_age=max_age, secure=True, httponly=True, samesite="Lax", path="/")


def clear_cookie(resp, name):
    resp.set_cookie(name, "", max_age=0, expires=0, secure=True, httponly=True, samesite="Lax", path="/")


def put_login_state(resp, data):
    raw = b64e(json.dumps(dict(data, x=int(time.time()) + 600), separators=(",", ":")).encode())
    set_cookie(resp, LOGIN_COOKIE, sign_value("login", raw), 600)


def get_login_state():
    raw = unsign_value("login", request.cookies.get(LOGIN_COOKIE))
    if not raw:
        return None
    try:
        data = json.loads(b64d(raw))
    except ValueError:
        return None
    return data if data.get("x", 0) >= time.time() else None


# ------------------------------------------------------------------------------------------- sessions
def _sid(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(resp, person_id, id_token):
    token = secrets.token_urlsafe(32)
    hours = current_app.config["MC"]["SESSION_HOURS"]
    with db.tx() as cur:
        cur.execute("INSERT INTO sessions (id, person_id, csrf, id_token, expires_at) VALUES (%s, %s, %s, %s, %s)",
                    (_sid(token), person_id, secrets.token_urlsafe(24), id_token,
                     datetime.now(timezone.utc) + timedelta(hours=hours)))
    set_cookie(resp, SESSION_COOKIE, sign_value("session", token), hours * 3600)


def end_session():
    """Deletes the current session; returns its id_token (for the logout at Zitadel) or None."""
    token = unsign_value("session", request.cookies.get(SESSION_COOKIE))
    if not token:
        return None
    row = db.one("DELETE FROM sessions WHERE id = %s RETURNING id_token", (_sid(token),))
    return row["id_token"] if row else None


def load_user():
    """g.user = the signed-in person with role (admin, approver or None), or None."""
    g.user = None
    token = unsign_value("session", request.cookies.get(SESSION_COOKIE))
    if not token:
        return
    g.user = db.one(
        """SELECT s.csrf, p.id, p.sub, p.email, p.name, p.note, p.lang, a.id AS approver_id, a.role
             FROM sessions s JOIN people p ON p.id = s.person_id
             LEFT JOIN approvers a ON a.person_id = p.id
            WHERE s.id = %s AND s.expires_at > now()""", (_sid(token),))


def csrf_token():
    return g.user["csrf"] if g.get("user") else ""


def check_csrf():
    """Every POST from a logged-in page carries the session's CSRF token; the Origin, if sent, must be ours
    ("null" included: it is refused). Our pages use Referrer-Policy same-origin, so browsers send the real Origin."""
    origin = request.headers.get("Origin")
    if origin and origin != current_app.config["MC"]["BASE_URL"]:
        abort(403)
    if not g.get("user") or not hmac.compare_digest(request.form.get("csrf", ""), g.user["csrf"]):
        abort(403)


def login_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if not g.get("user"):
            from flask import redirect, url_for
            return redirect(url_for("web.login_page", next=request.full_path.rstrip("?")))
        if request.method == "POST":
            check_csrf()
        return f(*a, **k)
    return wrapper


def role_required(*roles):
    def deco(f):
        @wraps(f)
        @login_required
        def wrapper(*a, **k):
            if g.user["role"] not in roles:
                abort(404)          # the panel does not exist for the others
            return f(*a, **k)
        return wrapper
    return deco


# ------------------------------------------------------------------------------------------- limits per address
class Limiter:
    """Sliding windows in memory (one process, several threads). Keys are kept at most for their window."""

    def __init__(self):
        self.lock = threading.Lock()
        self.hits = {}

    def allow(self, key, limit, window):
        now = time.monotonic()
        with self.lock:
            q = self.hits.setdefault(key, deque())
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self.hits) > 20000:          # never grow without bound
                for k in [k for k, v in self.hits.items() if not v or now - v[-1] > 3600]:
                    del self.hits[k]
            return True

    def clear(self):
        with self.lock:
            self.hits.clear()


limiter = Limiter()


def client_ip():
    # behind swag: X-Real-IP is the visitor; on the LAN (the plugin) there is no proxy
    return request.headers.get("X-Real-IP") or request.remote_addr or "?"


def limit(name, n, window):
    if not limiter.allow((name, client_ip()), n, window):
        abort(429)


# ------------------------------------------------------------------------------------------- headers
CSP = ("default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "form-action 'self' {issuer}; frame-ancestors 'none'; base-uri 'none'")


def security_headers(resp):
    h = resp.headers
    issuer = current_app.config["MC"]["OIDC_ISSUER"]
    h.setdefault("Content-Security-Policy", CSP.format(issuer=issuer))
    h.setdefault("X-Content-Type-Options", "nosniff")
    # same-origin, not no-referrer: with no-referrer browsers send "Origin: null" on our own form POSTs, and
    # check_csrf refuses them. Other sites still get no Referer at all.
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
    if resp.mimetype in ("text/html", "application/json") and "Cache-Control" not in h:
        h["Cache-Control"] = "no-store"
    return resp
