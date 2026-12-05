"""Bedrock players (Geyser + Floodgate): ".Gamertag" names, always premium, and the code of the waiting room."""
import time

from minecraft_access import game
from tests.conftest import LINK_KEY, sql
from tests.test_admin import admin

CODE = "K7M2QX4P"


def token(name=".Steve", premium=True, **kw):
    return game.make_link_token(LINK_KEY, name, premium, **kw)


def keep(plugin, code=CODE, name=".Steve", **kw):
    return plugin.post("/api/plugin/link-codes", json={"code": code, "token": token(name, **kw)})


def type_code(browser, typed, **kw):
    return browser.post("/code", data={"code": typed}, **kw)


def test_bedrock_names():
    assert game.valid_name(".Steve") and game.valid_name(".a") and game.valid_name(".Fifteen_chars15")
    assert not game.valid_name(".") and not game.valid_name("..x") and not game.valid_name(".Sixteen_chars_16")
    assert not game.valid_name("Ste.ve") and game.plain_name(".Steve") == "Steve" and game.plain_name("Alex") == "Alex"
    assert game.normal_code(" k7m2-qx4p ") == CODE and game.CODE_RE.match(CODE)
    assert not any(ch in game.CODE_ALPHABET for ch in "01OILU")


def test_the_code_opens_the_link_once(browser, plugin):
    assert keep(plugin).status_code == 200
    assert sql("SELECT name FROM link_codes") == [(".Steve",)]
    assert CODE.encode() not in bytes(sql("SELECT hash FROM link_codes")[0][0])
    page = browser.get("/code").get_data(as_text=True)
    assert 'name="code"' in page and "K7M2-QX4P" in page          # the example in the hint
    r = type_code(browser, "k7m2-qx4p")
    assert r.status_code == 303 and r.headers["Location"].startswith("/c/v1.")
    assert ".Steve" in browser.get(r.headers["Location"]).get_data(as_text=True)
    assert type_code(browser, CODE).status_code == 400                # used once
    assert sql("SELECT count(*) FROM link_codes") == [(0,)]


def test_codes_refused(browser, plugin):
    # only Bedrock names, only valid tokens, only codes of the alphabet
    assert keep(plugin, name="Steve", premium=False).status_code == 400
    assert plugin.post("/api/plugin/link-codes", json={"code": CODE, "token": "v1.x.y"}).status_code == 400
    assert keep(plugin, code="K7M2QX40").status_code == 400
    assert keep(plugin, code="K7M2QX4").status_code == 400
    # one live code per name; the same code for another name is a conflict
    keep(plugin)
    keep(plugin, code="ABCDEFGH")
    assert sql("SELECT count(*) FROM link_codes") == [(1,)]
    assert keep(plugin, code="ABCDEFGH", name=".Alex").status_code == 409
    # dropped when the player leaves or gets in
    assert plugin.post("/api/plugin/link-codes", json={"code": "ABCDEFGH", "drop": True}).status_code == 200
    assert type_code(browser, "ABCDEFGH").status_code == 400
    # expired: never more than 10 minutes, and never after the link
    keep(plugin, exp=int(time.time()) + 60)
    assert sql("SELECT expires_at - created_at < interval '2 minutes' FROM link_codes") == [(True,)]
    sql("UPDATE link_codes SET expires_at = now() - interval '1 second'")
    assert type_code(browser, CODE).status_code == 400
    # only the plugin keeps codes
    r = browser.c.post("/api/plugin/link-codes", base_url="https://minecraft.test", json={"code": CODE, "token": token()})
    assert 400 <= r.status_code < 500 and sql("SELECT count(*) FROM link_codes") == [(1,)]     # the expired one


def test_few_tries_per_address(browser, plugin):
    for _ in range(10):
        assert type_code(browser, "ABCDEFGH").status_code == 400
    keep(plugin)
    r = type_code(browser, CODE)
    assert r.status_code == 429 and "Too many tries" in r.get_data(as_text=True)
    assert sql("SELECT count(*) FROM link_codes") == [(1,)]           # a refused try does not burn the code
    assert type_code(browser, CODE, headers={"Origin": "https://evil.example"}).status_code == 403


def test_bedrock_names_are_always_premium(make_browser, plugin):
    a = admin(make_browser)
    a.post("/admin/reserve", {"names": ".Steve Offl1"})
    assert sql("SELECT name, premium FROM names ORDER BY name COLLATE \"C\"") == [(".Steve", True), ("Offl1", False)]
    assert "Bedrock" in a.get("/admin/people").get_data(as_text=True)
