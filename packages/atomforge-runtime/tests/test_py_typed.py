"""The package ships a py.typed marker, so type checkers use its annotations."""

from importlib.resources import files


def test_package_ships_py_typed():
    assert files("atomforge_runtime").joinpath("py.typed").is_file()
