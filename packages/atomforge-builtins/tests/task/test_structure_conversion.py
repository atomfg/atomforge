"""Charge and spin survive the conversion to ASE atoms and back, so tasks
that run through ASE (bfgs, optimize) give the model the structure's charge
and spin, and the worker's structure support check sees them ("Declaring
which structures a model variant supports" in the engineering log)."""

import pytest

from atomforge_core.structure import StructureData

pytest.importorskip("ase")

from atomforge_builtins.task.bfgs.adapters import (  # noqa: E402
    convert_to_atoms,
    convert_to_structure,
)


def water(**charge_spin) -> StructureData:
    return StructureData(
        positions=[[0.0, 0.0, 0.0], [0.96, 0.0, 0.0], [-0.24, 0.93, 0.0]],
        numbers=[8, 1, 1],
        cell=[[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]],
        pbc=[False, False, False],
        **charge_spin,
    )


def test_charge_and_spin_survive_the_round_trip():
    structure = water(charge=-1, spin_multiplicity=2)

    restored = convert_to_structure(convert_to_atoms(structure))

    assert restored.charge == -1
    assert restored.spin_multiplicity == 2


def test_unset_charge_and_spin_stay_unset():
    restored = convert_to_structure(convert_to_atoms(water()))

    assert restored.charge is None
    assert restored.spin_multiplicity is None
