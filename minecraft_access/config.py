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
        "ADMIN_EMAILS": [x.lower() for x in _list(e.get("MC_ADMIN_EMAILS", "raoul@raoulrondinella.dev"))],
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
    if c["HA_WEBHOOK_ID"] and not c["HA_WEBHOOK_BASE"]:
        raise ConfigError("MC_HA_WEBHOOK_BASE is required when MC_HA_WEBHOOK_ID is set")
    if c["HA_WEBHOOK_BASE"] and not re.match(r"https?://[^/\s]+/", c["HA_WEBHOOK_BASE"]):
        raise ConfigError("MC_HA_WEBHOOK_BASE must be an http(s) address, e.g. http://<home-assistant>:8123/api/webhook/")
    if not c["DB"]["password"] and not c["TESTING"]:
        raise ConfigError("DB_PASSWORD is required")
