"""The /api/v1 for scripts and the Claude sessions (README, "API"; ferraglia docs/api-access.md): Zitadel tokens from
the fake introspection endpoint, the admin only, read and write, the pages kept for a signed-in person. Synthetic data."""
import base64
import logging

import pytest

from tests.conftest import API_PROJECT, sql
from tests.test_admin import admin
from tests.test_world_settings import owner, restart_commands, restarts, save, settings_file  # noqa: F401

ROLES = f"urn:zitadel:iam:org:project:{API_PROJECT}:roles"
READ = {ROLES: {"api.read": {}}}
WRITE = {ROLES: {"api.read": {}, "api.write": {}}}


def acts_for(sub):
    return {"urn:zitadel:iam:user:metadata": {"acts_for": base64.b64encode(sub.encode()).decode()}}


def token(**claims):
    t = {"active": True, "sub": "900", "username": "raoul-claude", "aud": [API_PROJECT, "x"]}
    t.update(claims)
    return t


@pytest.fixture
def api(app, idp, make_browser):
    """The admin signed in once (the person exists), and raoul-claude's read and write tokens acting for them."""
    admin(make_browser)
    idp.api_tokens.update({"read": token(**READ, **acts_for("raoul")), "write": token(**WRITE, **acts_for("raoul"))})
    c = app.test_client()

    class A:
        def get(self, path, tok="read"):
            return c.get(path, base_url="https://minecraft.test", headers={"Authorization": "Bearer " + tok})

        def post(self, path, json=None, tok="write"):
            return c.post(path, base_url="https://minecraft.test", json=json if json is not None else {},
                          headers={"Authorization": "Bearer " + tok})
    return A()


def game_is_up(plugin, online=()):
    plugin.post("/api/plugin/status", json={"proxy": {"version": "Velocity 3.4.0"},
                                            "worlds": [{"name": "beirut", "status": "online", "players": len(online)},
                                                       {"name": "tbilisi", "status": "asleep"}],
                                            "online": [{"name": n, "world": "beirut"} for n in online]})


def test_reads(api, plugin):
    game_is_up(plugin, ["Friend_1"])
    st = api.get("/api/v1/status")
    assert st.status_code == 200 and st.json["access"] == "read" and st.json["online"] == 1
    worlds = {w["name"]: w for w in st.json["worlds"]}
    assert worlds["beirut"]["status"] == "online" and worlds["beirut"]["players"] == 1
    assert worlds["tbilisi"]["status"] == "asleep" and worlds["tbilisi"]["owners"] == []
    assert st.headers["Cache-Control"] == "no-store" and "Set-Cookie" not in st.headers
    on = api.get("/api/v1/online").json["players"]
    assert [(p["name"], p["world"]) for p in on] == [("Friend_1", "beirut")] and "T" in on[0]["since"]
    plugin.post("/api/plugin/console", json={"lines": [
        {"source": "beirut", "kind": "chat", "name": "Friend_1", "text": "hello from 10.0.0.1",
         "at": "2026-12-22T18:00:00Z"}]})
    lines = api.get("/api/v1/console?show=chat").json
    assert [(x["kind"], x["name"]) for x in lines["lines"]] == [("chat", "Friend_1")]
    assert "10.0.0.1" not in lines["lines"][0]["text"]
    assert api.get(f"/api/v1/console?after={lines['last']}").json["lines"] == []
    assert api.get("/api/v1/console?after=-1").status_code == 400


def test_world_settings_read(api, settings_file):  # noqa: F811
    r = api.get("/api/v1/worlds/tbilisi/settings")
    assert r.status_code == 200 and r.json["game"] is True and r.json["state"] == "active"
    s = {x["name"]: x for x in r.json["settings"]}
    assert s["difficulty"]["value"] == "hard" and s["difficulty"]["choices"] == ["peaceful", "easy", "normal", "hard"]
    assert s["difficulty"]["state"] == "applied" and s["difficulty"]["pending"] is None
    assert api.get("/api/v1/worlds/nowhere/settings").status_code == 404
    settings_file("not json")
    assert api.get("/api/v1/worlds/tbilisi/settings").json["error"] == "settings_not_available"


