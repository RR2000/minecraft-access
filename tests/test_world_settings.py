"""World settings managed by the players (#15): owners, the Settings page, locks, the host commands of ferraglia."""
import json
import os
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
    o.post("/worlds/tbilisi/settings/difficulty", {"value": "easy"})
    assert "not available right now" in page(o)
    assert sql("SELECT count(*) FROM world_setting_changes") == [(0,)]


def test_owner_asks_for_a_change(make_browser, settings_file):
    a = admin(make_browser)
    o, pid = owner(make_browser, a)
    html = page(o)
    for label in ("Piston duplication", "Difficulty", "Keep inventory", "PvP", "Minecraft version"):
        assert label in html
    assert 'data-setting-state="applied"' in html and "data-settings-test" not in html
    assert o.post("/worlds/tbilisi/settings/difficulty", {"value": "easy"}).status_code == 302
    assert sql("SELECT world, setting, value, status, requested_by FROM world_setting_changes") == \
        [("tbilisi", "difficulty", "easy", "pending", pid)]
    html = page(o)
    assert "Change sent" in html and 'data-setting-state="requested"' in html
    assert "Easy asked by Owner" in html
    # Raoul hears of it (English, with the world and the setting)
    msg = ha()[-1]
    assert msg["tag"] == "minecraft-world-settings" and "difficulty = easy on Tbilisi" in msg["message"]
    assert msg["link"].endswith("/worlds/tbilisi/settings")
    # a second change replaces the first; back to the value of now withdraws it
    o.post("/worlds/tbilisi/settings/difficulty", {"value": "peaceful"})
    assert sql("SELECT value, status FROM world_setting_changes ORDER BY id") == \
        [("easy", "cancelled"), ("peaceful", "pending")]
    o.post("/worlds/tbilisi/settings/difficulty", {"value": "hard"})
    assert sql("SELECT status FROM world_setting_changes ORDER BY id") == [("cancelled",), ("cancelled",)]
    assert "Change withdrawn" in page(o)
    o.post("/worlds/tbilisi/settings/difficulty", {"value": "hard"})
    assert "Nothing to change" in page(o)
    # booleans as on / off; values outside the whitelist and settings the world does not have are refused
    o.post("/worlds/tbilisi/settings/keep_inventory", {"value": "on"})
    assert sql("SELECT value FROM world_setting_changes WHERE setting = 'keep_inventory'") == [(True,)]
    assert o.post("/worlds/tbilisi/settings/difficulty", {"value": "insane"}).status_code == 400
    assert o.post("/worlds/tbilisi/settings/keep_inventory", {"value": "true"}).status_code == 400
    o.post("/worlds/tbilisi/settings/memory", {"value": "8G"})
    assert "not available right now" in page(o)
    # withdrawn by its owner
    cid = sql("SELECT id FROM world_setting_changes WHERE status = 'pending'")[0][0]
    o.post(f"/worlds/tbilisi/settings/changes/{cid}/cancel")
    assert sql("SELECT status, closed_by FROM world_setting_changes WHERE id = %s", (cid,)) == [("cancelled", pid)]
    assert o.post(f"/worlds/tbilisi/settings/changes/{cid}/cancel").status_code == 400
    # the history says who, what and when
    html = page(o)
    assert html.count("<tr data-change=") == 3 and "Withdrawn" in html


def test_skyblock_has_only_its_settings(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a, world="skyblock")
    html = page(o, "skyblock")
    assert "Piston duplication" in html and "Difficulty</h3>" not in html
    o.post("/worlds/skyblock/settings/difficulty", {"value": "easy"})
    assert "not available right now" in page(o, "skyblock")
    o.post("/worlds/skyblock/settings/channel", {"value": "pinned"})
    assert sql("SELECT count(*) FROM world_setting_changes") == [(0,)]


