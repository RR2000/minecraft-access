"""Test fixtures: a real Postgres (MC_TEST_DB_*; CI: the service container, already migrated by Flyway; on a PC the
migrations are applied here if the schema is missing), the fake IdP, the Flask app with test clients."""
import glob
import os
import re
import urllib.parse

import psycopg
import pytest

from minecraft_access import api_token, create_app, notify
from minecraft_access import config as config_mod
from minecraft_access import oidc
from minecraft_access.security import limiter
from tests.fake_idp import FakeIdp
from tests.fake_namecheck import FakeNameCheck

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = {
    "host": os.environ.get("MC_TEST_DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("MC_TEST_DB_PORT", "5432")),
    "dbname": os.environ.get("MC_TEST_DB_NAME", "minecraft"),
    "user": os.environ.get("MC_TEST_DB_USER", "minecraft"),
    "password": os.environ.get("MC_TEST_DB_PASSWORD", "minecraft"),
}
TABLES = ["commands", "events", "requests", "sessions", "approvers", "names", "people", "worlds", "online",
          "refused_logins", "used_links", "alarms", "console_lines", "link_codes", "world_owners",
          "world_setting_locks", "world_setting_changes", "world_restarts"]
BASE = "https://minecraft.test"
PLUGIN = "http://10.0.1.5:8081"
LINK_KEY = "L" * 40
SESSION_KEY = "S" * 40
SIGNING_KEY = "K" * 40
PLUGIN_TOKEN = "P" * 40


def migrate_if_needed():
    with psycopg.connect(**DB, autocommit=True) as c:
        if c.execute("SELECT to_regclass('public.names')").fetchone()[0]:
            return
        for f in sorted(glob.glob(os.path.join(ROOT, "migrations", "V*__*.sql")),
                        key=lambda p: int(re.match(r"V(\d+)__", os.path.basename(p)).group(1))):
            c.execute(open(f, encoding="utf-8").read())


@pytest.fixture(scope="session")
def idp():
    i = FakeIdp().start()
    yield i
    i.stop()


@pytest.fixture(scope="session")
def namecheck():
    n = FakeNameCheck().start()
    yield n
    n.stop()


API_PROJECT = "300000000000000001"


@pytest.fixture(scope="session")
def app(idp, namecheck):
    migrate_if_needed()
    env = {
        "MC_BASE_URL": BASE, "MC_SESSION_KEY": SESSION_KEY, "MC_SIGNING_KEY": SIGNING_KEY, "MC_LINK_KEY": LINK_KEY,
        "MC_PLUGIN_TOKEN": PLUGIN_TOKEN,
        "MC_OIDC_ISSUER": idp.issuer, "MC_OIDC_CLIENT_ID": idp.client_id, "MC_OIDC_CLIENT_SECRET": idp.client_secret,
        "MC_OIDC_SIGNUP_ORG_ID": "424242", "MC_OIDC_ALLOW_HTTP": "1", "MC_BACKGROUND": "0",
        "MC_ADMIN_EMAILS": "raoul@example.invalid", "MC_HA_WEBHOOK_ID": "ha-webhook-id-for-tests",
        "MC_HA_WEBHOOK_BASE": "http://home-assistant.invalid:8123/api/webhook/",
        "MC_NAME_CHECK_URL": namecheck.url, "MC_ZITADEL_TOKEN": idp.directory_token,
        # the API application, as ferraglia's deploy passes it (docs/api-access.md)
        "MC_API_CLIENT_ID": idp.api_client[0], "MC_API_CLIENT_SECRET": idp.api_client[1], "MC_API_PROJECT_ID": API_PROJECT,
        "DB_HOST": DB["host"], "DB_PORT": str(DB["port"]), "DB_NAME": DB["dbname"], "DB_USER": DB["user"],
        "DB_PASSWORD": DB["password"],
    }
    cfg = config_mod.load(env)
    cfg["TESTING"] = True
    a = create_app(cfg)
    yield a
    from minecraft_access import db
    db.close()


@pytest.fixture(autouse=True)
def clean(app, idp, namecheck):
    with psycopg.connect(**DB, autocommit=True) as c:
        c.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
    notify.outbox = []
    limiter.clear()
    oidc.forget_discovery()
    idp.next_user = None
    idp.fail_token = False
    idp.wrong_nonce = False
    idp.directory = {}
    idp.directory_down = False
    idp.api_tokens.clear()
    idp.introspection_down = False
    api_token.clear_cache()
    namecheck.down = False
    namecheck.calls = []
    yield
    notify.outbox = None


def sql(query, params=()):
    with psycopg.connect(**DB, autocommit=True) as c:
        cur = c.execute(query, params)
        return cur.fetchall() if cur.description else None


class Browser:
    """A test client that talks https to the app and can sign in through the fake IdP."""

    def __init__(self, app, idp):
        self.c = app.test_client()
        self.idp = idp

    def get(self, path, **kw):
        return self.c.get(path, base_url=BASE, **kw)

    def post(self, path, data=None, csrf=True, **kw):
        data = dict(data or {})
        if csrf and "csrf" not in data:
            data["csrf"] = self.csrf()
        return self.c.post(path, base_url=BASE, data=data, **kw)

    def csrf(self):
        html = self.get("/account").get_data(as_text=True)
        m = re.search(r'name="csrf" value="([^"]*)"', html)
        return m.group(1) if m else ""

    def login(self, sub="u1", email="friend@example.invalid", name="Friend", verified=True, next_path="/account",
              signup=False):
        self.idp.next_user = {"sub": sub, "email": email, "email_verified": verified, "name": name}
        r = self.get("/login/start?" + urllib.parse.urlencode({"next": next_path, "signup": "1" if signup else "0"}))
        assert r.status_code == 302, r.status_code
        back = self.idp.authorize(r.headers["Location"])
        u = urllib.parse.urlsplit(back)
        return self.get(u.path + "?" + u.query)


@pytest.fixture
def browser(app, idp):
    return Browser(app, idp)


@pytest.fixture
def make_browser(app, idp):
    return lambda: Browser(app, idp)


@pytest.fixture
def plugin(app):
    c = app.test_client()

    class P:
        headers = {"Authorization": "Bearer " + PLUGIN_TOKEN}

        def get(self, path, **kw):
            return c.get(path, base_url=PLUGIN, headers=kw.pop("headers", self.headers),
                         environ_base={"REMOTE_ADDR": kw.pop("ip", "10.0.1.7")}, **kw)

        def post(self, path, json=None, **kw):
            return c.post(path, base_url=PLUGIN, json=json, headers=kw.pop("headers", self.headers),
                          environ_base={"REMOTE_ADDR": kw.pop("ip", "10.0.1.7")}, **kw)
    return P()


def mails_to(addr):
    return [m for m in notify.outbox if m["to"] == addr]
