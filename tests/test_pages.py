from tests.conftest import BASE


def test_language(browser):
    en = browser.get("/", headers={"Accept-Language": "en-US"}).get_data(as_text=True)
    assert 'lang="en"' in en and "How to join" in en and '<code id="addr">raoulrondinella.dev</code>' in en
    assert "<code>raoulrondinella.dev</code> (the default port" in en and "{address}" not in en
    it = browser.get("/", headers={"Accept-Language": "it-IT,it;q=0.9"}).get_data(as_text=True)
    assert 'lang="it"' in it and "Come si entra" in it
    other = browser.get("/", headers={"Accept-Language": "de-DE"}).get_data(as_text=True)
    assert 'lang="en"' in other                                      # English is the base language
    r = browser.get("/lang/en?next=/rules")
    assert r.headers["Location"].endswith("/rules") and "__Host-mc-lang=en" in r.headers["Set-Cookie"]
    assert "Rules" in browser.get("/rules", headers={"Accept-Language": "it"}).get_data(as_text=True)
    assert browser.get("/lang/de").status_code == 404
    assert browser.get("/lang/it?next=https://evil.example").headers["Location"].endswith("/")


def test_security_headers(browser):
    h = browser.get("/").headers
    csp = h["Content-Security-Policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp and "script-src 'self'" in csp
    assert h["X-Content-Type-Options"] == "nosniff" and h["Referrer-Policy"] == "same-origin"
    assert h["X-Frame-Options"] == "DENY" and h["Cache-Control"] == "no-store"


def test_referrer_policy_lets_browsers_send_our_origin(browser):
    # with no-referrer, browsers send "Origin: null" on our own form POSTs and check_csrf refuses them (403)
    page = browser.get("/").get_data(as_text=True)
    assert '<meta name="referrer" content="same-origin">' in page and "no-referrer" not in page


def test_static_pages(browser):
    for p, needle in (("/rules", "x-ray"), ("/privacy", "BCrypt"), ("/faq", "<details>")):
        r = browser.get(p)
        assert r.status_code == 200 and needle in r.get_data(as_text=True), p
    for p in ("/static/style.css", "/static/app.js", "/static/theme.js", "/static/icon.svg"):
        assert browser.get(p).status_code == 200


def test_errors_are_pages(browser):
    r = browser.get("/nowhere")
    assert r.status_code == 404 and "Page not found" in r.get_data(as_text=True)
    r = browser.get("/nowhere", headers={"Accept-Language": "it"})
    assert "Pagina non trovata" in r.get_data(as_text=True)
    assert browser.c.post("/account/password/1", base_url=BASE).status_code == 302   # not signed in: to the login


def test_health(browser):
    r = browser.get("/health")
    assert r.status_code == 200 and r.get_data(as_text=True) == "ok\n"


def test_login_page(browser):
    page = browser.get("/login").get_data(as_text=True)
    assert "Create an account" in page and "signup=1" in page


def test_rate_limit_on_login(browser):
    for _ in range(20):
        browser.get("/login/start", headers={"X-Real-IP": "198.51.100.1"})
    assert browser.get("/login/start", headers={"X-Real-IP": "198.51.100.1"}).status_code == 429
    assert browser.get("/login/start", headers={"X-Real-IP": "198.51.100.2"}).status_code == 302
