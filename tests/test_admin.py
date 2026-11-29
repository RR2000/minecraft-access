import re

from minecraft_access import game, notify
from tests.conftest import LINK_KEY, mails_to, sql

PW = "a-good-password"


def admin(make_browser):
    b = make_browser()
    b.login(sub="raoul", email="raoul@example.invalid", name="Raoul")
    return b


def player_with_name(make_browser, name="Friend_1", sub="p", email="player@example.invalid"):
    p = make_browser()
    path = "/c/" + game.make_link_token(LINK_KEY, name, False)
    p.login(sub=sub, email=email, name="Player", next_path=path)
    p.post(path, {"password": PW, "password2": PW})
    sql("UPDATE names SET status = 'active' WHERE name = %s", (name,))
    sql("UPDATE requests SET status = 'approved' WHERE status = 'pending'")
    return p


def test_all_admin_pages_render(make_browser, plugin):
    a = admin(make_browser)
    player_with_name(make_browser)
    plugin.post("/api/plugin/status", json={"worlds": [{"name": "beirut", "status": "online"}],
                                            "online": [{"name": "Friend_1", "world": "beirut"}]})
    pid = sql("SELECT id FROM people WHERE sub = 'p'")[0][0]
    for p in ("/admin/", "/admin/requests", "/admin/people", "/admin/people?q=friend", f"/admin/people/{pid}",
              f"/admin/people/{pid}/merge", "/admin/worlds", "/admin/online", "/admin/security", "/admin/log",
              "/admin/log?name=Friend_1", "/admin/approvers"):
        assert a.get(p).status_code == 200, p
    assert "Friend_1" in a.get("/admin/online").get_data(as_text=True)


def test_panel_in_italian(make_browser):
    a = make_browser()
    a.c.set_cookie("__Host-mc-lang", "it", domain="minecraft.test")
    a.login(sub="raoul", email="raoul@example.invalid")
    assert "Riepilogo" in a.get("/admin/").get_data(as_text=True)


def test_summary_alarms(make_browser):
    assert "never sent its status" in admin(make_browser).get("/admin/").get_data(as_text=True)


def test_reserve_and_release(make_browser):
    a = admin(make_browser)
    a.post("/admin/reserve", {"names": "Old1, old2\nOld3"})
    assert sorted(x[0] for x in sql("SELECT name FROM names WHERE status = 'reserved'")) == ["Old1", "Old3", "old2"]
    a.post("/admin/reserve", {"names": "OLD1 new_4"})
    assert sql("SELECT count(*) FROM names") == [(4,)]
    a.post("/admin/reserve", {"names": "ok_name bad!name"})
    assert sql("SELECT count(*) FROM names") == [(4,)]
    nid = sql("SELECT id FROM names WHERE name = 'Old3'")[0][0]
    a.post(f"/admin/names/{nid}/release")
    assert sql("SELECT status FROM names WHERE id = %s", (nid,)) == [("rejected",)]


def test_reserve_with_the_account_type(make_browser, plugin):
    a = admin(make_browser)
    a.post("/admin/reserve", {"names": "Orig1 Orig2", "premium": "1"})
    a.post("/admin/reserve", {"names": "Offl1"})
    assert sql("SELECT name, premium, status FROM names ORDER BY name") == [
        ("Offl1", False, "reserved"), ("Orig1", True, "reserved"), ("Orig2", True, "reserved")]
    # the plugin sees the type of a reserved name: it keeps offline names offline in LibreLogin
    got = {n["name"]: (n["premium"], n["status"], n["active"]) for n in plugin.get("/api/plugin/names").get_json()["names"]}
    assert got == {"Offl1": (False, "reserved", False), "Orig1": (True, "reserved", False),
                   "Orig2": (True, "reserved", False)}
    # a reserved name nobody claimed takes the new type; a claimed one stays as it is
    a.post("/admin/reserve", {"names": "Orig2"})
    assert sql("SELECT premium FROM names WHERE name = 'Orig2'") == [(False,)]
    page = a.get("/admin/people").get_data(as_text=True)
    assert "Original" in page and "Offline" in page and 'name="premium"' in page


