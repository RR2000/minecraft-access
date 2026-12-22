"""Settings from environment variables (README, "Configuration")."""
import ipaddress
import os
import re


class ConfigError(Exception):
    pass


def _list(value):
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def _webhook_base(value):
    value = (value or "").strip()
    return value if not value or value.endswith("/") else value + "/"


def load(env=None):
    e = dict(os.environ if env is None else env)
    c = {
        "BASE_URL": e.get("MC_BASE_URL", "https://minecraft.raoulrondinella.dev").rstrip("/"),
        "ENV_LABEL": e.get("MC_ENV_LABEL", ""),
        "SERVER_ADDRESS": e.get("MC_SERVER_ADDRESS", "raoulrondinella.dev"),
        "VERSIONS_FILE": e.get("MC_VERSIONS_FILE", "/versions/versions.json"),   # written by ferraglia, read only
        # the world settings as ferraglia keeps them (values, what each world got), same read-only folder
        "WORLD_SETTINGS_FILE": e.get("MC_WORLD_SETTINGS_FILE", "/versions/world-settings.json"),
        "CORS_ORIGIN": e.get("MC_CORS_ORIGIN", "https://raoulrondinella.dev"),
        "SESSION_KEY": e.get("MC_SESSION_KEY", ""),
        "SIGNING_KEY": e.get("MC_SIGNING_KEY", ""),
        "LINK_KEY": e.get("MC_LINK_KEY", ""),
        "PLUGIN_TOKEN": e.get("MC_PLUGIN_TOKEN", ""),
        # the plugin API answers only on this port (not published, overlay network "minecraft"); the pages on PORT
        "PLUGIN_PORT": int(e.get("MC_PLUGIN_PORT", "8081")),
        "PLUGIN_NETS": [ipaddress.ip_network(n, strict=False) for n in
                        _list(e.get("MC_PLUGIN_NETS", "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8"))],
        "OIDC_ISSUER": e.get("MC_OIDC_ISSUER", "").rstrip("/"),
        "OIDC_CLIENT_ID": e.get("MC_OIDC_CLIENT_ID", ""),
        "OIDC_CLIENT_SECRET": e.get("MC_OIDC_CLIENT_SECRET", ""),
        "OIDC_SIGNUP_ORG_ID": e.get("MC_OIDC_SIGNUP_ORG_ID", ""),
        "OIDC_ALLOW_HTTP": e.get("MC_OIDC_ALLOW_HTTP", "") == "1",
        # API access with Zitadel tokens (api_token.py): the API application of the app (client id, secret, project
        # id), written by ferraglia's deploy from the file of its auth config. Empty = off, a bearer token gets 401.
        "API_CLIENT_ID": e.get("MC_API_CLIENT_ID", ""),
        "API_CLIENT_SECRET": e.get("MC_API_CLIENT_SECRET", ""),
        "API_PROJECT_ID": e.get("MC_API_PROJECT_ID", ""),
        "ADMIN_EMAILS": [x.lower() for x in _list(e.get("MC_ADMIN_EMAILS", "raoul@raoulrondinella.dev"))],
        # names of the people follow Zitadel: a read-only machine user (token) reads the profiles of the known subjects
        # (README, "Names follow the login"); empty token = only at each person's sign-in
        "ZITADEL_API": e.get("MC_ZITADEL_API", "").rstrip("/") or e.get("MC_OIDC_ISSUER", "").rstrip("/"),
        "ZITADEL_TOKEN": e.get("MC_ZITADEL_TOKEN", ""),
        "NAME_SYNC_MINUTES": int(e.get("MC_NAME_SYNC_MINUTES", "15")),
        # the shared check of offensive names (name-check of the auth stack); empty = no check
        "NAME_CHECK_URL": e.get("MC_NAME_CHECK_URL", "").rstrip("/"),
        "DB": {
            "host": e.get("DB_HOST", "localhost"),
            "port": int(e.get("DB_PORT", "5432")),
            "dbname": e.get("DB_NAME", "minecraft"),
            "user": e.get("DB_USER", "minecraft"),
            "password": e.get("DB_PASSWORD", ""),
        },
        "DB_POOL_MAX": int(e.get("MC_DB_POOL_MAX", "6")),
        "SMTP_HOST": e.get("SMTP_HOST", ""),
        "SMTP_PORT": int(e.get("SMTP_PORT", "587")),
        "SMTP_USERNAME": e.get("SMTP_USERNAME", ""),
        "SMTP_PASSWORD": e.get("SMTP_PASSWORD", ""),
        "MAIL_FROM": e.get("MC_MAIL_FROM", "noreply@raoulrondinella.dev"),
        "MAIL_FROM_NAME": e.get("MC_MAIL_FROM_NAME", "Minecraft · raoulrondinella.dev"),
        # no default: the address of Home Assistant belongs to the deployment, never to this public repository
        "HA_WEBHOOK_BASE": _webhook_base(e.get("MC_HA_WEBHOOK_BASE", "")),
        "HA_WEBHOOK_ID": e.get("MC_HA_WEBHOOK_ID", ""),
        # bursts of refused logins: this many from the same source (or for the same name) in 10 minutes
        "BURST_THRESHOLD": int(e.get("MC_BURST_THRESHOLD", "10")),
        "SESSION_HOURS": int(e.get("MC_SESSION_HOURS", "12")),
        "BACKGROUND": e.get("MC_BACKGROUND", "1") == "1",
        "TESTING": False,
    }
    return c


