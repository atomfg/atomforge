"""`atomforge model variants` and `model info` show the declared structure
support ("Declaring which structures a model variant supports" in the
engineering log)."""

from dataclasses import replace
from typing import Annotated, Literal

import pytest
from click.testing import CliRunner

from atomforge.cli.model.info import info_command
from atomforge.cli.model.variants import variants_command
from atomforge_core.model.metadata import VariantInfo
from atomforge_core.model.spec import ModelSpec, Variant
from atomforge_runtime.registry.model.model_registry import ModelRegistry


class MolLike(ModelSpec):
    kind: Literal["mol-like"] = "mol-like"
    data: Annotated[Literal["organic", "materials"], Variant] = "organic"


def mol_like_variant_info(spec: MolLike) -> VariantInfo:
    if spec.data == "organic":
        return VariantInfo(
            elements=frozenset({"O", "H", "C", "N"}),
            periodicity=frozenset({"isolated"}),
            reads_charge=True,
            reads_spin=True,
        )
    return VariantInfo()


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def fake_registry(monkeypatch):
    from atomforge_core.registry.symbol_path import SymbolPath

    ase_lj = ModelRegistry.default().get("ase-lj")
    found = [
        ase_lj,
        replace(
            ase_lj,
            kind="mol-like",
            model_spec=MolLike,
            variant_info_path=SymbolPath(f"{__name__}:mol_like_variant_info"),
        ),
    ]

    def load_entry_points(self):
        for registration in found:
            self._register(registration, registration.kind)

    monkeypatch.setattr(ModelRegistry, "_load_entry_points", load_entry_points)


def row(output: str, name: str) -> str:
    return next(line for line in output.splitlines() if name in line)


def test_variants_show_the_declared_support(runner, fake_registry):
    result = runner.invoke(variants_command, ["mol-like"], env={"COLUMNS": "200"})

    assert result.exit_code == 0, result.output
    assert "Structure support" in result.output
    organic = row(result.output, "/organic")
    # Elements in order of atomic number.
    assert "H C N O" in organic
    assert "isolated" in organic


def test_variants_without_declared_support_have_no_column(runner, fake_registry):
    result = runner.invoke(variants_command, ["ase-lj"])

    assert result.exit_code == 0, result.output
    assert "Structure support" not in result.output


def test_info_shows_the_default_variants_support(runner, fake_registry):
    result = runner.invoke(info_command, ["mol-like"])

    assert result.exit_code == 0, result.output
    assert "H C N O" in result.output
    assert "Reads charge: yes" in result.output


def test_info_says_what_undeclared_support_means(runner, fake_registry):
    result = runner.invoke(info_command, ["ase-lj"])

    assert result.exit_code == 0, result.output
    assert "Elements: not declared" in result.output
    assert "Reads charge: no" in result.output
