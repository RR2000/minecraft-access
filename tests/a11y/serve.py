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
        # the admin (signed in by the fake IdP) plays from Java and Bedrock: one Bedrock name linked, one that can be,
        # one never seen online yet
        c.execute("""INSERT INTO people (sub, email, email_verified, name, last_login)
                     VALUES ('raoul', 'raoul@example.invalid', true, 'Raoul', now())""")
        for n, prem, bid in (("Raoul_J", False, None), ("RaoulPro", True, None),
                             (".Raoul_Phone", True, "00000000-0000-0000-0009-000000000001"),
                             (".Raoul_Tab", True, "00000000-0000-0000-0009-000000000002"), (".Raoul_New", True, None)):
            c.execute("""INSERT INTO names (name, premium, uuid, status, person_id, password_hash, bedrock_id)
                         VALUES (%s, %s, %s, 'active', 3, %s, %s)""",
                      (n, prem, game.offline_uuid(n), None if prem else game.hash_password("demo-pass-1"), bid))
        c.execute("UPDATE names SET linked_to = (SELECT id FROM names WHERE name = 'Raoul_J') WHERE name = '.Raoul_Phone'")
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
        lines = [
            ("proxy", "log", "info", None, "Booting up Velocity 3.4.0..."),
            ("proxy", "log", "info", None, "[minecraft-gate]: minecraft-gate ready: 12 active names in the local copy"),
            ("proxy", "log", "info", None, "[connected player] Marco_99 (/ip-3f9a2c1d:51234) has connected"),
            ("proxy", "join", "info", "Marco_99", ""),
            ("sbambapuncs", "switch", "info", "Marco_99", ""),
            ("sbambapuncs", "log", "info", None, "Marco_99 joined the game"),
            ("sbambapuncs", "chat", "info", "Marco_99", "hi! anyone up for the nether tonight?"),
            ("sbambapuncs", "log", "warn", None, "Can't keep up! Is the server overloaded? Running 2034ms or 40 ticks behind"),
            ("sbambapuncs", "log", "info", None, "Marco_99 issued server command: /msg Guest [hidden]"),
            ("proxy", "say", "info", None, "Server restarts in 5 minutes, sorry!"),
            ("proxy", "result", "info", None, "sent to 2 players"),
            ("sbambapuncs", "command", "info", None, "/time set day"),
            ("sbambapuncs", "result", "info", None, "Set the time to 1000"),
            ("val-di-susa", "log", "error", None, "Could not pass event EntityDamageEvent to SomePlugin v1.2 "
                                                  "java.lang.NullPointerException: Cannot invoke \"Object.toString()\""),
            ("val-di-susa", "log", "error", None, "    at com.example.SomePlugin.onDamage(SomePlugin.java:42) "
                                                  "~[SomePlugin-1.2.jar:?]"),
            ("lobby", "chat", "info", "Guest", "where do I find the worlds? "
                                                "averyveryveryverylongwordwithoutanyspacesthatmustwrapinsteadofscrolling"),
            ("proxy", "leave", "info", "Guest", ""),
        ]
        for i, (src, kind, level, name, text) in enumerate(lines):
            c.execute("""INSERT INTO console_lines (at, source, kind, level, name, text)
                         VALUES (now() - make_interval(secs => %s), %s, %s, %s, %s, %s)""",
                      ((len(lines) - i) * 7, src, kind, level, name, text))
        # world settings: Marco and the admin look after tbilisi; one change waiting, one kept, one refused; a lock
        c.execute("INSERT INTO world_owners (world, person_id, added_by) VALUES ('tbilisi', 1, 3), ('tbilisi', 3, 3)")
        c.execute("INSERT INTO world_setting_locks (world, setting, locked_by) VALUES ('tbilisi', 'pvp', 3)")
        c.execute("""INSERT INTO world_setting_changes (world, setting, value, status, reason, commit_sha, requested_by,
                                                        requested_at, closed_at) VALUES
                     ('tbilisi', 'keep_inventory', 'true', 'committed', NULL, '0123456', 1,
                      now() - interval '2 hours', now() - interval '110 minutes'),
                     ('tbilisi', 'channel', '"pinned"', 'rejected', 'Paper has no stable build of 26.3 yet', NULL, 1,
                      now() - interval '1 hour', now() - interval '50 minutes'),
                     ('tbilisi', 'difficulty', '"normal"', 'pending', NULL, NULL, 1, now() - interval '3 minutes', NULL),
                     ('tbilisi', 'random_tick_speed', '5', 'pending', NULL, NULL, 1, now() - interval '2 minutes',
                      NULL)""")
        c.execute("""INSERT INTO world_setting_changes (world, setting, value, status, requested_by, requested_at,
                                                        applied_at) VALUES
                     ('tbilisi', 'fall_damage', 'false', 'applied', 1, now() - interval '40 minutes',
                      now() - interval '38 minutes')""")
        # restarts: one done, one waiting for the next restart (the page offers "Restart now")
        c.execute("""INSERT INTO world_restarts (world, mode, status, message, requested_by, requested_at, started_at,
                                                 finished_at) VALUES
                     ('tbilisi', 'now', 'done', '1 setting applied, the world is starting', 1,
                      now() - interval '40 minutes', now() - interval '39 minutes', now() - interval '38 minutes'),
                     ('tbilisi', 'next', 'requested', NULL, 1, now() - interval '3 minutes', NULL, NULL)""")


def world_settings_file():
    """A file as ferraglia writes it (tools/minecraft_world_settings.py export, every setting of ferraglia's whitelist:
    tests/world_settings_sample.json), fresh at every start; keep_inventory waits for the next start."""
    from datetime import datetime, timezone
    with open(os.path.join(os.path.dirname(HERE), "world_settings_sample.json"), encoding="utf-8") as f:
        d = json.load(f)
    d["generated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    t = d["worlds"]["tbilisi"]
    t["values"]["keep_inventory"] = True
    t["applied"]["keep_inventory"] = False
    path = os.path.join(HERE, "world-settings.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return path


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
        "MC_VERSIONS_FILE": os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                         "versions_sample.json"),
        "MC_WORLD_SETTINGS_FILE": world_settings_file(),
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
                      "/admin/security", "/admin/console", "/admin/versions", "/admin/log", "/admin/approvers", "/admin/people/3",
                      "/account/bedrock/8/link?java=6", "/worlds/tbilisi/settings",
                      "/worlds/tbilisi/settings?open=all", "/worlds/skyblock/settings",
                      "/worlds/beirut/settings"],
        # also at 320 px (the narrowest phone): no horizontal scroll
        "narrow": ["/", "/account", "/admin/worlds", "/worlds/tbilisi/settings?open=all"],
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
