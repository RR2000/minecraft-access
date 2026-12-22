from datetime import datetime, timezone

from minecraft_access import console
from tests.conftest import sql
from tests.test_admin import admin

T = "2026-12-04T18:00:00.123456789Z"


def push(plugin, *lines):
    return plugin.post("/api/plugin/console", json={"lines": list(lines)})


def log(source, text, at=T):
    return {"source": source, "kind": "log", "at": at, "text": text}


def test_plugin_only(plugin, app):
    assert plugin.post("/api/plugin/console", json={"lines": []}, headers={}).status_code == 404
    assert plugin.post("/api/plugin/console", json={"lines": []}, ip="8.8.8.8").status_code == 404
    assert plugin.post("/api/plugin/console", json={"lines": "x"}).status_code == 400
    assert plugin.post("/api/plugin/console", json={"lines": [log("proxy", "x")] * 501}).status_code == 400


def test_lines_are_cleaned(plugin, app):
    r = push(plugin,
             log("proxy", "\x1b[32m[18:00:00 INFO]: [connected player] Friend_1 (/203.0.113.9:51234) has connected\x1b[0m"),
             log("proxy", "[18:00:01 WARN]: slow §aanswer from 2001:db8::1 and 2001:DB8::1"),
             log("beirut", "[18:00:02 ERROR]: Could not pass event"),
             log("beirut", "\tat org.bukkit.Something(Something.java:1)"),
             log("beirut", "[18:00:03 INFO]: <Friend_1> hello"),
             log("beirut", "[18:00:03 INFO]: [Not Secure] <Friend_1> hello"),
             log("beirut", "[18:00:04 INFO]: Friend_1 issued server command: /msg Other secret words"),
             log("beirut", "[18:00:05 INFO]: Friend_1 issued server command: /login hunter22"),
             log("beirut", "[18:00:06 INFO]: Friend_1 issued server command: /minecraft:tell Other psst"),
             log("beirut", "[18:00:07 INFO]: Friend_1 issued server command: /time set day"),
             log("BAD SOURCE", "x"), {"source": "proxy", "kind": "nope", "text": "x"},
             {"source": "beirut", "kind": "chat", "name": "Friend_1", "text": "hi from 10.0.0.1", "at": T},
             {"source": "proxy", "kind": "join", "name": "Friend_1", "text": "ignored"},
             {"source": "proxy", "kind": "join", "name": "bad name!"})
    assert r.get_json() == {"ok": True, "saved": 10}
    rows = sql("SELECT source, kind, level, name, text FROM console_lines ORDER BY id")
    texts = [x[4] for x in rows]
    def fp(ip):
        with app.app_context():
            return console.fingerprint(ip)
    assert not any("203.0.113.9" in t or "2001:db8" in t.lower() or "10.0.0.1" in t for t in texts)
    assert rows[0][2:] == ("info", None, f"[connected player] Friend_1 (/{fp('203.0.113.9')}:51234) has connected")
    assert texts[1] == f"slow answer from {fp('2001:db8::1')} and {fp('2001:db8::1')}"
    assert rows[1][2] == "warn"
    assert [x[2] for x in rows[2:4]] == ["error", "error"]          # the stack trace keeps the level
    assert texts[4] == "Friend_1 issued server command: /msg Other [hidden]"
    assert texts[5] == "Friend_1 issued server command: /login [hidden]"
    assert texts[6] == "Friend_1 issued server command: /minecraft:tell Other [hidden]"
    assert texts[7] == "Friend_1 issued server command: /time set day"
    assert rows[8] == ("beirut", "chat", "info", "Friend_1", f"hi from {fp('10.0.0.1')}")
    assert rows[9][:2] == ("proxy", "join") and rows[9][4] == ""


def test_not_an_address(app):
    assert console.mask_ips("Paper 1.21.4 build 26.3 at 18:00:01, 1.2.3.4.5") == "Paper 1.21.4 build 26.3 at 18:00:01, 1.2.3.4.5"
    assert "999.1.1.1" in console.mask_ips("999.1.1.1")


def test_only_the_admin_sees_it(make_browser, plugin):
    a = admin(make_browser)
    push(plugin, log("proxy", "[18:00:00 INFO]: hello console"))
    page = a.get("/admin/console").get_data(as_text=True)
    assert "hello console" in page and 'role="log"' in page
    appr = make_browser()
    a.post("/admin/approvers", {"email": "appr@example.invalid"})
    appr.login(sub="ap", email="appr@example.invalid")
    for p in ("/admin/console", "/admin/console/lines.json"):
        assert appr.get(p).status_code == 404
    assert appr.post("/admin/console/say", {"text": "x"}).status_code == 404
    anon = make_browser()
    assert anon.get("/admin/console").status_code == 302


