import json
import re
from importlib import import_module
from importlib.metadata import distribution

from atomforge_core.registry.symbol_path import SymbolPath


def distribution_list(distribution: list[str] | str) -> list[str]:
    """A manifest's ``distribution`` as a list (its validator already makes a
    single string a list; the field's type still admits one)."""
    return [distribution] if isinstance(distribution, str) else list(distribution)


def normalize_distribution_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def resolve_distribution(name: str) -> str:
    dist = distribution(name)
    text = dist.read_text("direct_url.json")
    if text is not None:
        data = json.loads(text)
        editable = data.get("dir_info", {}).get("editable", False)
        url = data.get("url")
    else:
        editable = False
        url = None

    if editable:
        return f"{name} @ {url}"
    return f"{dist.metadata['Name']}=={dist.version}"


def load_symbol(dotted_path: str | SymbolPath) -> object:
    if isinstance(dotted_path, SymbolPath):
        return dotted_path.load_symbol()

    module_name, symbol_name = dotted_path.split(":", 1)
    module = import_module(module_name)
    return getattr(module, symbol_name)
