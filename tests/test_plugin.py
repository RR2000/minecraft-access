from minecraft_access import game, notify
from tests.conftest import BASE, PLUGIN_TOKEN, sql


def test_only_the_plugin_gets_in(app, plugin):
    assert plugin.get("/api/plugin/names").status_code == 200
    assert plugin.get("/api/plugin/names", headers={}).status_code == 404
    assert plugin.get("/api/plugin/names", headers={"Authorization": "Bearer nope"}).status_code == 404
    assert plugin.get("/api/plugin/names", ip="8.8.8.8").status_code == 404
    proxied = dict(plugin.headers, **{"X-Real-IP": "1.2.3.4"})
    assert plugin.get("/api/plugin/names", headers=proxied).status_code == 404
    # the public port never answers the plugin API, even with the token
    c = app.test_client()
    r = c.get("/api/plugin/names", base_url=BASE, headers={"Authorization": "Bearer " + PLUGIN_TOKEN},
              environ_base={"REMOTE_ADDR": "10.0.1.7"})
    assert r.status_code == 404


def add_name(name, status, premium=False, pw=None, operator=False):
    sql("INSERT INTO people (sub) VALUES (%s) ON CONFLICT DO NOTHING", ("s-" + name,))
    pid = sql("SELECT id FROM people WHERE sub = %s", ("s-" + name,))[0][0]
    sql("""INSERT INTO names (name, premium, uuid, status, person_id, password_hash, operator)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (name, premium, game.offline_uuid(name), status, pid, game.hash_password(pw) if pw else None, operator))


def test_names_full_and_delta(plugin):
    add_name("Active", "active", pw="password-one")
    add_name("Premium", "active", premium=True, operator=True)
    add_name("Pending", "requested", pw="password-two")
    r = plugin.get("/api/plugin/names").get_json()
    by = {n["name"]: n for n in r["names"]}
    assert set(by) == {"Active", "Premium", "Pending"} and r["more"] is False
    a = by["Active"]
    assert a["active"] and a["password"].startswith("$2a$10$") and a["librelogin"]["algo"] == "BCrypt-2A"
    assert a["uuid"] == str(game.offline_uuid("Active"))
    assert by["Premium"]["password"] is None and by["Premium"]["operator"] is True
    assert by["Pending"]["password"] is None and by["Pending"]["active"] is False   # no hash until approved
    v = r["version"]
    assert plugin.get(f"/api/plugin/names?after={v}").get_json()["names"] == []
    sql("UPDATE names SET status = 'suspended' WHERE name = 'Active'")
    d = plugin.get(f"/api/plugin/names?after={v}").get_json()
    assert [(n["name"], n["active"], n["password"]) for n in d["names"]] == [("Active", False, None)]
    assert d["version"] > v
    assert plugin.get("/api/plugin/names?after=x").status_code == 400


def test_status_worlds_and_online(browser, plugin):
    body = {"proxy": {"version": "3.4.0"},
            "worlds": [{"name": "sbambapuncs", "status": "online", "version": "26.3", "players": 2},
                       {"name": "beirut", "status": "asleep", "version": "26.3"},
                       {"name": "BAD NAME", "status": "online"}, {"name": "x", "status": "maybe"}],
            "online": [{"name": "Friend_1", "world": "sbambapuncs"}, {"name": "Other", "world": None},
                       {"name": "no spaces!"}]}
    assert plugin.post("/api/plugin/status", json=body).status_code == 200
    assert sorted(sql("SELECT name, status FROM worlds")) == [("_proxy", "online"), ("beirut", "asleep"),
                                                             ("sbambapuncs", "online")]
    assert sorted(sql("SELECT name, world FROM online")) == [("Friend_1", "sbambapuncs"), ("Other", None)]
    st = browser.get("/status.json")
    assert st.headers["Access-Control-Allow-Origin"] == "https://raoulrondinella.dev"
    j = st.get_json()
    w = {m["name"]: m for m in j["worlds"]}
    assert j["lobby"] == "online" and j["version"] == "26.3"
    assert w["sbambapuncs"]["status"] == "online" and w["sbambapuncs"]["players"] == 2
    assert w["val-di-susa"]["status"] == "?"
    page = browser.get("/").get_data(as_text=True)
    assert 'data-state="online"' in page and 'data-state="asleep"' in page
    # next report: Other left
    plugin.post("/api/plugin/status", json={"worlds": [], "online": [{"name": "Friend_1", "world": "sbambapuncs"}]})
    assert sql("SELECT name FROM online") == [("Friend_1",)]
    plugin.post("/api/plugin/status", json={"online": []})
    assert sql("SELECT count(*) FROM online") == [(0,)]
    assert plugin.post("/api/plugin/status", data="nope", headers=dict(plugin.headers)).status_code == 400


def test_stale_status_shows_unknown(browser, plugin):
    plugin.post("/api/plugin/status", json={"worlds": [{"name": "beirut", "status": "online"}]})
    sql("UPDATE worlds SET updated_at = now() - interval '10 minutes'")
    j = browser.get("/status.json").get_json()
    assert j["lobby"] == "?" and {m["name"]: m["status"] for m in j["worlds"]}["beirut"] == "?"


def test_commands_queue(plugin):
    sql("""INSERT INTO commands (kind, args) VALUES ('wake', '{"world": "beirut"}'),
           ('kick', '{"name": "Friend_1", "reason": null}')""")
    c = plugin.get("/api/plugin/commands").get_json()["commands"]
    assert [(x["kind"], x["args"]) for x in c] == [("wake", {"world": "beirut"}),
                                                   ("kick", {"name": "Friend_1", "reason": None})]
    assert plugin.get("/api/plugin/commands").get_json()["commands"] == []      # taken: not handed out twice
    assert plugin.post(f"/api/plugin/commands/{c[0]['id']}", json={"result": "done"}).status_code == 200
    assert plugin.post(f"/api/plugin/commands/{c[0]['id']}", json={"result": "done"}).status_code == 404
    assert plugin.post(f"/api/plugin/commands/{c[1]['id']}", json={"result": "maybe"}).status_code == 400
    # taken without a result for more than 2 minutes: handed out again
    sql("UPDATE commands SET taken_at = now() - interval '3 minutes' WHERE status = 'taken'")
    again = plugin.get("/api/plugin/commands").get_json()["commands"]
    assert [x["id"] for x in again] == [c[1]["id"]]
    plugin.post(f"/api/plugin/commands/{c[1]['id']}", json={"result": "failed", "message": "not online"})
    assert sorted(sql("SELECT status, result FROM commands")) == [("done", None), ("failed", "not online")]


def test_refused_logins_and_bursts(plugin):
    items = [{"name": "Thief", "reason": "wrong_password", "ip": "203.0.113.9"} for _ in range(10)]
    items.append({"name": "x", "reason": "NOT VALID", "ip": "1.1.1.1"})
    assert plugin.post("/api/plugin/refused", json={"attempts": items}).get_json()["saved"] == 10
    rows = sql("SELECT DISTINCT name, reason, source FROM refused_logins")
    assert len(rows) == 1 and rows[0][0] == "Thief" and len(rows[0][2]) == 16
    assert not sql("SELECT 1 FROM refused_logins WHERE source LIKE %s", ("%203.0.113%",))
    ha = [m for m in notify.outbox if m["to"] == "home-assistant"]
    assert len(ha) == 1 and "burst" in ha[0]["subject"]
    plugin.post("/api/plugin/refused", json={"attempts": items[:3]})
    assert len([m for m in notify.outbox if m["to"] == "home-assistant"]) == 1      # once every 30 minutes


def test_housekeeping(app):
    from minecraft_access import plugin_api
    sql("INSERT INTO worlds (name, status, updated_at) VALUES ('_proxy', 'online', now() - interval '10 minutes')")
    sql("INSERT INTO online (name, updated_at) VALUES ('Old', now() - interval '10 minutes')")
    sql("INSERT INTO used_links (hash, expires_at) VALUES ('h', now() - interval '1 minute')")
    with app.app_context():
        plugin_api.housekeeping()
    assert sql("SELECT count(*) FROM online") == [(0,)] and sql("SELECT count(*) FROM used_links") == [(0,)]
    assert any("silent" in m["subject"] for m in notify.outbox if m["to"] == "home-assistant")