def test_say(api, plugin):
    r = api.post("/api/v1/say", {"text": "  Server restarts §cin 5 minutes "})
    assert r.status_code == 202 and r.json["to"] == "everyone"
    cid = r.json["command"]
    assert sql("SELECT kind, args FROM commands WHERE id = %s", (cid,)) == \
        [("say", {"target": "all", "text": "Server restarts in 5 minutes"})]
    assert sql("SELECT source, kind, text FROM console_lines") == [("proxy", "say", "Server restarts in 5 minutes")]
    assert sql("SELECT kind, details->>'via' FROM events WHERE kind = 'console_say'") == [("console_say", "api")]
    assert api.post("/api/v1/say", {"text": "hi beirut", "target": "world", "world": "beirut"}).json["to"] == "beirut"
    assert api.post("/api/v1/say", {"text": "hi", "target": "world", "world": "lobby"}).status_code == 202
    bad = api.post("/api/v1/say", {"text": "x", "target": "world", "world": "nowhere"})
    assert bad.status_code == 400 and bad.json["error"] == "c_bad_world" and bad.json["message"] == "Choose a world."
    off = api.post("/api/v1/say", {"text": "x", "target": "player", "name": "Friend_1"})
    assert off.json["error"] == "c_player_offline" and "Friend_1 is not online" in off.json["message"]
    assert api.post("/api/v1/say", {"text": "   "}).json["error"] == "c_say_empty"
    assert api.post("/api/v1/say", {"target": "everyone", "text": "x"}).json["error"] == "target"
    assert api.post("/api/v1/say", {"nope": 1}).json["error"] == "json"
    # how it went: the plugin's answer
    done = api.get(f"/api/v1/commands/{cid}")
    assert done.json["status"] == "new" and done.json["done"] is False
    plugin.get("/api/plugin/commands")                  # the plugin takes them
    plugin.post(f"/api/plugin/commands/{cid}", json={"result": "done", "message": "sent to 3 players"})
    done = api.get(f"/api/v1/commands/{cid}").json
    assert done["status"] == "done" and done["done"] is True and done["result"] == "sent to 3 players"
    assert api.get("/api/v1/commands/999999").status_code == 404


def test_wake_and_sleep(api):
    r = api.post("/api/v1/worlds/beirut/wake")
    assert r.status_code == 202
    assert api.post("/api/v1/worlds/tbilisi/sleep").status_code == 202
    assert sql("SELECT kind, args FROM commands ORDER BY id") == [("wake", {"world": "beirut"}),
                                                                ("sleep", {"world": "tbilisi"})]
    assert sql("SELECT kind, details->>'via' FROM events WHERE kind LIKE 'world_%%' ORDER BY id") == \
        [("world_wake", "api"), ("world_sleep", "api")]
    assert api.post("/api/v1/worlds/nowhere/wake").status_code == 404
    assert api.post("/api/v1/worlds/beirut/backup").json["error"] == "unknown_action"


def test_restart_to_apply_settings(api, make_browser, settings_file):  # noqa: F811
    r = api.post("/api/v1/worlds/tbilisi/restart")
    assert r.status_code == 409 and r.json["error"] == "f_ws_restart_nothing" and restarts() == []
    o, _ = owner(make_browser, admin(make_browser))
    save(o, apply="next", difficulty="easy")
    assert api.get("/api/v1/worlds/tbilisi/settings").json["state"] == "next"
    r = api.post("/api/v1/worlds/tbilisi/restart")
    assert r.status_code == 202
    assert restarts() == [("tbilisi", "next", "cancelled"), ("tbilisi", "now", "requested")]
    assert restart_commands()[-1] == {"world": "tbilisi", "mode": "now", "restart": r.json["restart"]}
    assert sql("SELECT kind FROM commands WHERE id = %s", (r.json["command"],)) == [("settings_restart",)]
    busy = api.post("/api/v1/worlds/tbilisi/restart")
    assert busy.status_code == 409 and busy.json["error"] == "f_ws_restart_busy"
    s = api.get("/api/v1/worlds/tbilisi/settings").json
    assert s["state"] == "applying" and s["restart"]["mode"] == "now"
    assert {x["name"]: x for x in s["settings"]}["difficulty"]["pending"]["value"] == "easy"


