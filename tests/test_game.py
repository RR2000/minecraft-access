import time
import uuid

import bcrypt

from minecraft_access import game

KEY = "L" * 40


def test_offline_uuid_matches_java():
    # UUID.nameUUIDFromBytes("OfflinePlayer:Notch".getBytes(UTF_8)), the value every offline server uses
    assert game.offline_uuid("Notch") == uuid.UUID("b50ad385-829d-3141-a216-7e7d7539ba7f")
    assert game.offline_uuid("notch") != game.offline_uuid("Notch")


def test_names():
    assert game.valid_name("Friend_1") and game.valid_name("abc") and game.valid_name("a" * 16)
    for bad in ("ab", "a" * 17, "with space", "é_bad", "", None, "x-y"):
        assert not game.valid_name(bad)


def test_link_token_roundtrip():
    tok = game.make_link_token(KEY, "Friend_1", False)
    c, err = game.read_link_token(KEY, tok)
    assert err is None and c["name"] == "Friend_1" and c["premium"] is False
    assert c["uuid"] == game.offline_uuid("Friend_1")
    c, err = game.read_link_token(KEY, game.make_link_token(KEY, "Pro", True))
    assert c["premium"] is True


def test_link_token_rejections():
    tok = game.make_link_token(KEY, "Friend_1", False)
    assert game.read_link_token("X" * 40, tok) == (None, "invalid")
    head, body, sig = tok.split(".")
    assert game.read_link_token(KEY, f"{head}.{body}.{sig[:-2]}AA")[1] == "invalid"
    assert game.read_link_token(KEY, "v2." + body + "." + sig)[1] == "invalid"
    assert game.read_link_token(KEY, "garbage")[1] == "invalid"
    assert game.read_link_token(KEY, None)[1] == "invalid"
    expired = game.make_link_token(KEY, "Friend_1", False, exp=time.time() - 1)
    assert game.read_link_token(KEY, expired)[1] == "expired"
    too_long = game.make_link_token(KEY, "Friend_1", False, exp=time.time() + 3600)
    assert game.read_link_token(KEY, too_long)[1] == "invalid"
    wrong_uuid = game.make_link_token(KEY, "Friend_1", False, player_uuid=uuid.uuid4())
    assert game.read_link_token(KEY, wrong_uuid)[1] == "invalid"
    bad_name = game.make_link_token(KEY, "no spaces!", False)
    assert game.read_link_token(KEY, bad_name)[1] == "invalid"


def test_signed_links():
    tok = game.sign("S" * 40, "decide", {"a": 1, "r": 2}, 60)
    assert game.unsign("S" * 40, "decide", tok) == ({"a": 1, "r": 2}, None)
    assert game.unsign("S" * 40, "reset", tok)[1] == "invalid"          # another purpose
    assert game.unsign("T" * 40, "decide", tok)[1] == "invalid"
    assert game.unsign("S" * 40, "decide", game.sign("S" * 40, "decide", {}, -5))[1] == "expired"
    assert game.unsign("S" * 40, "decide", "a.b.c")[1] == "invalid"


def test_password_rules():
    assert game.password_problem("short", "Friend") == "pw_short"
    assert game.password_problem("x" * 72, "Friend") == "pw_long"
    assert game.password_problem("with spaces inside", "Friend") == "pw_space"
    assert game.password_problem("FriendName", "friendname") == "pw_name"
    assert game.password_problem("a-good-password", "Friend") is None
    assert game.password_problem("é" * 36, "Friend") == "pw_long"          # 72 bytes in UTF-8


def test_bcrypt_is_librelogin_format():
    h = game.hash_password("a-good-password")
    assert h.startswith("$2a$10$") and len(h) == 60
    assert game.check_password("a-good-password", h) and not game.check_password("other", h)
    f = game.librelogin_fields(h)
    assert f["algo"] == "BCrypt-2A" and len(f["salt"]) == 22 and f["hash"].startswith("10$") and len(f["hash"]) == 34
    # LibreLogin's CryptoUtil.rawBcryptFromHashed puts it back together like this
    raw = "$%s$%s$%s%s" % (f["algo"].replace("BCrypt-", "").lower(), f["hash"].split("$")[0], f["salt"],
                           f["hash"].split("$")[1])
    assert raw == h and bcrypt.checkpw(b"a-good-password", raw.encode())
    assert game.librelogin_fields(None) is None