def test_polling_and_filters(make_browser, plugin):
    a = admin(make_browser)
    push(plugin, log("proxy", "[18:00:00 INFO]: one"), log("beirut", "[18:00:00 WARN]: two"),
         {"source": "beirut", "kind": "chat", "name": "Friend_1", "text": "three", "at": T})
    j = a.get("/admin/console/lines.json").get_json()
    assert j["count"] == 3 and j["last"] == 3 and "three" in j["html"] and ">Friend_1<" in j["html"]
    assert a.get("/admin/console/lines.json?after=3").get_json()["count"] == 0
    push(plugin, log("proxy", "[18:00:00 INFO]: four"))
    j = a.get("/admin/console/lines.json?after=3").get_json()
    assert j["count"] == 1 and "four" in j["html"] and j["last"] == 4
    assert a.get("/admin/console/lines.json?level=warn").get_json()["count"] == 1
    assert a.get("/admin/console/lines.json?source=beirut").get_json()["count"] == 2
    assert a.get("/admin/console/lines.json?show=chat").get_json()["count"] == 1
    assert a.get("/admin/console/lines.json?q=FOUR").get_json()["count"] == 1
    assert a.get("/admin/console/lines.json?q=%25").get_json()["count"] == 0      # LIKE wildcards are literal
    j = a.get("/admin/console/lines.json?after=0&source=nowhere").get_json()
    assert j["count"] == 4                                                         # unknown filter = everything
    assert a.get("/admin/console/lines.json?before=2").get_json()["count"] == 1
    assert "two" in a.get("/admin/console?level=warn").get_data(as_text=True)


def test_html_is_escaped(make_browser, plugin):
    a = admin(make_browser)
    push(plugin, {"source": "lobby", "kind": "chat", "name": "Friend_1", "text": "<script>alert(1)</script>",
                  "at": T})
    for body in (a.get("/admin/console").get_data(as_text=True),
                 a.get("/admin/console/lines.json").get_json()["html"]):
        assert "<script>alert" not in body and "&lt;script&gt;" in body


def test_say(make_browser, plugin):
    a = admin(make_browser)
    r = a.post("/admin/console/say", {"target": "all", "text": "  Server  restarts §cin 5 minutes "})
    assert r.status_code == 302
    assert sql("SELECT kind, args FROM commands") == [("say", {"target": "all", "text": "Server restarts in 5 minutes"})]
    a.post("/admin/console/say", {"target": "world", "world": "beirut", "text": "hi beirut"})
    r = a.post("/admin/console/say", {"target": "player", "name": "Friend_1", "text": "hi you"},
               headers={"Accept": "application/json"})
    assert r.status_code == 400 and r.get_json()["field"] == "say-name" and "not online" in r.get_json()["message"]
    plugin.post("/api/plugin/status", json={"proxy": {"version": "Velocity 3.4.0"}, "worlds": [],
                                            "online": [{"name": "Friend_1", "world": "beirut"}]})
    page = a.get("/admin/console").get_data(as_text=True)
    assert '<option value="Friend_1">Friend_1 · beirut</option>' in page and '<option value="lobby">' in page
    assert a.get("/admin/console/lines.json?after=0").get_json()["online"] == [{"name": "Friend_1", "world": "beirut"}]
    assert "online" not in a.get("/admin/console/lines.json").get_json()
    a.post("/admin/console/say", {"target": "player", "name": "Friend_1", "text": "hi you"})
    a.post("/admin/console/say", {"target": "player", "name": "bad name", "text": "x"})
    a.post("/admin/console/say", {"target": "world", "world": "nowhere", "text": "x"})
    a.post("/admin/console/say", {"target": "all", "text": "   "})
    a.post("/admin/console/say", {"target": "world", "world": "lobby", "text": "hi lobby"})
    assert sql("SELECT count(*) FROM commands") == [(4,)]
    assert sql("SELECT args FROM commands ORDER BY id DESC LIMIT 1") == [({"target": "world", "world": "lobby",
                                                                           "text": "hi lobby"},)]
    assert sql("SELECT source FROM console_lines WHERE text = 'hi lobby'") == [("lobby",)]
    assert [x[0] for x in sql("SELECT kind FROM events WHERE kind LIKE 'console%%' ORDER BY id")] == ["console_say"] * 4
    r = a.post("/admin/console/say", {"target": "all", "text": "json"}, headers={"Accept": "application/json"})
    assert r.get_json()["ok"] is True
    r = a.post("/admin/console/say", {"target": "all", "text": ""}, headers={"Accept": "application/json"})
    assert r.status_code == 400 and r.get_json()["ok"] is False
    page = a.get("/admin/console").get_data(as_text=True)
    assert " everyone]" in page and " beirut]" in page and " Friend_1, private]" in page and " Lobby]" in page
    # the plugin's answer becomes a line, and a failed message is no alarm
    cid = plugin.get("/api/plugin/commands").get_json()["commands"][2]["id"]
    plugin.post(f"/api/plugin/commands/{cid}", json={"result": "failed", "message": "Friend_1 is not online"})
    assert sql("SELECT kind, level, text FROM console_lines WHERE kind = 'result'") == \
        [("result", "error", "Friend_1 is not online")]
    assert "failed in the last day" not in a.get("/admin/").get_data(as_text=True)
    # the page follows the answer of what it sent
    done = {"done": True, "ok": False, "message": "Friend_1 is not online"}
    assert a.get(f"/admin/console/queued/{cid}.json").get_json() == done
    fresh = a.post("/admin/console/say", {"target": "all", "text": "later"},
                   headers={"Accept": "application/json"}).get_json()["command"]
    assert a.get(f"/admin/console/queued/{fresh}.json").get_json() == {"done": False, "ok": False, "message": None}
    assert a.get("/admin/console/queued/999999.json").status_code == 404
    r = a.post("/admin/console/say", {"target": "player", "name": "bad name", "text": "x"},
               headers={"Accept": "application/json"})
    assert r.get_json()["field"] == "say-name"


