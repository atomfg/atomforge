from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import TYPE_CHECKING, Any

import rich_click as click
from rich.console import Console
from rich.table import Table

from atomforge.cli.model._support import support_text
from atomforge.cli.model.main import model_cli

if TYPE_CHECKING:
    from atomforge_core.model.metadata import VariantInfo
    from atomforge_core.model.spec import ModelSpec
    from atomforge_core.property import Property
    from atomforge_core.resources.resource_caps import ResourceCapabilities
    from atomforge_runtime.registry.model.model_registration import (
        ModelRegistration,
    )


def _info_cells(
    variant_info: Callable[[ModelSpec], VariantInfo] | None, spec: ModelSpec
) -> list[str]:
    if variant_info is None:
        return []
    info = variant_info(spec)
    return [
        ", ".join(info.training_data) or "",
        info.level_of_theory or "",
        info.description or "",
    ]


def _precisions(capabilities: ResourceCapabilities) -> str:
    if capabilities.precision is None:
        return ""
    if isinstance(capabilities.precision, list):
        return ", ".join(capabilities.precision)
    return "; ".join(
        f"{accelerator}: {', '.join(precisions)}"
        for accelerator, precisions in capabilities.precision.items()
    )


def _properties(properties: Iterable[Property]) -> str:
    return ", ".join(sorted(prop.value for prop in properties))


def _declaration_cells(
    handle: ModelRegistration[Any], specs: Sequence[ModelSpec]
) -> tuple[list[str], list[list[str]]]:
    """Columns for the declarations that differ between variants (none when
    every variant declares the same)."""
    capabilities = [handle.load_resource_capabilities(spec) for spec in specs]
    properties = [handle.load_supported_properties(spec) for spec in specs]
    headers, columns = [], []
    if any(c != capabilities[0] for c in capabilities):
        headers.append("Precision")
        columns.append([_precisions(c) for c in capabilities])
    if any(p != properties[0] for p in properties):
        headers.append("Properties")
        columns.append([_properties(p) for p in properties])
    variant_info = handle.load_variant_info()
    if variant_info is not None:
        support = [support_text(variant_info(spec)) for spec in specs]
        if any(support):
            headers.append("Structure support")
            columns.append(support)
    rows = [list(cells) for cells in zip(*columns)] or [[] for _ in specs]
    return headers, rows


@model_cli.command(
    name="variants",
    help="List the variants (trained models) of a model kind, by variant id.",
)
@click.argument("model_kind")
def variants_command(model_kind: str) -> None:
    from atomforge_runtime.registry.model.model_registry import ModelRegistry

    console = Console()
    registry = ModelRegistry.default()
    try:
        handle = registry.get(model_kind)
    except KeyError:
        console.print(f"[red]Model kind '{model_kind}' not found in registry.[/red]")
        return

    variant_info = handle.load_variant_info()
    table = Table(title=f"Variants of {model_kind}", show_lines=False)
    table.add_column("Variant id", style="cyan", no_wrap=True)
    table.add_column("Default", justify="center")
    if variant_info is not None:
        table.add_column("Training data", style="green")
        table.add_column("Level of theory", style="magenta")
        table.add_column("Description")

    specs = handle.model_spec.variants()
    declaration_headers, declaration_rows = _declaration_cells(handle, specs)
    for header in declaration_headers:
        table.add_column(header)

    try:
        default_name = handle.model_spec().variant_name
    except Exception:  # noqa: BLE001 - a spec with required fields has no default
        default_name = None
    for spec, declarations in zip(specs, declaration_rows):
        is_default = "*" if spec.variant_name == default_name else ""
        table.add_row(
            spec.variant_id,
            is_default,
            *_info_cells(variant_info, spec),
            *declarations,
        )

    console.print(table)
    if handle.model_spec.accepts_local_weights():
        console.print(
            f"{model_kind} also loads local weights: "
            "set weights=LocalWeights(path) on the spec."
        )
