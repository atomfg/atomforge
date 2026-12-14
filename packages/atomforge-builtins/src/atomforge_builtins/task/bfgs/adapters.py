from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from atomforge_core.model.executor import ModelExecutor
from atomforge_core.property import Property
from atomforge_core.structure import StructureData

if TYPE_CHECKING:
    from ase import Atoms
    from ase.calculators.calculator import Calculator


class ModelCalculatorAdapter:
    implemented_properties = ["energy", "forces"]

    def __new__(cls, model_executor: ModelExecutor) -> Calculator:
        from ase.calculators.calculator import Calculator

        class ASEModelCalculatorAdapter(Calculator):
            implemented_properties = cls.implemented_properties

            def __init__(self, executor: ModelExecutor) -> None:
                super().__init__()
                self.model_executor = executor

            def calculate(
                self,
                atoms: Atoms | None = None,
                properties: Sequence[str] | None = None,
                system_changes: Sequence[str] | None = None,
            ) -> None:
                import numpy as np

                atoms = atoms if atoms is not None else self.atoms
                if atoms is None:
                    raise ValueError("No atoms to calculate.")
                structure = convert_to_structure(atoms)
                model_result = self.model_executor.compute(
                    structure, frozenset({Property.ENERGY, Property.FORCES})
                )
                self.results["energy"] = model_result.energy
                # ModelResult.forces is a nested list; ASE needs an array.
                self.results["forces"] = np.asarray(model_result.forces, dtype=float)

        return ASEModelCalculatorAdapter(model_executor)


# Total charge and spin multiplicity travel in atoms.info under these keys
# (the convention of fairchem and atomforge.ase).
CHARGE_KEY = "charge"
SPIN_KEY = "spin"


def convert_to_atoms(structure: StructureData) -> Atoms:
    from ase import Atoms

    atoms = Atoms(
        numbers=structure.numbers,
        positions=structure.positions,
        cell=structure.cell,
        pbc=structure.pbc,
    )
    if structure.charge is not None:
        atoms.info[CHARGE_KEY] = structure.charge
    if structure.spin_multiplicity is not None:
        atoms.info[SPIN_KEY] = structure.spin_multiplicity
    return atoms


def convert_to_structure(atoms: Atoms) -> StructureData:
    return StructureData(
        numbers=atoms.get_atomic_numbers().tolist(),
        positions=atoms.get_positions().tolist(),
        cell=atoms.get_cell().tolist(),
        pbc=atoms.get_pbc().tolist(),
        charge=atoms.info.get(CHARGE_KEY),
        spin_multiplicity=atoms.info.get(SPIN_KEY),
    )
