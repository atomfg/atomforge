import rich_click as click


@click.group(name="task", help="Commands related to task management.")
def task_cli() -> None:
    pass
