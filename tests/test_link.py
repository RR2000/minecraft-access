import html
import re
import time
import urllib.parse

from minecraft_access import game
from tests.conftest import LINK_KEY, mails_to, sql

PW = "a-good-password"


def link(name, premium=False, **kw):
    return "/c/" + game.make_link_token(LINK_KEY, name, premium, **kw)


def add_approvers():
    sql("""INSERT INTO approvers (email, role) VALUES ('raoul@example.invalid', 'admin'),
           ('helper@example.invalid', 'approver')""")


def test_link_page_asks_to_sign_in(browser):
    r = browser.get(link("Friend_1"))
    page = r.get_data(as_text=True)
    assert r.status_code == 200 and "Friend_1" in page and "/login/start?" in page
    assert "next=/c/v1." in page.replace("%2F", "/")


def test_header_sign_in_comes_back_to_the_link(browser):
    # the header button too (what people click), not only the card on the page
    path = link("Friend_1")
    header = browser.get(path).get_data(as_text=True).split("</header>")[0]
    href = html.unescape(re.search(r'href="(/login\?next=[^"]+)"', header).group(1))
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)["next"] == [path]
    login = browser.get(href).get_data(as_text=True)
    assert "Friend_1" in login and "/login/start?" in login
    r = browser.login(next_path=path)
    assert r.headers["Location"].endswith(path)


def test_invalid_expired_links(browser):
    assert browser.get("/c/v1.abc.def").status_code == 410
    r = browser.get(link("Friend_1", exp=time.time() - 5))
    assert r.status_code == 410 and "expired" in r.get_data(as_text=True)


def test_offline_link_flow(browser):
    add_approvers()
    path = link("Friend_1")
    r = browser.login(next_path=path)
    assert r.headers["Location"].endswith(path)
    page = browser.get(path).get_data(as_text=True)
    assert 'name="password"' in page and 'name="who"' in page and 'autocomplete="new-password"' in page
    r = browser.post(path, {"password": PW, "password2": "another-password", "who": "Marco"})
    assert r.status_code == 400 and sql("SELECT count(*) FROM names") == [(0,)]
    assert browser.post(path, {"password": "short", "password2": "short"}).status_code == 400
    r = browser.post(path, {"password": PW, "password2": PW, "who": "Marco,   Luca's friend"})
    assert r.status_code == 200
    n = sql("SELECT name, premium, status, uuid::text, password_hash FROM names")[0]
    assert n[:4] == ("Friend_1", False, "requested", str(game.offline_uuid("Friend_1")))
    assert game.check_password(PW, n[4]) and n[4].startswith("$2a$10$")
    assert sql("SELECT kind, message, status FROM requests") == [("new", "Marco, Luca's friend", "pending")]
    # one mail per approver, each with links that are only theirs
    a, b = mails_to("raoul@example.invalid"), mails_to("helper@example.invalid")
    assert len(a) == 1 and len(b) == 1
    la = re.findall(r"/decide/(\S+)", a[0]["body"])
    lb = re.findall(r"/decide/(\S+)", b[0]["body"])
    assert len(la) == 2 and len(lb) == 2 and not set(la) & set(lb)
    assert PW not in a[0]["body"] and "Marco" in a[0]["body"]
    # the link works once
    assert browser.post(path, {"password": PW, "password2": PW}).status_code == 410
    # the password is never logged nor stored in clear
    assert not sql("SELECT 1 FROM events WHERE details::text LIKE %s", (f"%{PW}%",))


def test_premium_link_needs_no_password(browser):
    path = link("ProPlayer", premium=True)
    browser.login(next_path=path)
    assert 'name="password"' not in browser.get(path).get_data(as_text=True)
    assert browser.post(path, {}).status_code == 200
    assert sql("SELECT premium, password_hash FROM names") == [(True, None)]


def test_reserved_name_becomes_a_claim(browser):
    sql("INSERT INTO names (name, uuid, status) VALUES ('oldtimer', %s, 'reserved')", (game.offline_uuid("oldtimer"),))
    path = link("OldTimer")
    browser.login(next_path=path)
    assert "already know" in browser.get(path).get_data(as_text=True)
    assert browser.post(path, {"password": PW, "password2": PW}).status_code == 200
    assert sql("SELECT name, status FROM names") == [("OldTimer", "requested")]
    assert sql("SELECT kind FROM requests") == [("claim",)]


