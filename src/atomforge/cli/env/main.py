import rich_click as click


@click.group(name="env", help="Commands related to worker environments.")
def env_cli() -> None:
    pass