def check(c):
    """Refuse to start with missing or weak secrets."""
    keys = ("SESSION_KEY", "SIGNING_KEY", "LINK_KEY", "PLUGIN_TOKEN")
    for k in keys:
        if len(c[k]) < 32:
            raise ConfigError(f"MC_{k}: at least 32 characters")
    if len({c[k] for k in keys}) != len(keys):
        raise ConfigError("MC_SESSION_KEY, MC_SIGNING_KEY, MC_LINK_KEY and MC_PLUGIN_TOKEN must be different")
    if not c["OIDC_ISSUER"] or not c["OIDC_CLIENT_ID"]:
        raise ConfigError("MC_OIDC_ISSUER and MC_OIDC_CLIENT_ID are required")
    if not c["OIDC_ISSUER"].startswith("https://") and not c["OIDC_ALLOW_HTTP"]:
        raise ConfigError("MC_OIDC_ISSUER must be https")
    if not c["BASE_URL"].startswith("https://") and not c["OIDC_ALLOW_HTTP"]:
        raise ConfigError("MC_BASE_URL must be https")
    if c["ZITADEL_TOKEN"] and not c["ZITADEL_API"].startswith("https://") and not c["OIDC_ALLOW_HTTP"]:
        raise ConfigError("MC_ZITADEL_API must be https")
    if c["NAME_CHECK_URL"] and not re.match(r"https?://[^/\s]+$", c["NAME_CHECK_URL"]):
        raise ConfigError("MC_NAME_CHECK_URL must be an http(s) address without a path, e.g. http://auth_name-check:8080")
    if c["NAME_SYNC_MINUTES"] < 1:
        raise ConfigError("MC_NAME_SYNC_MINUTES: at least 1")
    if c["HA_WEBHOOK_ID"] and not c["HA_WEBHOOK_BASE"]:
        raise ConfigError("MC_HA_WEBHOOK_BASE is required when MC_HA_WEBHOOK_ID is set")
    if c["HA_WEBHOOK_BASE"] and not re.match(r"https?://[^/\s]+/", c["HA_WEBHOOK_BASE"]):
        raise ConfigError("MC_HA_WEBHOOK_BASE must be an http(s) address, e.g. http://<home-assistant>:8123/api/webhook/")
    if not c["DB"]["password"] and not c["TESTING"]:
        raise ConfigError("DB_PASSWORD is required")
