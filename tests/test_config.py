import pytest

from minecraft_access import config

KEYS = {"MC_SESSION_KEY": "s" * 32, "MC_SIGNING_KEY": "g" * 32, "MC_LINK_KEY": "l" * 32, "MC_PLUGIN_TOKEN": "p" * 32,
        "MC_OIDC_ISSUER": "https://auth.example.invalid", "MC_OIDC_CLIENT_ID": "client", "DB_PASSWORD": "x"}


def test_home_assistant_has_no_default_address():
    c = config.load(KEYS)
    assert c["HA_WEBHOOK_BASE"] == "" and c["HA_WEBHOOK_ID"] == ""
    config.check(c)                                                   # no webhook: starts, alarms off


def test_home_assistant_id_needs_the_base_address():
    with pytest.raises(config.ConfigError, match="MC_HA_WEBHOOK_BASE is required"):
        config.check(config.load({**KEYS, "MC_HA_WEBHOOK_ID": "a" * 20}))
    with pytest.raises(config.ConfigError, match="http"):
        config.check(config.load({**KEYS, "MC_HA_WEBHOOK_ID": "a" * 20, "MC_HA_WEBHOOK_BASE": "ha:8123/api/webhook"}))
    c = config.load({**KEYS, "MC_HA_WEBHOOK_ID": "a" * 20, "MC_HA_WEBHOOK_BASE": "http://ha.example.invalid:8123/api/webhook"})
    config.check(c)
    assert c["HA_WEBHOOK_BASE"] == "http://ha.example.invalid:8123/api/webhook/"   # the slash before the id is added