def test_read_token_cannot_write(api):
    for path in ("/api/v1/say", "/api/v1/worlds/beirut/wake", "/api/v1/worlds/beirut/restart"):
        r = api.post(path, {"text": "x"}, tok="read")
        assert r.status_code == 403 and r.json["error"] == "API_READ_ONLY", path
    assert sql("SELECT count(*) FROM commands") == [(0,)]


def test_bad_tokens(api, idp, app, make_browser):
    idp.api_tokens.update({
        "inactive": {"active": False},
        "other-issuer": token(iss="https://evil.example", **READ, **acts_for("raoul")),
        "other-project": token(aud=["999"], **acts_for("raoul"),
                               **{"urn:zitadel:iam:org:project:roles": {"api.read": {}}}),
        "norole": token(**acts_for("raoul")),
        "nobody": token(**READ, **acts_for("never-signed-in")),
    })
    for tok in ("inactive", "garbage", "other-issuer", "other-project"):
        r = api.get("/api/v1/status", tok=tok)
        assert r.status_code == 401 and r.json == {"error": "unauthorized"}, tok
    assert app.test_client().get("/api/v1/status").status_code == 401        # no token
    assert api.get("/api/v1/status", tok="norole").json["error"] == "API_NO_ROLE"
    assert api.get("/api/v1/status", tok="nobody").json["error"] == "API_NO_ACCOUNT"
    # a person of the app who is not the admin
    make_browser().login(sub="friend", email="friend@example.invalid", name="Friend")
    idp.api_tokens["friend"] = token(sub="friend", **READ)
    r = api.get("/api/v1/status", tok="friend")
    assert r.status_code == 403 and r.json["error"] == "API_NOT_ADMIN"


def test_own_token_without_acts_for(api, idp):
    idp.api_tokens["own"] = token(sub="raoul", username="raoul", **READ)
    assert api.get("/api/v1/status", tok="own").status_code == 200


def test_pages_stay_for_a_signed_in_person(api):
    for path in ("/admin/", "/admin/console", "/account", "/admin/approvers"):
        r = api.get(path, tok="write")
        assert r.status_code == 403 and r.json["error"] == "API_SESSION_ONLY", path
    for path in ("/admin/approvers", "/admin/console/command", "/admin/online/ban", "/logout"):
        r = api.post(path, {}, tok="write")
        assert r.status_code == 403 and r.json["error"] == "API_SESSION_ONLY", path
    assert sql("SELECT count(*) FROM commands") == [(0,)]


def test_cache_and_zitadel_down(api, idp):
    before = idp.introspections
    assert api.get("/api/v1/status").status_code == 200
    assert api.get("/api/v1/online").status_code == 200
    assert idp.introspections == before + 1
    idp.introspection_down = True
    assert api.get("/api/v1/status", tok="write").status_code == 401
    idp.introspection_down = False
    assert api.get("/api/v1/status", tok="write").status_code == 200


def test_off_without_the_client(api, app, monkeypatch):
    monkeypatch.setitem(app.config["MC"], "API_CLIENT_SECRET", "")
    assert api.get("/api/v1/status").status_code == 401


def test_unknown_routes_answer_json(api):
    r = api.get("/api/v1/nothing")
    assert r.status_code == 404 and r.json == {"error": 404}
    assert api.get("/api/v1/say").status_code == 405


def test_token_never_logged(api, idp, caplog):
    idp.api_tokens["nobody-secret-value"] = token(**READ, **acts_for("x"))
    with caplog.at_level(logging.DEBUG):
        api.get("/api/v1/status", tok="nobody-secret-value")
    assert "nobody-secret-value" not in caplog.text