def test_the_admin_is_never_limited(app, make_browser):
    """Raoul, 22/12/2026: several messages in a row were refused. The admin sends as many as they like."""
    a = admin(make_browser)
    for _ in range(40):
        r = a.post("/admin/console/say", {"target": "all", "text": "x"}, headers={"Accept": "application/json"})
        assert r.status_code == 200 and r.get_json()["ok"] is True
    for _ in range(25):
        r = a.post("/admin/console/command", {"world": "beirut", "command": "list"},
                   headers={"Accept": "application/json"})
        assert r.status_code == 200, r.get_json()
    assert sql("SELECT count(*) FROM commands") == [(65,)]
    # any other role keeps the limit, answered like the other errors of the forms
    from flask import g
    with app.test_request_context("/admin/console/say", base_url="https://minecraft.test"):
        g.user = {"role": "approver"}
        assert [console.too_many("console_say", 30, 60) for _ in range(31)] == [False] * 30 + [True]
        g.user = {"role": "admin"}
        assert console.too_many("console_say", 30, 60) is False


def test_console_command(make_browser, plugin):
    a = admin(make_browser)
    a.post("/admin/console/command", {"world": "beirut", "command": "/time set day"})
    assert sql("SELECT kind, args FROM commands") == [("console", {"world": "beirut", "command": "time set day"})]
    for bad in ("stop", "minecraft:stop", "OP Friend_1", "whitelist off", "save-off",
                "execute as @a run op Friend_1", "execute if entity @p run minecraft:STOP"):
        r = a.post("/admin/console/command", {"world": "beirut", "command": bad}, headers={"Accept": "application/json"})
        assert r.status_code == 400, bad
    a.post("/admin/console/command", {"world": "nowhere", "command": "list"})
    assert sql("SELECT count(*) FROM commands") == [(1,)]
    ev = sql("SELECT kind, person_id, details FROM events WHERE kind = 'console_command'")
    assert len(ev) == 1 and ev[0][1] is not None and ev[0][2]["command"] == "time set day"
    cid = plugin.get("/api/plugin/commands").get_json()["commands"][0]["id"]
    plugin.post(f"/api/plugin/commands/{cid}", json={"result": "done", "message": "Set the time to 1000"})
    page = a.get("/admin/console").get_data(as_text=True)
    assert "/time set day" in page and "Set the time to 1000" in page
    assert console.denied_word("say stop it") is None and console.denied_word("execute run run stop") == "stop"
    # a world the plugin reports asleep: refused at once, with the field to change
    plugin.post("/api/plugin/status", json={"proxy": {"version": "Velocity 3.4.0"}, "online": [],
                                            "worlds": [{"name": "beirut", "status": "asleep", "version": None,
                                                        "players": 0}]})
    r = a.post("/admin/console/command", {"world": "beirut", "command": "list"}, headers={"Accept": "application/json"})
    assert r.status_code == 400 and r.get_json()["field"] == "cmd-world" and "asleep" in r.get_json()["message"]


def test_retention(plugin, app):
    # "new" is stamped now: the fixed T of the other tests is older than the 3 days kept once a few days have passed
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    push(plugin, log("proxy", "old", at="2026-11-01T00:00:00Z"), log("proxy", "new", at=now))
    with app.app_context():
        from minecraft_access import db
        with db.tx() as cur:
            console.housekeeping(cur)
    assert sql("SELECT text FROM console_lines") == [("new",)]
