"""Commands for the admin on the host, inside the app container (same database and rules as the panel):

    docker exec <container of minecraft_web> flask --app minecraft_access.wsgi reserve-names [--premium] [--operator] NAME...
    docker exec <container of minecraft_web> flask --app minecraft_access.wsgi check-names
    docker exec <container of minecraft_web> flask --app minecraft_access.wsgi sync-names
"""
import click
from flask import current_app

from . import db, directory, game, namecheck, service


def register(app):
    @app.cli.command("reserve-names")
    @click.option("--premium", is_flag=True, help="Original (Microsoft) accounts; without it: offline names.")
    @click.option("--operator", is_flag=True, help="Operator once the admin claims the name (ignored for others).")
    @click.argument("names", nargs=-1, required=True)
    def reserve_names(premium, operator, names):
        """Reserve names of the old crew, like the panel (People > Reserve names)."""
        bad = [n for n in names if not game.valid_name(n)]
        if bad:
            raise click.UsageError("invalid names: " + ", ".join(bad))
        added, updated, unchanged = service.reserve_names(list(names), premium, operator)
        click.echo(f"reserved {added}, updated {updated}, already there {unchanged} "
                   f"({'premium' if premium else 'offline'}{', operator' if operator else ''})")

    @app.cli.command("check-names")
    def check_names():
        """Read only: Minecraft names that the name check refuses today. Prints counts and row ids, never names."""
        cfg = current_app.config["MC"]
        if not namecheck.enabled(cfg):
            raise click.ClickException("MC_NAME_CHECK_URL is empty: no name check configured")
        rows = db.all_rows("SELECT id, name, status FROM names ORDER BY id")
        try:
            refused = [r for r in rows if not namecheck.allowed(cfg, game.plain_name(r["name"]))]
        except namecheck.Unavailable:
            raise click.ClickException("the name check does not answer") from None
        click.echo(f"NAMES checked={len(rows)} refused={len(refused)}")
        for r in refused:
            click.echo(f"  name id {r['id']} ({r['status']})")

    @app.cli.command("sync-names")
    def sync_names():
        """Names of the people from Zitadel now (the app does it by itself every MC_NAME_SYNC_MINUTES)."""
        if not directory.enabled(current_app.config["MC"]):
            raise click.ClickException("MC_ZITADEL_TOKEN is empty: names are read only at each sign-in")
        try:
            checked, changed, missing = service.sync_names()
        except directory.Unavailable:
            raise click.ClickException("Zitadel does not answer") from None
        click.echo(f"PEOPLE checked={checked} changed={changed} not_found={missing}")
