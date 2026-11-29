"""Commands for the admin on the host, inside the app container (same database and rules as the panel):

    docker exec <container of minecraft_web> flask --app minecraft_access.wsgi reserve-names [--premium] [--operator] NAME...
"""
import click

from . import game, service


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
