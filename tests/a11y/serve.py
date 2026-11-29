"""Demo server for the accessibility check (CI): the app on http://localhost:8000 with the fake IdP, sample data and
an admin who signs in without a password. Never for production: OIDC over http, fixed keys.

    python -m tests.a11y.serve            (needs the MC_TEST_DB_* database, already migrated)
    python -m tests.a11y.serve --tls cert.pem key.pem
                                          https://localhost:8443 with a self-signed certificate: WebKit keeps the
                                          Secure (__Host-) cookies only over https, Chromium also on http://localhost
Writes tests/a11y/urls.json with the pages to check.
"""
import json
import os
import sys

import psycopg

from minecraft_access import config as config_mod
from minecraft_access import create_app, game, notify
from tests.conftest import DB, LINK_KEY, PLUGIN_TOKEN, SESSION_KEY, SIGNING_KEY, TABLES, migrate_if_needed
from tests.fake_idp import FakeIdp

HERE = os.path.dirname(os.path.abspath(__file__))


def seed():
    with psycopg.connect(**DB, autocommit=True) as c:
        c.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
        c.execute("""INSERT INTO people (sub, email, email_verified, name, note, last_login) VALUES
                     ('p1', 'marco@example.invalid', true, 'Marco', 'Luca''s friend', now()),
                     ('p2', 'giulia@example.invalid', true, 'Giulia', NULL, now() - interval '2 days')""")
        rows = [("Marco_99", False, "active", 1), ("GiuliaPro", True, "requested", 2), ("Giulia_2", False, "suspended", 2),
                ("OldTimer", False, "reserved", None)]
        for n, prem, st, pid in rows:
            pw = None if prem or not pid else game.hash_password("demo-pass-1")
            c.execute("""INSERT INTO names (name, premium, uuid, status, person_id, password_hash)
                         VALUES (%s, %s, %s, %s, %s, %s)""", (n, prem, game.offline_uuid(n), st, pid, pw))
        c.execute("INSERT INTO requests (name_id, person_id, kind, message) VALUES (2, 2, 'new', 'Marco''s sister')")
        c.execute("""INSERT INTO worlds (name, status, version, players) VALUES ('_proxy', 'online', '3.4.0', 2),
                     ('sbambapuncs', 'online', '26.3', 2), ('val-di-susa', 'asleep', '26.3', 0),
                     ('beirut', 'starting', '26.3', 0), ('vecchia-lobby', 'asleep', '26.3', 0)""")
        c.execute("INSERT INTO online (name, world) VALUES ('Marco_99', 'sbambapuncs'), ('Guest', NULL)")
        c.execute("""INSERT INTO refused_logins (name, reason, source) VALUES
                     ('Thief', 'wrong_password', 'abcd1234abcd1234'), ('Thief', 'wrong_password', 'abcd1234abcd1234'),
                     (NULL, 'not_approved', 'ffff0000ffff0000')""")
        c.execute("""INSERT INTO commands (kind, args, status, closed_at) VALUES
                     ('wake', '{"world": "beirut"}', 'done', now())""")
        c.execute("INSERT INTO events (kind, person_id, name) VALUES ('request', 2, 'GiuliaPro'), ('sign_in', 1, NULL)")


def main():
    tls = sys.argv[2:4] if sys.argv[1:2] == ["--tls"] else None
    base = "https://localhost:8443" if tls else "http://localhost:8000"
    migrate_if_needed()
    idp = FakeIdp().start()
    idp.next_user = {"sub": "raoul", "email": "raoul@example.invalid", "email_verified": True, "name": "Raoul"}
    env = {
        "MC_BASE_URL": base, "MC_SESSION_KEY": SESSION_KEY, "MC_SIGNING_KEY": SIGNING_KEY,
        "MC_LINK_KEY": LINK_KEY,
        "MC_PLUGIN_TOKEN": PLUGIN_TOKEN, "MC_OIDC_ISSUER": idp.issuer, "MC_OIDC_CLIENT_ID": idp.client_id,
        "MC_OIDC_CLIENT_SECRET": idp.client_secret, "MC_OIDC_ALLOW_HTTP": "1", "MC_BACKGROUND": "0",
        "MC_ADMIN_EMAILS": "raoul@example.invalid", "MC_ENV_LABEL": "",
        "DB_HOST": DB["host"], "DB_PORT": str(DB["port"]), "DB_NAME": DB["dbname"], "DB_USER": DB["user"],
        "DB_PASSWORD": DB["password"],
    }
    seed()
    notify.outbox = []
    app = create_app(config_mod.load(env))
    urls = {
        "public": ["/", "/rules", "/privacy", "/faq", "/login", "/nowhere",
                   "/c/" + game.make_link_token(LINK_KEY, "Newbie_1", False)],
        "signed_in": ["/account", "/account?name=Newbie_1", "/admin/", "/admin/requests", "/admin/people",
                      "/admin/people/1", "/admin/people/1/merge?into=2", "/admin/worlds", "/admin/online",
                      "/admin/security", "/admin/log", "/admin/approvers"],
        # signed in, the game link shows the form (offline: password fields)
        "link": "/c/" + game.make_link_token(LINK_KEY, "Newbie_2", False),
        # the end-to-end flow (flow.mjs): one fresh game link per browser and account type
        "flow": {"base": base, "issuer": idp.issuer, "links": {
            f"{b}-{kind}": {"name": name, "path": "/c/" + game.make_link_token(LINK_KEY, name, kind == "premium")}
            for b in ("chromium", "webkit") for kind in ("premium", "offline")
            for name in [f"E2e_{b[:3]}_{kind[:3]}"]}},
    }
    with open(os.path.join(HERE, "urls.json"), "w", encoding="utf-8") as f:
        json.dump(urls, f)
    from werkzeug.serving import make_server
    srv = make_server("localhost", 8443 if tls else 8000, app, threaded=True, ssl_context=tuple(tls) if tls else None)
    print("ready on " + base, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