def test_reserve_names_command(app):
    from minecraft_access import service
    r = app.test_cli_runner().invoke(args=["reserve-names", "--premium", "--operator", "Boss_1"])
    assert r.exit_code == 0, r.output
    assert "reserved 1" in r.output
    r = app.test_cli_runner().invoke(args=["reserve-names", "Friend_1", "bad!name"])
    assert r.exit_code != 0 and "bad!name" in r.output
    assert sql("SELECT name, premium, operator, status FROM names") == [("Boss_1", True, True, "reserved")]
    # the same names again: nothing changes; another type: updated
    assert service.reserve_names(["Boss_1"], True, True) == (0, 0, 1)
    assert service.reserve_names(["boss_1", "Friend_1"], False) == (1, 1, 0)
    assert sql("SELECT name, premium, operator FROM names ORDER BY name") == [
        ("Boss_1", False, False), ("Friend_1", False, False)]


def test_operator_of_a_reservation_survives_only_the_admin_claim(make_browser, plugin):
    from minecraft_access import service
    service.reserve_names(["Boss_1", "Friend_1"], False, operator=True)
    for name, sub, email in (("Boss_1", "raoul", "raoul@example.invalid"), ("Friend_1", "p", "player@example.invalid")):
        b = make_browser()
        path = "/c/" + game.make_link_token(LINK_KEY, name, False)
        b.login(sub=sub, email=email, name="X", next_path=path)
        b.post(path, {"password": PW, "password2": PW})
    # the admin's own claim: active at once, operator kept; anyone else: waits, operator dropped
    assert sql("SELECT name, status, operator FROM names ORDER BY name") == [
        ("Boss_1", "active", True), ("Friend_1", "requested", False)]
    got = {n["name"]: n["operator"] for n in plugin.get("/api/plugin/names").get_json()["names"]}
    assert got == {"Boss_1": True, "Friend_1": False}


def test_suspend_reactivate_operator_unlink(make_browser, plugin):
    a = admin(make_browser)
    player_with_name(make_browser)
    nid = sql("SELECT id FROM names")[0][0]
    a.post(f"/admin/names/{nid}/operator")
    assert sql("SELECT operator FROM names") == [(True,)]
    a.post(f"/admin/names/{nid}/suspend")
    assert sql("SELECT status FROM names") == [("suspended",)]
    assert sql("SELECT kind FROM commands") == [("kick",)]
    n = plugin.get("/api/plugin/names").get_json()["names"][0]
    assert n["active"] is False and n["operator"] is False and n["password"] is None
    a.post(f"/admin/names/{nid}/reactivate")
    assert sql("SELECT status FROM names") == [("active",)]
    assert a.post(f"/admin/names/{nid}/reactivate").status_code == 400
    a.post(f"/admin/names/{nid}/unlink")
    assert sql("SELECT status, person_id, password_hash, operator FROM names") == [("reserved", None, None, False)]
    assert a.post(f"/admin/names/{nid}/explode").status_code == 400


def test_password_reset_link(make_browser):
    a = admin(make_browser)
    p = player_with_name(make_browser)
    nid = sql("SELECT id FROM names")[0][0]
    r = a.post(f"/admin/names/{nid}/reset")
    assert r.status_code == 302
    page = a.get(r.headers["Location"]).get_data(as_text=True)
    link = re.search(r'https://minecraft\.test(/password/[^<\s"&]+)', page).group(1)
    mail = [m for m in mails_to("player@example.invalid") if "password" in m["subject"]]
    assert len(mail) == 1 and link in mail[0]["body"]
    other = make_browser()
    other.login(sub="x", email="x@example.invalid")
    assert other.get(link).status_code == 403
    assert p.get(link).status_code == 200
    assert p.post(link, {"password": "new-pass-123", "password2": "new-pass-123"}).status_code == 302
    assert game.check_password("new-pass-123", sql("SELECT password_hash FROM names")[0][0])
    # used once: the version changed, the link is dead
    assert p.get(link).status_code == 410
    assert sql("SELECT count(*) FROM events WHERE kind = 'password_reset'") == [(1,)]


