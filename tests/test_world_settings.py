"""World settings managed by the players (#15): owners, the Settings page, locks, the host commands of ferraglia."""
import json
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

from minecraft_access import notify
from tests.conftest import sql
from tests.test_admin import admin

WHITELIST = {
    "piston_duplication": {"type": "bool"},
    "difficulty": {"type": "choice", "values": ["peaceful", "easy", "normal", "hard"]},
    "keep_inventory": {"type": "bool"},
    "pvp": {"type": "bool"},
    "channel": {"type": "choice", "values": ["latest-stable", "pinned"]},
}
TBILISI = {"piston_duplication": True, "difficulty": "hard", "keep_inventory": False, "pvp": True,
           "channel": "latest-stable"}


def export(game=True, applied="same", generated=None, **worlds):
    """A file as tools/minecraft_world_settings.py export writes it (ferraglia)."""
    ws = {"tbilisi": dict(TBILISI), "skyblock": {"piston_duplication": False}, **worlds}
    out = {}
    for w, values in ws.items():
        a = dict(values) if applied == "same" else (applied.get(w) if isinstance(applied, dict) else None)
        out[w] = {"values": values, "applied": a if game else None, "channel": values.get("channel", "latest-stable"),
                  "version": None}
    return {"generated_at": (generated or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
            "machine": "prod" if game else "develop", "commit": "abc1234", "game": game, "anchor": "26.3",
            "whitelist": WHITELIST, "worlds": out}


@pytest.fixture
def settings_file(app, tmp_path, monkeypatch):
    path = tmp_path / "world-settings.json"
    monkeypatch.setitem(app.config["MC"], "WORLD_SETTINGS_FILE", str(path))

    def write(d):
        path.write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")
    write(export())
    return write


def person(make_browser, sub, name):
    b = make_browser()
    b.login(sub=sub, email=f"{sub}@example.invalid", name=name)
    return b, sql("SELECT id FROM people WHERE sub = %s", (sub,))[0][0]


def owner(make_browser, a, world="tbilisi", sub="own", name="Owner"):
    b, pid = person(make_browser, sub, name)
    assert a.post(f"/admin/world-owners/{world}", {"person": pid}).status_code == 302
    return b, pid


def page(b, world="tbilisi"):
    return b.get(f"/worlds/{world}/settings").get_data(as_text=True)


def ha():
    return [json.loads(m["body"]) for m in notify.outbox if m["to"] == "home-assistant"]


def run(app, *args, stdin=None):
    return app.test_cli_runner().invoke(args=["world-settings", *args], input=stdin)


def form(b, world="tbilisi"):
    """The fields of the Settings page as a browser would send them untouched: every v_<setting> on its original."""
    html = page(b, world)
    return {f"v_{k}": v for k, v in re.findall(r'name="o_([a-z_]+)" value="([^"]*)"', html)} | \
        {f"o_{k}": v for k, v in re.findall(r'name="o_([a-z_]+)" value="([^"]*)"', html)}


def save(b, world="tbilisi", apply="next", fields=None, **values):
    """One save of the page with some fields changed (values as the form writes them: "easy", "on", "5")."""
    data = dict(fields if fields is not None else form(b, world))
    data.update({f"v_{k}": v for k, v in values.items()})
    if apply is not None:
        data["apply"] = apply
    return b.post(f"/worlds/{world}/settings", data)


def restarts():
    return sql("SELECT world, mode, status FROM world_restarts ORDER BY id")


def restart_commands():
    return [args for (args,) in sql("SELECT args FROM commands WHERE kind = 'settings_restart' ORDER BY id")]


def test_who_sees_the_page(make_browser, settings_file):
    a = admin(make_browser)
    assert make_browser().get("/worlds/tbilisi/settings").status_code == 302          # sign in first
    other, _ = person(make_browser, "other", "Other")
    assert other.get("/worlds/tbilisi/settings").status_code == 404                  # not an owner
    o, _ = owner(make_browser, a)
    assert "Owners of this world: Owner." in page(o)
    assert o.get("/worlds/beirut/settings").status_code == 404                       # owner of another world
    assert a.get("/worlds/beirut/settings").status_code == 200                       # the admin sees every world
    assert a.get("/worlds/nowhere/settings").status_code == 404
    # the account page links the worlds of the owner, not the others'
    assert 'href="/worlds/tbilisi/settings"' in o.get("/account").get_data(as_text=True)
    assert "/settings" not in other.get("/account").get_data(as_text=True)
    # an approver is not an owner
    a.post("/admin/approvers", {"email": "appr@example.invalid"})
    appr, _ = person(make_browser, "appr", "Approver")
    assert appr.get("/worlds/tbilisi/settings").status_code == 404
    assert appr.post("/admin/world-settings/tbilisi/difficulty/lock").status_code == 404


def test_owners_in_the_panel(make_browser, settings_file):
    a = admin(make_browser)
    _, pid = owner(make_browser, a)
    worlds = a.get("/admin/worlds").get_data(as_text=True)
    assert 'id="w-tbilisi"' in worlds and f'href="/admin/people/{pid}">Owner</a>' in worlds
    assert 'href="/worlds/tbilisi/settings"' in worlds
    a.post("/admin/world-owners/tbilisi", {"person": pid})                            # twice: still one
    assert "already an owner" in a.get("/admin/worlds").get_data(as_text=True)
    assert sql("SELECT world, person_id FROM world_owners") == [("tbilisi", pid)]
    assert a.post("/admin/world-owners/nowhere", {"person": pid}).status_code == 404
    assert a.post("/admin/world-owners/tbilisi", {"person": 999}).status_code == 400
    a.post(f"/admin/world-owners/tbilisi/{pid}/remove")
    assert sql("SELECT count(*) FROM world_owners") == [(0,)]
    assert a.post(f"/admin/world-owners/tbilisi/{pid}/remove").status_code == 400
    assert [k for (k,) in sql("SELECT kind FROM events WHERE kind LIKE 'world_owner%%' ORDER BY id")] == \
        ["world_owner_added", "world_owner_removed"]


def test_no_file_yet(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    settings_file("{not json")
    assert "data-settings-empty" in page(o)
    o.post("/worlds/tbilisi/settings", {"apply": "now", "v_difficulty": "easy"})
    assert "not available right now" in page(o)
    assert sql("SELECT count(*) FROM world_setting_changes") == [(0,)] and restarts() == []


def test_one_save(make_browser, settings_file):
    a = admin(make_browser)
    o, pid = owner(make_browser, a)
    html = page(o)
    for label in ("Piston duplication", "Difficulty", "Keep inventory", "PvP", "Minecraft version"):
        assert label in html
    assert 'data-setting-state="applied"' in html and "data-settings-test" not in html
    # one form, one save with two choices; the world is active
    assert html.count("<form class=\"form settings-form\"") == 1 and html.count('name="apply" value="now"') == 1
    assert 'data-world-state="active"' in html and "data-world-restart" not in html
    # several fields in one save
    r = save(o, apply="next", difficulty="easy", keep_inventory="on", pvp="off")
    assert r.status_code == 302 and r.headers["Location"].endswith("/worlds/tbilisi/settings")
    assert sql("SELECT setting, value, status, requested_by FROM world_setting_changes ORDER BY id") == \
        [("difficulty", "easy", "pending", pid), ("keep_inventory", True, "pending", pid), ("pvp", False, "pending", pid)]
    # at the next restart: a restart of mode next and its command for the gate, with the exact arguments
    rid = sql("SELECT id FROM world_restarts")[0][0]
    assert restarts() == [("tbilisi", "next", "requested")]
    assert restart_commands() == [{"world": "tbilisi", "mode": "next", "restart": rid}]
    html = page(o)
    assert "apply at the next restart of the world" in html and 'data-world-state="next"' in html
    assert html.count('data-setting-state="requested"') == 3 and "Easy asked by Owner" in html
    assert "data-world-restart" in html                                         # changed their mind: restart now
    # Raoul hears of it once, with every change and the choice (English)
    msgs = [m for m in ha() if m["title"].endswith("world settings changed")]
    assert len(msgs) == 1 and msgs[0]["tag"] == "minecraft-world-settings"
    assert "changed 3 settings on Tbilisi: difficulty = easy, keep_inventory = on, pvp = off" in msgs[0]["message"]
    assert "next restart" in msgs[0]["message"] and msgs[0]["link"].endswith("/worlds/tbilisi/settings")
    # a second save replaces one change, sets another back (withdrawn), leaves the third; restart now
    save(o, apply="now", difficulty="peaceful", pvp="on")
    assert sql("SELECT setting, value, status FROM world_setting_changes ORDER BY id") == [
        ("difficulty", "easy", "cancelled"), ("keep_inventory", True, "pending"), ("pvp", False, "cancelled"),
        ("difficulty", "peaceful", "pending")]
    assert restarts() == [("tbilisi", "next", "cancelled"), ("tbilisi", "now", "requested")]
    assert restart_commands()[-1]["mode"] == "now"
    html = page(o)
    assert "the world restarts now" in html and 'data-world-state="applying"' in html
    assert "data-world-restart" not in html                                     # already restarting
    # nothing changed: no restart
    save(o, apply="now")
    assert "Nothing changed" in page(o) and len(restarts()) == 2
    # invalid values and settings the world does not have
    assert save(o, difficulty="insane").status_code == 400
    assert save(o, keep_inventory="true").status_code == 400
    assert save(o, apply="maybe", difficulty="easy").status_code == 400
    save(o, memory="8G")                                                        # not a setting here: ignored
    assert sql("SELECT count(*) FROM world_setting_changes WHERE setting = 'memory'") == [(0,)]
    # withdrawn with its button (formaction inside the form)
    cid = sql("SELECT id FROM world_setting_changes WHERE setting = 'difficulty' AND status = 'pending'")[0][0]
    assert f'formaction="/worlds/tbilisi/settings/changes/{cid}/cancel"' in page(o)
    o.post(f"/worlds/tbilisi/settings/changes/{cid}/cancel")
    assert sql("SELECT status, closed_by FROM world_setting_changes WHERE id = %s", (cid,)) == [("cancelled", pid)]
    assert o.post(f"/worlds/tbilisi/settings/changes/{cid}/cancel").status_code == 400
    html = page(o)
    assert html.count("<tr data-change=") == 4 and "Withdrawn" in html and html.count("<tr data-restart=") == 2


def test_untouched_fields_do_not_undo_another_owner(make_browser, settings_file):
    a = admin(make_browser)
    o1, _ = owner(make_browser, a, sub="o1", name="One")
    o2, _ = owner(make_browser, a, sub="o2", name="Two")
    stale = form(o2)                                                            # Two opens the page first
    save(o1, difficulty="easy")                                                 # One saves meanwhile
    save(o2, fields=stale, pvp="off")                                           # Two saves: difficulty untouched
    assert sql("SELECT setting, value, status FROM world_setting_changes ORDER BY id") == \
        [("difficulty", "easy", "pending"), ("pvp", False, "pending")]
    # the same value already waiting: kept, not replaced
    save(o2, difficulty="easy", fields=stale)
    assert sql("SELECT count(*) FROM world_setting_changes WHERE setting = 'difficulty'") == [(1,)]
    # a number written another way is the same value
    assert save(o1, pvp="off").status_code == 302


def test_restart_button(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    other, _ = person(make_browser, "other", "Other")
    # nothing waiting: refused
    o.post("/worlds/tbilisi/settings/restart")
    assert "Nothing to apply" in page(o) and restarts() == []
    save(o, apply="next", difficulty="easy")
    assert other.post("/worlds/tbilisi/settings/restart").status_code == 404     # not an owner
    assert o.post("/worlds/tbilisi/settings/restart").status_code == 302         # the owner restarts their world
    assert restarts() == [("tbilisi", "next", "cancelled"), ("tbilisi", "now", "requested")]
    rid = sql("SELECT max(id) FROM world_restarts")[0][0]
    assert restart_commands()[-1] == {"world": "tbilisi", "mode": "now", "restart": rid}
    assert "Restart sent" in page(o)
    o.post("/worlds/tbilisi/settings/restart")
    assert "already restarting" in page(o) and len(restarts()) == 2
    # the admin may restart any world
    assert a.post("/worlds/tbilisi/settings/restart").status_code == 302


def test_restart_flow(app, make_browser, settings_file, plugin):
    """The answers of the agent of ferraglia (host command report) and of the gate (command result)."""
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    save(o, apply="now", difficulty="easy", pvp="off")
    rid = sql("SELECT id FROM world_restarts")[0][0]
    changes = json.loads(run(app, "pending").output)["changes"]
    assert [(c["setting"], c["status"]) for c in changes] == [("difficulty", "pending"), ("pvp", "pending")]
    # the agent starts, then puts the values in the world
    r = run(app, "report", stdin=json.dumps({"results": [], "restart": {"id": rid, "state": "applying"}}))
    assert r.exit_code == 0 and "restart=applying" in r.output, r.output
    assert sql("SELECT status, started_at IS NOT NULL FROM world_restarts") == [("applying", True)]
    report = {"results": [{"id": changes[0]["id"], "result": "applied"}, {"id": changes[1]["id"], "result": "applied"}],
              "restart": {"id": rid, "state": "done", "message": "2 settings applied, the world is starting"}}
    r = run(app, "report", stdin=json.dumps(report))
    assert "WORLD_SETTINGS applied=2 committed=0 checked=0 rejected=0 ignored=0 restart=done" in r.output, r.output
    assert sql("SELECT status, applied_at IS NOT NULL FROM world_setting_changes ORDER BY id") == \
        [("applied", True), ("applied", True)]
    assert sql("SELECT status, message, finished_at IS NOT NULL FROM world_restarts") == \
        [("done", "2 settings applied, the world is starting", True)]
    # a closed restart is not changed any more
    assert "restart=ignored" in run(app, "report", stdin=json.dumps(
        {"results": [], "restart": {"id": rid, "state": "failed"}})).output
    # the page: in the world, the world active
    html = page(o)
    assert 'data-world-state="active"' in html and html.count('data-setting-state="applied"') >= 2
    assert "In the world" in html
    # applied changes still go to git: pending lists them, the workflow commits them
    changes = json.loads(run(app, "pending").output)["changes"]
    assert [c["status"] for c in changes] == ["applied", "applied"] and "Owner" not in json.dumps(changes)
    r = run(app, "report", stdin=json.dumps({"commit": "abcdef1", "results": [
        {"id": changes[0]["id"], "result": "committed"}, {"id": changes[1]["id"], "result": "unchanged"}]}))
    assert "committed=2" in r.output
    assert sql("SELECT status, commit_sha FROM world_setting_changes ORDER BY id") == \
        [("committed", "abcdef1"), ("committed", "abcdef1")]
    assert json.loads(run(app, "pending").output) == {"changes": []}
    # mode next, the world awake with players: waiting; then failed with the agent's reason
    save(o, apply="next", difficulty="hard")
    rid = sql("SELECT max(id) FROM world_restarts")[0][0]
    run(app, "report", stdin=json.dumps({"results": [], "restart": {"id": rid, "state": "waiting"}}))
    assert 'data-world-state="next"' in page(o)
    run(app, "report", stdin=json.dumps({"results": [], "restart": {
        "id": rid, "state": "failed", "message": "a game update is waiting for this world"}}))
    html = page(o)
    assert 'data-world-state="failed"' in html and "a game update is waiting" in html and "data-world-restart" in html
    assert any("restart failed" in m["title"] for m in ha())
    # rejected also from applied
    cid = json.loads(run(app, "pending").output)["changes"][0]["id"]
    run(app, "report", stdin=json.dumps({"results": [{"id": cid, "result": "applied"}]}))
    assert "rejected=1" in run(app, "report", stdin=json.dumps(
        {"results": [{"id": cid, "result": "rejected", "reason": "not in the whitelist"}]})).output
    # bad restart objects
    for bad in ({"id": "x", "state": "done"}, {"id": rid, "state": "maybe"}, "x"):
        assert run(app, "report", stdin=json.dumps({"results": [], "restart": bad})).exit_code != 0
    # the gate refuses the command (an older gate): the restart fails with its message
    save(o, apply="now", pvp="on")
    rid = sql("SELECT max(id) FROM world_restarts")[0][0]
    cmd = plugin.get("/api/plugin/commands").get_json()["commands"]
    c = [x for x in cmd if x["kind"] == "settings_restart"][-1]               # the newest
    assert c["args"] == {"world": "tbilisi", "mode": "now", "restart": rid}
    assert plugin.post(f"/api/plugin/commands/{c['id']}", {"result": "failed", "message": "unknown command"}) \
        .status_code == 200
    assert sql("SELECT status, message FROM world_restarts WHERE id = %s", (rid,)) == \
        [("failed", "game server: unknown command")]


def test_restart_without_answer(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    save(o, apply="now", difficulty="easy")
    sql("UPDATE world_restarts SET requested_at = now() - interval '21 minutes'")
    html = page(o)
    assert 'data-world-state="failed"' in html and "no answer from the game server" in html
    assert restarts() == [("tbilisi", "now", "failed")]


def test_skyblock_has_only_its_settings(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a, world="skyblock")
    html = page(o, "skyblock")
    assert "Piston duplication" in html and "Difficulty</h3>" not in html
    save(o, "skyblock", difficulty="easy", channel="pinned")
    assert sql("SELECT count(*) FROM world_setting_changes") == [(0,)] and restarts() == []


def test_locks(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    save(o, pvp="off")
    a.post("/admin/world-settings/tbilisi/pvp/lock")
    assert sql("SELECT world, setting FROM world_setting_locks") == [("tbilisi", "pvp")]
    assert sql("SELECT status FROM world_setting_changes") == [("cancelled",)]      # the owner's change goes away
    html = page(o)
    assert "data-setting-locked" in html and 'name="v_pvp"' not in html
    assert "/admin/world-settings/" not in html                                    # lock buttons: admin only
    save(o, pvp="off")                                                              # sent anyway: ignored
    assert "locked by the admin" in page(o)
    assert sql("SELECT count(*) FROM world_setting_changes WHERE status = 'pending'") == [(0,)]
    # the admin still changes it, and the admin's change survives a lock
    told = len(ha())
    assert 'formaction="/admin/world-settings/tbilisi/pvp/unlock"' in page(a)
    save(a, pvp="off")
    assert len(ha()) == told                                                        # the admin's own: no notification
    a.post("/admin/world-settings/tbilisi/pvp/lock")
    assert sql("SELECT status FROM world_setting_changes ORDER BY id") == [("cancelled",), ("pending",)]
    cid = sql("SELECT id FROM world_setting_changes WHERE status = 'pending'")[0][0]
    assert o.post(f"/worlds/tbilisi/settings/changes/{cid}/cancel").status_code == 400
    a.post("/admin/world-settings/tbilisi/pvp/unlock")
    assert sql("SELECT count(*) FROM world_setting_locks") == [(0,)]
    assert a.post("/admin/world-settings/tbilisi/pvp/smash").status_code == 400
    assert a.post("/admin/world-settings/nowhere/pvp/lock").status_code == 404


def test_host_commands(app, make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    save(o, difficulty="easy", keep_inventory="on", channel="pinned", pvp="off")
    r = run(app, "pending")
    assert r.exit_code == 0, r.output
    changes = json.loads(r.output)["changes"]
    assert [(c["setting"], c["value"]) for c in changes] == \
        [("difficulty", "easy"), ("keep_inventory", True), ("pvp", False), ("channel", "pinned")]
    assert {c["status"] for c in changes} == {"pending"}
    assert "Owner" not in r.output                                                 # settings, never people
    by = {c["setting"]: c["id"] for c in changes}
    ids = [by["difficulty"], by["keep_inventory"], by["channel"], by["pvp"]]
    # the owner withdraws pvp while ferraglia already committed it: git is the truth
    o.post(f"/worlds/tbilisi/settings/changes/{ids[3]}/cancel")
    report = {"test": False, "commit": "0123456789abcdef0123456789abcdef01234567", "results": [
        {"id": ids[0], "result": "committed", "world": "tbilisi", "setting": "difficulty", "value": "easy"},
        {"id": ids[1], "result": "unchanged"},
        {"id": ids[2], "result": "rejected", "reason": "Paper has no stable build of 26.3 yet"},
        {"id": ids[3], "result": "committed"},
        {"id": 999, "result": "committed"}, {"id": "x", "result": "committed"}, {"id": ids[0], "result": "maybe"}]}
    r = run(app, "report", stdin=json.dumps(report))
    assert r.exit_code == 0, r.output
    assert "WORLD_SETTINGS applied=0 committed=3 checked=0 rejected=1 ignored=3" in r.output
    assert sql("SELECT setting, status, commit_sha, reason FROM world_setting_changes ORDER BY id") == [
        ("difficulty", "committed", report["commit"], None), ("keep_inventory", "committed", report["commit"], None),
        ("pvp", "committed", report["commit"], None),
        ("channel", "rejected", None, "Paper has no stable build of 26.3 yet")]
    assert json.loads(run(app, "pending").output) == {"changes": []}
    refused = [m for m in ha() if "refused" in m["title"]]
    assert len(refused) == 1 and "channel = pinned on Tbilisi: Paper has no stable build" in refused[0]["message"]
    # the file is older than the commit: the page shows the new value, waiting for the next start
    settings_file(export(generated=datetime.now(timezone.utc) - timedelta(minutes=5)))
    html = page(o)
    assert 'data-setting-state="waiting"' in html and "<strong>Now:</strong> Easy." in html
    assert "commit 0123456" in html and "Paper has no stable build" in html
    # committed but not in the world: the world waits for its next restart (the save asked for it) and offers
    # "Restart now"; without that restart, plain "waiting"
    assert 'data-world-state="next"' in html and "data-world-restart" in html
    sql("UPDATE world_restarts SET status = 'cancelled'")
    assert 'data-world-state="waiting"' in page(o)
    # the next file has the value; the world got it at its start: in the world
    t2 = dict(TBILISI, difficulty="easy", keep_inventory=True, pvp=False)
    settings_file(export(tbilisi=t2, applied={"tbilisi": dict(TBILISI)},
                         generated=datetime.now(timezone.utc) + timedelta(minutes=1)))
    assert page(o).count('data-setting-state="waiting"') == 3
    settings_file(export(tbilisi=t2, generated=datetime.now(timezone.utc) + timedelta(minutes=1)))
    assert 'data-setting-state="waiting"' not in page(o)
    # bad input
    for bad in ("not json", "[]", json.dumps({"results": "x"}), json.dumps({"results": [{}] * 501})):
        r = run(app, "report", stdin=bad)
        assert r.exit_code != 0, bad


def test_test_site(app, make_browser, settings_file):
    """develop: no game, ferraglia only checks (dry run) and answers "checked"; no restart there."""
    settings_file(export(game=False))
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    html = page(o)
    assert "data-settings-test" in html and 'data-setting-state="test"' in html
    assert 'name="apply" value="now"' not in html and 'data-world-state="test"' in html
    save(o, apply="save", pvp="off")
    assert "test site: nothing reaches a world" in page(o) and restarts() == []
    assert o.post("/worlds/tbilisi/settings/restart").status_code == 302 and restarts() == []
    cid = json.loads(run(app, "pending").output)["changes"][0]["id"]
    r = run(app, "report", stdin=json.dumps({"test": True, "results": [{"id": cid, "result": "checked"}]}))
    assert "checked=1" in r.output
    assert sql("SELECT status FROM world_setting_changes") == [("checked",)]
    assert "Checked (test)" in page(o)


def test_stale_file(make_browser, settings_file):
    settings_file(export(generated=datetime.now(timezone.utc) - timedelta(hours=3)))
    a = admin(make_browser)
    assert "more than 2 hours old" in page(a)


def test_merge_moves_worlds(make_browser, settings_file):
    a = admin(make_browser)
    o, p1 = owner(make_browser, a, sub="p1", name="One")
    _, p2 = owner(make_browser, a, world="beirut", sub="p2", name="Two")
    save(o, apply="now", pvp="off")
    a.post(f"/admin/people/{p1}/merge", {"into": p2, "confirm": "1"})
    assert sorted(sql("SELECT world, person_id FROM world_owners")) == [("beirut", p2), ("tbilisi", p2)]
    assert sql("SELECT requested_by FROM world_setting_changes") == [(p2,)]
    assert sql("SELECT requested_by FROM world_restarts") == [(p2,)]


def test_home_shows_the_difficulty(make_browser, settings_file):
    settings_file(export(beirut=dict(TBILISI, difficulty="peaceful")))
    html = make_browser().get("/").get_data(as_text=True)
    assert "Difficulty: Hard" in html and "Difficulty: Peaceful" in html
    settings_file("{broken")
    assert "Difficulty:" not in make_browser().get("/").get_data(as_text=True)


def test_italian(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    o.c.set_cookie("__Host-mc-lang", "it", domain="minecraft.test")
    html = page(o)
    assert "Impostazioni di Tbilisi" in html and "Duplicazione con i pistoni" in html


# --- the whole whitelist of ferraglia (types, groups, defaults, nulls, live values), as exported on 21/12/2026
SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "world_settings_sample.json")


def full(**changes):
    with open(SAMPLE, encoding="utf-8") as f:
        d = json.load(f)
    d["generated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    for k, v in changes.items():
        d["worlds"]["tbilisi"]["values"][k] = v
    return d


def test_full_whitelist(make_browser, settings_file):
    settings_file(full())
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    html = page(o)
    # groups, in their order, the first open, the others closed; a list of the groups on top
    order = [html.index(f'id="g-{g}"') for g in ("gameplay", "players", "mobs", "world", "redstone", "version")]
    assert order == sorted(order) and 'aria-label="Groups of settings"' in html
    assert '<details class="settings-group" id="g-gameplay" data-group="gameplay" open>' in html
    assert '<details class="settings-group" id="g-mobs" data-group="mobs">' in html
    assert html.count('class="card setting"') == 56
    # a null value: the world's own, from its files (live); the default next to it
    assert 'id="s-mob_griefing"' in html
    i = html.index('id="s-mob_griefing"')
    part = html[i:html.index("</li>", i)]
    assert 'data-setting-state="own"' in part and "On (the world's own value)" in part and "Default: On." in part
    # numbers: a number field with the bounds of ferraglia
    i = html.index('id="s-random_tick_speed"')
    part = html[i:html.index("</li>", i)]
    assert 'type="number" name="v_random_tick_speed" min="0" max="10"' in part and 'value="3"' in part
    assert "Value from 0 to 10" in part
    # the risky ones say so; tbilisi has permanent block break on
    i = html.index('id="s-permanent_block_break"')
    part = html[i:html.index("</li>", i)]
    assert "data-setting-risk" in part and "Nether roof" in part and "<strong>Now:</strong> On." in part
    assert 'aria-describedby="s-permanent_block_break-hint s-permanent_block_break-risk"' in part
    # every setting of the sample has its texts in both languages
    from minecraft_access.texts import EN, IT
    with open(SAMPLE, encoding="utf-8") as f:
        names = set(json.load(f)["whitelist"])
    assert names <= set(EN["ws_settings"]) and names <= set(IT["ws_settings"])
    assert names <= set(EN["ws_setting_hint"]) and names <= set(IT["ws_setting_hint"])
    # ?open=all opens every group
    all_open = o.get("/worlds/tbilisi/settings?open=all").get_data(as_text=True)
    assert all(f'data-group="{g}" open>' in all_open
               for g in ("gameplay", "players", "mobs", "world", "redstone", "version"))


def test_numbers_and_nulls(app, make_browser, settings_file):
    settings_file(full())
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    r = save(o, random_tick_speed="5")
    assert r.status_code == 302
    assert sql("SELECT value FROM world_setting_changes WHERE setting = 'random_tick_speed'") == [(5,)]
    html = page(o)
    assert '<details class="settings-group" id="g-world" data-group="world" open>' in html     # a change waits there
    assert 'name="v_random_tick_speed" min="0" max="10"' in html and 'name="o_random_tick_speed" value="5"' in html
    for bad in ("11", "-1", "3.5", "x", "", "1e2"):
        assert save(o, random_tick_speed=bad).status_code == 400, bad
    # asking for the value the world already has (its own, live) changes nothing
    save(o, mob_griefing="on")
    assert sql("SELECT count(*) FROM world_setting_changes WHERE setting = 'mob_griefing'") == [(0,)]
    save(o, mob_griefing="off")
    assert sql("SELECT value FROM world_setting_changes WHERE setting = 'mob_griefing'") == [(False,)]
    changes = json.loads(run(app, "pending").output)["changes"]
    assert [(c["setting"], c["value"]) for c in changes] == [("random_tick_speed", 5), ("mob_griefing", False)]
    # an admin rule or an unknown setting is not on the page and cannot be asked
    save(o, command_blocks_work="off")
    assert sql("SELECT count(*) FROM world_setting_changes WHERE setting = 'command_blocks_work'") == [(0,)]
    # a whitelist entry of an unknown type is skipped, an unknown group shown under Other
    d = full()
    d["whitelist"]["mystery"] = {"type": "float", "default": 1.5, "group": "world"}
    d["whitelist"]["new_rule"] = {"type": "bool", "default": True, "group": "cosmic"}
    d["worlds"]["tbilisi"]["values"].update({"mystery": 1.5, "new_rule": None})
    settings_file(d)
    html = o.get("/worlds/tbilisi/settings?open=all").get_data(as_text=True)
    assert 'id="s-mystery"' not in html and 'id="g-other"' in html and "New rule" in html


def test_owner_from_the_host(app, make_browser, settings_file):
    a = admin(make_browser)
    _, p1 = person(make_browser, "leo1", "Leonardo Rossi")
    _, p2 = person(make_browser, "leo2", "Galileo Bianchi")
    _, p3 = person(make_browser, "leo3", "Marta")
    sql("INSERT INTO names (name, uuid, status, person_id) VALUES ('Leo_Brick', gen_random_uuid(), 'active', %s)", (p3,))
    sql("INSERT INTO online (name, world) VALUES ('Leo_Brick', 'tbilisi')")

    def owner_cmd(action, world, who):
        return app.test_cli_runner().invoke(args=["world-settings", "owner", action, world], input=who)
    r = owner_cmd("find", "tbilisi", "leo")
    assert r.exit_code == 0, r.output
    assert "matches=2" in r.output and "Leonardo Rossi (Minecraft: none)" in r.output
    assert "Marta (Minecraft: Leo_Brick); played on tbilisi" in r.output and "Galileo" not in r.output
    assert "@" not in r.output                                                     # names only, never e-mails
    r = owner_cmd("add", "tbilisi", "leo")
    assert r.exit_code != 0 and "2 people match: nothing changed" in r.output
    assert sql("SELECT count(*) FROM world_owners") == [(0,)]
    r = owner_cmd("add", "tbilisi", "LEONARDO\n")
    assert r.exit_code == 0 and "OWNER added: Leonardo Rossi is an owner of tbilisi" in r.output, r.output
    assert sql("SELECT world, person_id, added_by FROM world_owners") == [("tbilisi", p1, None)]
    assert "already: Leonardo Rossi" in owner_cmd("add", "tbilisi", "leonardo").output
    assert owner_cmd("add", "nowhere", "leonardo").exit_code != 0
    assert owner_cmd("find", "tbilisi", "l").exit_code != 0                         # too short
    assert owner_cmd("add", "tbilisi", "nobody").exit_code != 0
    assert sql("SELECT kind, details->>'by' FROM events WHERE kind = 'world_owner_added'") == \
        [("world_owner_added", "host")]
    assert p2 and a