def test_locks(make_browser, settings_file):
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    o.post("/worlds/tbilisi/settings/pvp", {"value": "off"})
    a.post("/admin/world-settings/tbilisi/pvp/lock")
    assert sql("SELECT world, setting FROM world_setting_locks") == [("tbilisi", "pvp")]
    assert sql("SELECT status FROM world_setting_changes") == [("cancelled",)]      # the owner's change goes away
    html = page(o)
    assert "data-setting-locked" in html and 'action="/worlds/tbilisi/settings/pvp"' not in html
    assert "/admin/world-settings/" not in html                                    # lock buttons: admin only
    o.post("/worlds/tbilisi/settings/pvp", {"value": "off"})
    assert "locked by the admin" in page(o)
    assert sql("SELECT count(*) FROM world_setting_changes WHERE status = 'pending'") == [(0,)]
    # the admin still changes it, and the admin's change survives a lock
    told = len(ha())
    a.post("/worlds/tbilisi/settings/pvp", {"value": "off"})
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
    o.post("/worlds/tbilisi/settings/difficulty", {"value": "easy"})
    o.post("/worlds/tbilisi/settings/keep_inventory", {"value": "on"})
    o.post("/worlds/tbilisi/settings/channel", {"value": "pinned"})
    o.post("/worlds/tbilisi/settings/pvp", {"value": "off"})
    r = run(app, "pending")
    assert r.exit_code == 0, r.output
    changes = json.loads(r.output)["changes"]
    assert [(c["setting"], c["value"]) for c in changes] == \
        [("difficulty", "easy"), ("keep_inventory", True), ("channel", "pinned"), ("pvp", False)]
    assert "Owner" not in r.output                                                 # settings, never people
    ids = [c["id"] for c in changes]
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
    assert "WORLD_SETTINGS committed=3 checked=0 rejected=1 ignored=3" in r.output
    assert sql("SELECT setting, status, commit_sha, reason FROM world_setting_changes ORDER BY id") == [
        ("difficulty", "committed", report["commit"], None), ("keep_inventory", "committed", report["commit"], None),
        ("channel", "rejected", None, "Paper has no stable build of 26.3 yet"),
        ("pvp", "committed", report["commit"], None)]
    assert json.loads(run(app, "pending").output) == {"changes": []}
    refused = [m for m in ha() if "refused" in m["title"]]
    assert len(refused) == 1 and "channel = pinned on Tbilisi: Paper has no stable build" in refused[0]["message"]
    # the file is older than the commit: the page shows the new value, waiting for the next start
    settings_file(export(generated=datetime.now(timezone.utc) - timedelta(minutes=5)))
    html = page(o)
    assert 'data-setting-state="waiting"' in html and "<strong>Now:</strong> Easy." in html
    assert "commit 0123456" in html and "Paper has no stable build" in html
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
    """develop: no game, ferraglia only checks (dry run) and answers "checked"."""
    settings_file(export(game=False))
    a = admin(make_browser)
    o, _ = owner(make_browser, a)
    html = page(o)
    assert "data-settings-test" in html and 'data-setting-state="test"' in html
    o.post("/worlds/tbilisi/settings/pvp", {"value": "off"})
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
    o.post("/worlds/tbilisi/settings/pvp", {"value": "off"})
    a.post(f"/admin/people/{p1}/merge", {"into": p2, "confirm": "1"})
    assert sorted(sql("SELECT world, person_id FROM world_owners")) == [("beirut", p2), ("tbilisi", p2)]
    assert sql("SELECT requested_by FROM world_setting_changes") == [(p2,)]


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
    assert 'type="number" name="value" min="0" max="10"' in part and 'value="3"' in part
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
    r = o.post("/worlds/tbilisi/settings/random_tick_speed", {"value": "5"})
    assert r.status_code == 302 and "open=random_tick_speed" in r.headers["Location"]
    assert r.headers["Location"].endswith("#s-random_tick_speed")
    assert sql("SELECT value FROM world_setting_changes WHERE setting = 'random_tick_speed'") == [(5,)]
    html = o.get(r.headers["Location"].split("#")[0]).get_data(as_text=True)
    assert '<details class="settings-group" id="g-world" data-group="world" open>' in html
    for bad in ("11", "-1", "3.5", "x", "", "1e2"):
        assert o.post("/worlds/tbilisi/settings/random_tick_speed", {"value": bad}).status_code == 400, bad
    # asking for the value the world already has (its own, live) changes nothing
    o.post("/worlds/tbilisi/settings/mob_griefing", {"value": "on"})
    assert sql("SELECT count(*) FROM world_setting_changes WHERE setting = 'mob_griefing'") == [(0,)]
    o.post("/worlds/tbilisi/settings/mob_griefing", {"value": "off"})
    assert sql("SELECT value FROM world_setting_changes WHERE setting = 'mob_griefing'") == [(False,)]
    changes = json.loads(run(app, "pending").output)["changes"]
    assert [(c["setting"], c["value"]) for c in changes] == [("random_tick_speed", 5), ("mob_griefing", False)]
    # an admin rule or an unknown setting is not on the page and cannot be asked
    o.post("/worlds/tbilisi/settings/command_blocks_work", {"value": "off"})
    assert "not available right now" in page(o)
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
