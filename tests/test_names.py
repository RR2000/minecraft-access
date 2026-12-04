"""Names follow Zitadel (sync of people.name) and offensive Minecraft names (the shared name check, here a fake that
refuses the fake word "badword1")."""
from minecraft_access import game
from tests.conftest import LINK_KEY, sql
from tests.test_admin import admin

PW = "a-good-password"


def link(name, premium=False):
    return "/c/" + game.make_link_token(LINK_KEY, name, premium)


# ------------------------------------------------------------------------------------------- offensive names
def test_offensive_name_is_refused_before_the_form(browser, namecheck):
    path = link("Badword1_x")
    browser.login(next_path=path)
    r = browser.get(path)
    page = r.get_data(as_text=True)
    assert r.status_code == 409 and "is not allowed" in page and 'name="password"' not in page
    r = browser.post(path, {"password": PW, "password2": PW})
    assert r.status_code == 409 and sql("SELECT count(*) FROM names") == [(0,)]
    assert {"names": ["Badword1_x"]} in namecheck.calls


def test_good_name_goes_through_the_check(browser, namecheck):
    path = link("Friend_1")
    browser.login(next_path=path)
    assert browser.post(path, {"password": PW, "password2": PW}).status_code == 200
    assert sql("SELECT name, status FROM names") == [("Friend_1", "requested")]
    assert {"names": ["Friend_1"]} in namecheck.calls


def test_check_down_means_no_new_name(browser, namecheck):
    # fail-closed: no answer from the check, no request (and the page says to try again)
    namecheck.down = True
    path = link("Friend_1")
    browser.login(next_path=path)
    r = browser.get(path)
    assert r.status_code == 503 and "Try again in a few minutes" in r.get_data(as_text=True)
    assert browser.post(path, {"password": PW, "password2": PW}).status_code == 503
    assert sql("SELECT count(*) FROM names") == [(0,)]


def test_reserved_names_are_not_checked(browser, namecheck):
    # reserved by the admin: the claim is not sent to the check
    sql("INSERT INTO names (name, premium, uuid, status) VALUES ('Old_1', false, %s, 'reserved')",
        (str(game.offline_uuid("Old_1")),))
    path = link("Old_1")
    browser.login(next_path=path)
    assert browser.post(path, {"password": PW, "password2": PW}).status_code == 200
    assert namecheck.calls == []


def test_check_names_command(app, namecheck):
    for n in ("Friend_1", "xbadword1x"):
        sql("INSERT INTO names (name, premium, uuid, status) VALUES (%s, false, %s, 'reserved')",
            (n, str(game.offline_uuid(n))))
    r = app.test_cli_runner().invoke(args=["check-names"])
    assert r.exit_code == 0, r.output
    assert "NAMES checked=2 refused=1" in r.output and "badword1" not in r.output.lower()


def test_italian_message(make_browser):
    b = make_browser()
    b.c.set_cookie("__Host-mc-lang", "it", domain="minecraft.test")
    path = link("Badword1_x")
    b.login(next_path=path)
    assert "non è ammesso" in b.get(path).get_data(as_text=True)


# ------------------------------------------------------------------------------------------- names follow Zitadel
def test_sync_updates_the_name_everywhere(make_browser, idp, app):
    a = admin(make_browser)
    p = make_browser()
    p.login(sub="p1", email="p1@example.invalid", name="Old Name")
    pid = sql("SELECT id FROM people WHERE sub = 'p1'")[0][0]
    # renamed in Zitadel: the panel follows at the next sync, without a new sign-in of the player
    idp.directory = {"p1": "New Name", "raoul": "Raoul"}
    from minecraft_access import service
    with app.app_context():
        assert service.sync_names() == (2, 1, 0)
    assert sql("SELECT name FROM people WHERE id = %s", (pid,)) == [("New Name",)]
    assert "New Name" in a.get("/admin/people").get_data(as_text=True)
    page = a.get(f"/admin/people/{pid}").get_data(as_text=True)
    assert "New Name" in page and "Old Name" not in page
    # the log never stores the name, only who
    assert sql("SELECT kind, person_id, name, details::text FROM events WHERE kind = 'name_synced'") == [
        ("name_synced", pid, None, "{}")]


def test_refresh_buttons(make_browser, idp):
    a = admin(make_browser)
    p = make_browser()
    p.login(sub="p1", email="p1@example.invalid", name="Old Name")
    pid = sql("SELECT id FROM people WHERE sub = 'p1'")[0][0]
    idp.directory = {"p1": "New Name"}
    r = a.post(f"/admin/people/{pid}/name")
    assert r.status_code == 302 and sql("SELECT name FROM people WHERE id = %s", (pid,)) == [("New Name",)]
    assert "Name updated from the login" in a.get(r.headers["Location"]).get_data(as_text=True)
    # deleted in Zitadel: the name stays, the panel says so
    idp.directory = {}
    r = a.post(f"/admin/people/{pid}/name")
    assert "not in the login any more" in a.get(r.headers["Location"]).get_data(as_text=True)
    assert sql("SELECT name FROM people WHERE id = %s", (pid,)) == [("New Name",)]
    # Zitadel down: nothing changes
    idp.directory_down = True
    r = a.post("/admin/people/names")
    assert "does not answer" in a.get(r.headers["Location"]).get_data(as_text=True)
    idp.directory_down = False
    idp.directory = {"p1": "Third Name", "raoul": "Raoul"}
    r = a.post("/admin/people/names")
    assert "2 people, 1 changed, 0 not found" in a.get(r.headers["Location"]).get_data(as_text=True)


def test_refresh_is_admin_only(make_browser, idp):
    p = make_browser()
    p.login(sub="p1", email="p1@example.invalid", name="Player")
    pid = sql("SELECT id FROM people WHERE sub = 'p1'")[0][0]
    assert p.post(f"/admin/people/{pid}/name").status_code in (403, 404)
    assert p.post("/admin/people/names").status_code in (403, 404)
    assert sql("SELECT name FROM people WHERE id = %s", (pid,)) == [("Player",)]


def test_request_mail_and_panel_use_the_current_name(make_browser, idp, app):
    # the name is never copied into requests or events: after a sync the approvers see the new one
    sql("INSERT INTO approvers (email, role) VALUES ('raoul@example.invalid', 'admin')")
    a = admin(make_browser)
    p = make_browser()
    path = link("Friend_1")
    p.login(sub="p1", email="p1@example.invalid", name="Old Name", next_path=path)
    p.post(path, {"password": PW, "password2": PW})
    idp.directory = {"p1": "New Name", "raoul": "Raoul"}
    from minecraft_access import service
    with app.app_context():
        service.sync_names()
    page = a.get("/admin/requests").get_data(as_text=True)
    assert "New Name" in page and "Old Name" not in page


def test_sync_names_command(app, idp, make_browser):
    p = make_browser()
    p.login(sub="p1", email="p1@example.invalid", name="Old Name")
    idp.directory = {"p1": "New Name"}
    r = app.test_cli_runner().invoke(args=["sync-names"])
    assert r.exit_code == 0 and "PEOPLE checked=1 changed=1 not_found=0" in r.output, r.output
