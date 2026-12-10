import rich_click as click


@click.group(name="model", help="Commands related to model management.")
def model_cli() -> None:
    pass