def test_name_of_someone_else(make_browser):
    a = make_browser()
    a.login(sub="a", email="a@example.invalid")
    pa = link("Friend_1")
    a.post(pa, {"password": PW, "password2": PW})
    b = make_browser()
    pb = link("friend_1")
    b.login(sub="b", email="b@example.invalid", next_path=pb)
    assert "another account" in b.get(pb).get_data(as_text=True)
    assert b.post(pb, {"password": PW, "password2": PW}).status_code == 200
    assert sql("SELECT count(*) FROM requests") == [(1,)]
    # a second link of the same person: already pending
    assert "waiting for approval" in a.get(link("Friend_1")).get_data(as_text=True)


def test_after_the_confirm_the_page_says_what_to_do(browser, monkeypatch):
    path = link("ProPlayer", premium=True)
    browser.login(next_path=path)
    page = browser.post(path, {}).get_data(as_text=True)
    assert "Go back to" in page and "moved in automatically" in page and "you get an e-mail" in page
    # no mail configured (develop): no promise of a mail
    from minecraft_access import notify
    monkeypatch.setattr(notify, "outbox", None)
    path2 = link("ProPlayer2", premium=True)
    page = browser.post(path2, {}).get_data(as_text=True)
    assert "No e-mail from this server" in page and "you get an e-mail" not in page
    assert "you get an e-mail" not in browser.get("/").get_data(as_text=True)
    # the link page of a name already waiting says the same
    again = browser.get(link("ProPlayer", premium=True)).get_data(as_text=True)
    assert "waiting for approval" in again and "No e-mail from this server" in again


def test_approvers_see_the_pending_requests_everywhere(make_browser):
    add_approvers()
    player = make_browser()
    path = link("ProPlayer", premium=True)
    player.login(next_path=path)
    player.post(path, {})
    admin = make_browser()
    admin.login(sub="raoul", email="raoul@example.invalid")
    page = admin.get("/account").get_data(as_text=True)
    assert "Requests waiting for approval: <strong>1</strong>" in page and 'href="/admin/requests"' in page
    assert "Requests waiting for approval" not in player.get("/account").get_data(as_text=True)


def test_admin_own_name_is_active_at_once(make_browser):
    add_approvers()
    b = make_browser()
    path = link("RaoulMC", premium=True)
    b.login(sub="raoul", email="raoul@example.invalid", next_path=path)
    assert 'name="who"' not in b.get(path).get_data(as_text=True)
    assert b.post(path, {}).status_code == 200
    assert sql("SELECT status FROM names") == [("active",)]
    assert sql("SELECT status FROM requests") == [("approved",)]
    assert not mails_to("helper@example.invalid")
    page = b.get("/account").get_data(as_text=True)
    assert "Requests waiting for approval" not in page


def test_cancel_request(browser):
    path = link("Friend_1")
    browser.login(next_path=path)
    browser.post(path, {"password": PW, "password2": PW})
    rid = sql("SELECT id FROM requests")[0][0]
    assert browser.post(f"/account/cancel/{rid}").status_code == 302
    assert sql("SELECT status FROM requests") == [("cancelled",)]
    assert sql("SELECT status, person_id, password_hash FROM names") == [("rejected", None, None)]
    # free again: it can be linked anew
    assert browser.post(link("Friend_1"), {"password": PW, "password2": PW}).status_code == 200


def test_account_password_change(browser):
    path = link("Friend_1")
    browser.login(next_path=path)
    browser.post(path, {"password": PW, "password2": PW})
    nid, v = sql("SELECT id, version FROM names")[0]
    assert browser.post(f"/account/password/{nid}", {"password": "x", "password2": "x"}).status_code == 400
    r = browser.post(f"/account/password/{nid}", {"password": "new-password-1", "password2": "new-password-1"})
    assert r.status_code == 302
    h, v2 = sql("SELECT password_hash, version FROM names")[0]
    assert game.check_password("new-password-1", h) and v2 > v
    assert browser.post("/account/password/999", {"password": PW, "password2": PW}).status_code == 404


def test_account_add_name_instructions(browser):
    browser.login()
    page = browser.get("/account?name=Newbie_1").get_data(as_text=True)
    assert "Newbie_1" in page and "<code>raoulrondinella.dev</code>" in page
    assert 'aria-invalid="true"' in browser.get("/account?name=no!").get_data(as_text=True)
