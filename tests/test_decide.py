import re

from minecraft_access import game
from tests.conftest import LINK_KEY, SIGNING_KEY, mails_to, sql

PW = "a-good-password"


def setup_request(make_browser):
    sql("""INSERT INTO approvers (email, role) VALUES ('raoul@example.invalid', 'admin'),
           ('helper@example.invalid', 'approver')""")
    player = make_browser()
    path = "/c/" + game.make_link_token(LINK_KEY, "Friend_1", False)
    player.login(sub="p", email="player@example.invalid", name="Player", next_path=path)
    player.post(path, {"password": PW, "password2": PW, "who": "Marco"})
    links = {}
    for who in ("raoul@example.invalid", "helper@example.invalid"):
        links[who] = re.findall(r"https://minecraft\.test(/decide/\S+)", mails_to(who)[0]["body"])
    return player, links


def test_decision_link_needs_the_right_approver(make_browser):
    _, links = setup_request(make_browser)
    approve_helper = links["helper@example.invalid"][0]
    b = make_browser()
    assert "/login" in b.get(approve_helper).headers["Location"]
    b.login(sub="r", email="raoul@example.invalid", name="Raoul")
    assert b.get(approve_helper).status_code == 403
    assert sql("SELECT status FROM requests") == [("pending",)]


def test_get_shows_post_decides_and_others_are_told(make_browser):
    _, links = setup_request(make_browser)
    helper = make_browser()
    helper.login(sub="h", email="helper@example.invalid", name="Helper")
    approve = links["helper@example.invalid"][0]
    page = helper.get(approve).get_data(as_text=True)
    assert "Friend_1" in page and "Marco" in page and "player@example.invalid" not in page
    assert sql("SELECT status FROM requests") == [("pending",)]
    assert helper.post(approve, {"decision": "approved"}).status_code == 200
    assert sql("SELECT status FROM names") == [("active",)]
    assert sql("SELECT r.status, a.email FROM requests r JOIN approvers a ON a.id = r.decided_by") == \
        [("approved", "helper@example.invalid")]
    assert sql("SELECT kind, args->>'name' FROM commands") == [("lobby", "Friend_1")]
    told = [m for m in mails_to("raoul@example.invalid") if "already" in m["subject"]]
    assert len(told) == 1 and "Helper" in told[0]["subject"]
    assert any("Friend_1" in m["subject"] for m in mails_to("player@example.invalid"))
    # Raoul arrives later with his own link: already approved by Helper
    raoul = make_browser()
    raoul.login(sub="r", email="raoul@example.invalid", name="Raoul")
    r = raoul.get(links["raoul@example.invalid"][1])
    assert r.status_code == 409 and "Helper" in r.get_data(as_text=True)
    assert raoul.post(links["raoul@example.invalid"][1], {"decision": "rejected"}).status_code == 409
    assert sql("SELECT status FROM names") == [("active",)]


def test_reject_new_name(make_browser):
    player, links = setup_request(make_browser)
    helper = make_browser()
    helper.login(sub="h", email="helper@example.invalid")
    reject = links["helper@example.invalid"][1]
    assert "Reject" in helper.get(reject).get_data(as_text=True)
    helper.post(reject, {"decision": "rejected"})
    assert sql("SELECT status, password_hash FROM names") == [("rejected", None)]
    page = player.get("/c/" + game.make_link_token(LINK_KEY, "Friend_1", False)).get_data(as_text=True)
    assert "was not accepted" in page


def test_rejected_claim_goes_back_to_reserved(make_browser):
    sql("INSERT INTO approvers (email, role) VALUES ('raoul@example.invalid', 'admin')")
    sql("INSERT INTO names (name, uuid, status) VALUES ('OldTimer', %s, 'reserved')", (game.offline_uuid("OldTimer"),))
    p = make_browser()
    path = "/c/" + game.make_link_token(LINK_KEY, "OldTimer", False)
    p.login(sub="p", email="p@example.invalid", next_path=path)
    p.post(path, {"password": PW, "password2": PW})
    raoul = make_browser()
    raoul.login(sub="r", email="raoul@example.invalid")
    rid = sql("SELECT id FROM requests")[0][0]
    assert raoul.post(f"/admin/requests/{rid}", {"decision": "rejected"}).status_code == 302
    assert sql("SELECT status, person_id, password_hash FROM names") == [("reserved", None, None)]


def test_expired_and_forged_decision_links(make_browser):
    setup_request(make_browser)
    b = make_browser()
    b.login(sub="h", email="helper@example.invalid")
    assert b.get("/decide/" + game.sign(SIGNING_KEY, "decide", {"a": 2, "r": 1, "d": "a"}, -10)).status_code == 410
    assert b.get("/decide/" + game.sign("X" * 40, "decide", {"a": 2, "r": 1, "d": "a"}, 600)).status_code == 410
    assert b.get("/decide/" + game.sign(SIGNING_KEY, "reset", {"a": 2, "r": 1, "d": "a"}, 600)).status_code == 410


def test_panel_decision_and_csrf(make_browser):
    setup_request(make_browser)
    helper = make_browser()
    helper.login(sub="h", email="helper@example.invalid")
    page = helper.get("/admin/requests").get_data(as_text=True)
    assert "Friend_1" in page and "player@example.invalid" not in page
    rid = sql("SELECT id FROM requests")[0][0]
    assert helper.post(f"/admin/requests/{rid}", {"decision": "approved", "csrf": "x"}).status_code == 403
    assert helper.post(f"/admin/requests/{rid}", {"decision": "maybe"}).status_code == 400
    assert helper.post(f"/admin/requests/{rid}", {"decision": "approved"}).status_code == 302
    assert sql("SELECT status FROM requests") == [("approved",)]


def test_mails_follow_the_language(make_browser):
    sql("INSERT INTO approvers (email, role) VALUES ('helper@example.invalid', 'approver')")
    h = make_browser()
    h.c.set_cookie("__Host-mc-lang", "it", domain="minecraft.test")
    h.login(sub="h", email="helper@example.invalid")
    p = make_browser()
    path = "/c/" + game.make_link_token(LINK_KEY, "Friend_1", False)
    p.login(sub="p", email="player@example.invalid", next_path=path)
    p.post(path, {"password": PW, "password2": PW})
    assert "chiede di entrare" in mails_to("helper@example.invalid")[0]["subject"]