def test_merge_people(make_browser):
    a = admin(make_browser)
    player_with_name(make_browser, "One", sub="p1", email="p1@example.invalid")
    player_with_name(make_browser, "Two", sub="p2", email="p2@example.invalid")
    p1 = sql("SELECT id FROM people WHERE sub = 'p1'")[0][0]
    p2 = sql("SELECT id FROM people WHERE sub = 'p2'")[0][0]
    assert "Confirm?" in a.get(f"/admin/people/{p2}/merge?into={p1}").get_data(as_text=True)
    assert sql("SELECT count(*) FROM people WHERE id = %s", (p2,)) == [(1,)]
    a.post(f"/admin/people/{p2}/merge", {"into": p1, "confirm": "1"})
    assert sql("SELECT count(*) FROM people WHERE id = %s", (p2,)) == [(0,)]
    assert sorted(sql("SELECT name, person_id FROM names")) == [("One", p1), ("Two", p1)]
    assert a.post(f"/admin/people/{p1}/merge", {"into": p1, "confirm": "1"}).status_code == 400


def test_worlds_kick_ban(make_browser):
    a = admin(make_browser)
    player_with_name(make_browser)
    a.post("/admin/worlds/beirut/wake")
    a.post("/admin/worlds/beirut/backup")
    assert a.post("/admin/worlds/nowhere/wake").status_code == 400
    assert a.post("/admin/worlds/beirut/destroy").status_code == 400
    a.post("/admin/online/kick", {"name": "Friend_1", "reason": "enough"})
    a.post("/admin/online/ban", {"name": "Friend_1"})
    assert sql("SELECT kind FROM commands ORDER BY id") == [("wake",), ("backup",), ("kick",), ("kick",)]
    assert sql("SELECT status FROM names") == [("suspended",)]


def test_approvers_add_remove(make_browser):
    a = admin(make_browser)
    a.post("/admin/approvers", {"email": "new@example.invalid"})
    assert sql("SELECT email, role, person_id FROM approvers WHERE role = 'approver'") == \
        [("new@example.invalid", "approver", None)]
    invite = mails_to("new@example.invalid")
    assert len(invite) == 1 and "/login?next=/admin/requests" in invite[0]["body"]
    a.post("/admin/approvers", {"email": "NEW@example.invalid"})
    assert sql("SELECT count(*) FROM approvers") == [(2,)]
    a.post("/admin/approvers", {"email": "not-an-email"})
    assert sql("SELECT count(*) FROM approvers") == [(2,)]
    n = make_browser()
    n.login(sub="new", email="new@example.invalid")
    assert n.get("/admin/requests").status_code == 200
    aid = sql("SELECT id FROM approvers WHERE role = 'approver'")[0][0]
    admin_id = sql("SELECT id FROM approvers WHERE role = 'admin'")[0][0]
    assert a.post(f"/admin/approvers/{admin_id}/remove").status_code == 400
    a.post(f"/admin/approvers/{aid}/remove")
    assert n.get("/admin/requests").status_code == 404


def test_existing_person_becomes_approver_at_once(make_browser):
    a = admin(make_browser)
    p = make_browser()
    p.login(sub="p", email="already@example.invalid")
    a.post("/admin/approvers", {"email": "already@example.invalid"})
    assert p.get("/admin/requests").status_code == 200


def test_security_test_alarm(make_browser):
    admin(make_browser).post("/admin/security/test")
    assert any(m["to"] == "home-assistant" for m in notify.outbox)


def test_note(make_browser):
    a = admin(make_browser)
    pid = sql("SELECT id FROM people")[0][0]
    a.post(f"/admin/people/{pid}/note", {"note": "  it's   Raoul  "})
    assert sql("SELECT note FROM people") == [("it's Raoul",)]
