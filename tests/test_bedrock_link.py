"""Bedrock and Java as one player: a person links their Bedrock name to one of their Java names on the site; the
plugin learns the link from GET /names and lets the Bedrock player in as the Java name (same CRACKED UUID)."""
import re

import psycopg
import pytest

from minecraft_access import game
from tests.conftest import DB, sql
from tests.test_admin import admin

XBOX = "00000000-0000-0000-0009-01f2e3d4c5b6"      # Floodgate's UUID of an Xbox account: upper 64 bits zero
OTHER_XBOX = "00000000-0000-0000-0009-000000000002"


def person(sub):
    return sql("SELECT id FROM people WHERE sub = %s", (sub,))[0][0]


def add_name(pid, name, status="active", premium=None, bedrock_id=None):
    premium = game.is_bedrock(name) if premium is None else premium
    return sql("""INSERT INTO names (name, premium, uuid, status, person_id, bedrock_id)
                  VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
               (name, premium, game.offline_uuid(name), status, pid, bedrock_id))[0][0]


@pytest.fixture
def owner(make_browser):
    """A player who owns a Bedrock name (seen online) and two Java names, one offline and one original."""
    b = make_browser()
    b.login(sub="owner", email="owner@example.invalid", name="Owner")
    pid = person("owner")
    b.ids = {"bedrock": add_name(pid, ".Steve", bedrock_id=XBOX), "offline": add_name(pid, "Friend_1", premium=False),
             "premium": add_name(pid, "Friend_P", premium=True)}
    return b


def names_by_name(plugin):
    return {n["name"]: n for n in plugin.get("/api/plugin/names?after=0").get_json()["names"]}


def link(b, java_key, bedrock_key="bedrock"):
    return b.post(f"/account/bedrock/{b.ids[bedrock_key]}/link", {"java": b.ids[java_key]})


def test_the_plugin_sees_the_xbox_account_once(plugin, owner):
    sql("UPDATE names SET bedrock_id = NULL")
    pid = person("owner")
    add_name(pid, ".Alex")
    online = [{"name": ".Steve", "world": None, "bedrock_id": XBOX},
              {"name": ".Alex", "world": None, "bedrock_id": "4c1e0d2a-0000-0000-0009-000000000001"},   # not Floodgate
              {"name": "Friend_1", "world": None, "bedrock_id": OTHER_XBOX}]                          # not Bedrock
    assert plugin.post("/api/plugin/status", json={"worlds": [], "online": online}).status_code == 200
    assert sql("SELECT name, bedrock_id::text FROM names ORDER BY id") == [
        (".Steve", XBOX), ("Friend_1", None), ("Friend_P", None), (".Alex", None)]
    # first seen wins: a gamertag later used by another Xbox account does not move it
    online[0]["bedrock_id"] = OTHER_XBOX
    plugin.post("/api/plugin/status", json={"worlds": [], "online": online})
    assert sql("SELECT bedrock_id::text FROM names WHERE name = '.Steve'") == [(XBOX,)]
    n = names_by_name(plugin)
    assert n[".Steve"]["bedrock_id"] == XBOX and n[".Steve"]["linked"] is None
    assert n["Friend_1"]["bedrock_id"] is None and n["Friend_1"]["linked"] is None


@pytest.mark.parametrize("java,name,offline", [("offline", "Friend_1", True), ("premium", "Friend_P", False)])
def test_link_from_the_site(plugin, owner, java, name, offline):
    page = owner.get("/account").get_data(as_text=True)
    assert f'action="/account/bedrock/{owner.ids["bedrock"]}/link"' in page and "Friend_1" in page
    # the confirmation page says whose inventory it is before anything changes
    r = owner.get(f"/account/bedrock/{owner.ids['bedrock']}/link?java={owner.ids[java]}")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and f"Play .Steve as {name}" in html
    assert "not moved and not deleted" in html and "comes back if you separate" in html
    assert ("Java still asks for" in html) == offline
    assert sql("SELECT linked_to FROM names WHERE name = '.Steve'") == [(None,)]
    before = names_by_name(plugin)[".Steve"]["version"]
    r = link(owner, java)
    assert r.status_code == 302 and r.headers["Location"] == "/account"
    after = names_by_name(plugin)
    assert after[".Steve"]["linked"] == {"name": name, "uuid": str(game.offline_uuid(name))}
    assert after[".Steve"]["version"] > before                       # the plugin hears of it at its next poll
    assert after[name]["linked"] is None and after[name]["premium"] == (not offline)
    page = owner.get("/account").get_data(as_text=True)
    assert f"Plays as <strong>{name}</strong>" in page and "Also played from Bedrock as <strong>.Steve</strong>" in page
    assert sql("SELECT kind, name, details->>'java' FROM events WHERE kind LIKE 'bedrock%%'") == [
        ("bedrock_linked", ".Steve", name)]
    # separate again: the Bedrock name is a player of its own from the next join
    r = owner.post(f"/account/bedrock/{owner.ids['bedrock']}/unlink")
    assert r.status_code == 302
    assert names_by_name(plugin)[".Steve"]["linked"] is None
    assert "Separate .Steve" not in owner.get("/account").get_data(as_text=True)


def test_never_the_java_name_of_another_person(make_browser, plugin, owner):
    other = make_browser()
    other.login(sub="other", email="other@example.invalid", name="Other")
    theirs = add_name(person("other"), "Someone_Else", premium=False)
    reserved = sql("""INSERT INTO names (name, premium, uuid, status) VALUES ('Old_Friend', false, %s, 'reserved')
                      RETURNING id""", (game.offline_uuid("Old_Friend"),))[0][0]
    for java in (theirs, reserved):
        r = owner.get(f"/account/bedrock/{owner.ids['bedrock']}/link?java={java}")
        assert r.status_code == 302
        r = owner.post(f"/account/bedrock/{owner.ids['bedrock']}/link", {"java": java})
        assert r.status_code == 302
        assert "both names must be yours" in owner.get("/account").get_data(as_text=True)
    # nor someone else's Bedrock name to my Java name
    owner.ids["theirs_bedrock"] = add_name(person("other"), ".Other", bedrock_id=OTHER_XBOX)
    link(owner, "offline", bedrock_key="theirs_bedrock")
    # the other person cannot use my names either
    other.ids = owner.ids
    link(other, "offline")
    assert sql("SELECT count(*) FROM names WHERE linked_to IS NOT NULL") == [(0,)]
    # and the database refuses it whatever writes it
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(**DB, autocommit=True) as c:
            c.execute("UPDATE names SET linked_to = %s WHERE id = %s", (theirs, owner.ids["bedrock"]))
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(**DB, autocommit=True) as c:
            c.execute("UPDATE names SET linked_to = %s WHERE id = %s", (reserved, owner.ids["bedrock"]))
    assert not any(n["linked"] for n in names_by_name(plugin).values())


def test_what_may_be_linked(owner):
    pid = person("owner")
    owner.ids["requested"] = add_name(pid, "Waiting_1", status="requested", premium=False)
    owner.ids["unseen"] = add_name(pid, ".Unseen")
    owner.ids["bedrock2"] = add_name(pid, ".Second", bedrock_id=OTHER_XBOX)
    for bedrock, java, text in (("bedrock", "requested", "both names must be active"),
                                ("unseen", "offline", "Join the server once from Bedrock"),
                                ("bedrock", "bedrock2", "joins a Bedrock name to a Java name"),
                                ("offline", "premium", "joins a Bedrock name to a Java name")):
        link(owner, java, bedrock_key=bedrock)
        assert text in owner.get("/account").get_data(as_text=True), (bedrock, java)
    assert sql("SELECT count(*) FROM names WHERE linked_to IS NOT NULL") == [(0,)]
    # one Bedrock name per Java name, one Java name per Bedrock name
    link(owner, "offline")
    link(owner, "offline", bedrock_key="bedrock2")
    assert "Another Bedrock name already plays as that Java name" in owner.get("/account").get_data(as_text=True)
    link(owner, "premium")
    assert "already plays as a Java name" in owner.get("/account").get_data(as_text=True)
    assert sql("SELECT name FROM names WHERE linked_to IS NOT NULL") == [(".Steve",)]
    # the unseen Bedrock name says what to do, the linked Java name is not offered again
    page = owner.get("/account").get_data(as_text=True)
    assert "join the server once from Bedrock, then come back here" in page
    select = re.search(rf'id="bl-{owner.ids["bedrock2"]}"[^>]*>(.*?)</select>', page, re.S).group(1)
    assert "Friend_P" in select and "Friend_1" not in select


def test_the_link_follows_the_owners(make_browser, plugin, owner):
    a = admin(make_browser)
    link(owner, "offline")
    v = names_by_name(plugin)[".Steve"]["version"]
    # the admin unlinks the Java name from the person: the link goes, the Bedrock name gets a new version
    a.post(f"/admin/names/{owner.ids['offline']}/unlink")
    n = names_by_name(plugin)[".Steve"]
    assert n["linked"] is None and n["version"] > v
    # merging two people drops the links (link again from the site)
    sql("UPDATE names SET person_id = %s, status = 'active' WHERE id = %s", (person("owner"), owner.ids["offline"]))
    link(owner, "offline")
    other = make_browser()
    other.login(sub="other2", email="other2@example.invalid", name="Other")
    a.post(f"/admin/people/{person('owner')}/merge", {"into": person("other2"), "confirm": "1"})
    assert sql("SELECT count(*) FROM names WHERE linked_to IS NOT NULL") == [(0,)]


def test_the_admin_sees_and_separates(make_browser, plugin, owner):
    a = admin(make_browser)
    link(owner, "premium")
    page = a.get(f"/admin/people/{person('owner')}").get_data(as_text=True)
    assert "Plays as <strong>Friend_P</strong>" in page and "Also played from Bedrock as <strong>.Steve</strong>" in page
    assert "Separate .Steve from Friend_P" in page
    assert a.post(f"/admin/names/{owner.ids['bedrock']}/separate").status_code == 302
    assert names_by_name(plugin)[".Steve"]["linked"] is None
    assert sql("SELECT kind FROM events WHERE kind = 'bedrock_unlinked'") == [("bedrock_unlinked",)]
    assert a.post(f"/admin/names/{owner.ids['bedrock']}/separate").status_code == 400
    # the owner cannot separate what is not theirs (or not linked): 404
    assert owner.post(f"/account/bedrock/{owner.ids['bedrock']}/unlink").status_code == 404
