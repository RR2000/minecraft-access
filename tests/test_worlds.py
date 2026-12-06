import json
import os

from minecraft_access import game

WORLDS_JSON = os.path.join(os.path.dirname(game.__file__), "worlds.json")


def test_worlds_json_is_complete():
    """Every world has a valid, unique name (the Velocity server and container minecraft-<name>), a title and a
    description in English and Italian, ASCII only like the rest of the texts."""
    worlds = json.load(open(WORLDS_JSON, encoding="utf-8"))["worlds"]
    names = [w["name"] for w in worlds]
    assert len(names) == len(set(names))
    for w in worlds:
        assert set(w) == {"name", "title", "en", "it"}, w["name"]
        assert game.WORLD_RE.match(w["name"]) and w["name"] != "_proxy", w["name"]
        for k in ("title", "en", "it"):
            assert w[k].strip() and w[k].isascii(), (w["name"], k)


def test_skyblock_is_listed():
    worlds = {w["name"]: w for w in json.load(open(WORLDS_JSON, encoding="utf-8"))["worlds"]}
    assert "skyblock" in worlds
    assert "/island" in worlds["skyblock"]["en"] and "/oneblock" in worlds["skyblock"]["en"]
    assert "/island" in worlds["skyblock"]["it"] and "/oneblock" in worlds["skyblock"]["it"]
