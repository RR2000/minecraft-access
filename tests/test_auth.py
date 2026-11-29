import urllib.parse

from minecraft_access import oidc
from tests.conftest import BASE, mails_to, sql


def test_login_creates_person_and_session(browser):
    r = browser.login(sub="u1", email="friend@example.invalid", name="Friend")
    assert r.status_code == 302 and r.headers["Location"].endswith("/account")
    cookie = [h for h in r.headers.getlist("Set-Cookie") if h.startswith("__Host-mc-session=")][0]
    for flag in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
        assert flag in cookie
    assert "Domain" not in cookie
    assert sql("SELECT sub, email, email_verified, name FROM people") == \
        [("u1", "friend@example.invalid", True, "Friend")]
    assert "My Minecraft accounts" in browser.get("/account").get_data(as_text=True)
    # the session table has only the hash of the token
    assert sql("SELECT length(id) FROM sessions") == [(64,)]


def test_authorize_request_uses_pkce_and_scopes(browser, idp):
    browser.login()
    q = idp.authorize_requests[-1]
    assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43
    assert q["scope"] == "openid email profile" and "prompt" not in q
    assert q["redirect_uri"] == BASE + "/auth/callback"


def test_signup_uses_the_minecraft_organisation(browser, idp):
    browser.login(signup=True)
    q = idp.authorize_requests[-1]
    assert q["prompt"] == "create" and q["scope"].endswith("urn:zitadel:iam:org:id:424242")


def test_state_mismatch_is_refused(browser, idp):
    idp.next_user = {"sub": "u1", "email": "a@example.invalid", "email_verified": True}
    r = browser.get("/login/start?next=/account")
    back = urllib.parse.urlsplit(idp.authorize(r.headers["Location"]))
    q = dict(urllib.parse.parse_qsl(back.query), state="other")
    r = browser.get(back.path + "?" + urllib.parse.urlencode(q))
    assert "error=failed" in r.headers["Location"]
    assert sql("SELECT count(*) FROM sessions") == [(0,)]


def test_callback_without_login_cookie(browser):
    assert "error=failed" in browser.get("/auth/callback?code=x&state=y").headers["Location"]


def test_wrong_nonce_and_token_failure(browser, idp):
    idp.wrong_nonce = True
    assert "error=failed" in browser.login().headers["Location"]
    idp.wrong_nonce = False
    idp.fail_token = True
    assert "error=failed" in browser.login().headers["Location"]
    assert sql("SELECT count(*) FROM people") == [(0,)]


def test_unverified_email_is_refused(browser):
    assert "error=unverified" in browser.login(verified=False).headers["Location"]
    assert sql("SELECT count(*) FROM sessions") == [(0,)]


def test_denied_at_the_idp(browser, idp):
    r = browser.get("/login/start")
    idp.next_user = None
    back = urllib.parse.urlsplit(idp.authorize(r.headers["Location"]))
    assert "error=failed" in browser.get(back.path + "?" + back.query).headers["Location"]


def test_login_unavailable(browser, app):
    cfg = app.config["MC"]
    old = cfg["OIDC_ISSUER"]
    cfg["OIDC_ISSUER"] = "http://127.0.0.1:9"
    oidc.forget_discovery()
    try:
        r = browser.get("/login/start")
        assert r.status_code == 503 and "not answering" in r.get_data(as_text=True)
    finally:
        cfg["OIDC_ISSUER"] = old
        oidc.forget_discovery()


def test_next_must_be_local(browser):
    assert browser.login(next_path="//evil.example/x").headers["Location"].endswith("/account")
    assert browser.login(next_path="https://evil.example/").headers["Location"].endswith("/account")


def test_logout_ends_session_and_goes_to_zitadel(browser, idp):
    browser.login()
    r = browser.post("/logout")
    assert r.status_code == 302 and r.headers["Location"].startswith(idp.issuer + "/end_session?")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["Location"]).query))
    assert q["post_logout_redirect_uri"] == BASE + "/" and q["id_token_hint"].count(".") == 2
    assert sql("SELECT count(*) FROM sessions") == [(0,)]
    assert browser.get("/account").status_code == 302


def test_post_without_csrf_is_refused(browser):
    browser.login()
    assert browser.post("/logout", data={"csrf": "nope"}).status_code == 403
    assert browser.c.post("/logout", base_url=BASE, data={"csrf": browser.csrf()},
                          headers={"Origin": "https://evil.example"}).status_code == 403
    assert browser.c.post("/logout", base_url=BASE, data={"csrf": browser.csrf()},
                          headers={"Origin": "null"}).status_code == 403
    assert sql("SELECT count(*) FROM sessions") == [(1,)]


def test_post_with_our_origin_is_accepted(browser):
    browser.login()
    r = browser.c.post("/logout", base_url=BASE, data={"csrf": browser.csrf()}, headers={"Origin": BASE})
    assert r.status_code == 302 and sql("SELECT count(*) FROM sessions") == [(0,)]


def test_forged_session_cookie(browser):
    browser.c.set_cookie("__Host-mc-session", "abc.def", domain="minecraft.test")
    assert browser.get("/account").status_code == 302


def test_admin_from_email(make_browser):
    b = make_browser()
    b.login(sub="raoul", email="raoul@example.invalid", name="Raoul")
    assert sql("SELECT role, person_id IS NOT NULL FROM approvers") == [("admin", True)]
    assert b.get("/admin/").status_code == 200
    other = make_browser()
    other.login(sub="u2", email="other@example.invalid")
    assert other.get("/admin/").status_code == 404
    assert other.get("/admin/requests").status_code == 404


def test_approver_bound_at_first_login(make_browser):
    sql("INSERT INTO approvers (email, role) VALUES ('Helper@Example.invalid', 'approver')")
    b = make_browser()
    b.login(sub="u5", email="helper@example.invalid")
    assert sql("SELECT person_id FROM approvers") == [(1,)]
    assert b.get("/admin/requests").status_code == 200
    assert b.get("/admin/online").status_code == 200
    for p in ("/admin/people", "/admin/worlds", "/admin/security", "/admin/log", "/admin/approvers"):
        assert b.get(p).status_code == 404, p
    assert b.get("/admin/").status_code == 302
    assert not mails_to("helper@example.invalid")
