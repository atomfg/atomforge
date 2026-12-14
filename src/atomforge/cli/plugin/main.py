import rich_click as click


@click.group(name="plugin", help="Commands related to plugin management.")
def plugin_cli() -> None:
    pass
