"""Checking a structure against a variant's declared support.

A variant declares in its ``VariantInfo`` which elements and boundary
conditions it accepts and whether it reads charge and spin. The worker runs
``check_structure_support`` before every ``compute()``; a structure outside
the support raises ``UnsupportedStructureError``, which the backend reports
as an incompatibility rather than a failure. An executor may raise the same
error for a limit it only knows after loading its model.
"""

from __future__ import annotations

from atomforge_core.elements import SYMBOLS, symbol
from atomforge_core.model.metadata import Periodicity, VariantInfo
from atomforge_core.structure import StructureData

NEUTRAL_CHARGE = 0
SINGLET = 1


class UnsupportedStructureError(ValueError):
    """The structure lies outside what the model variant supports."""


def structure_periodicity(structure: StructureData) -> Periodicity:
    if all(structure.pbc):
        return "periodic"
    if not any(structure.pbc):
        return "isolated"
    return "mixed"


def _violations(info: VariantInfo, structure: StructureData) -> list[str]:
    violations = []
    if info.elements is not None:
        unsupported = sorted(
            {n for n in structure.numbers if symbol(n) not in info.elements}
        )
        if unsupported:
            names = ", ".join(symbol(n) for n in unsupported)
            supported = " ".join(sorted(info.elements, key=_atomic_number))
            violations.append(
                f"elements {names} are not supported (supported: {supported})"
            )
    if info.periodicity is not None:
        kind = structure_periodicity(structure)
        if kind not in info.periodicity:
            supported = ", ".join(sorted(info.periodicity))
            violations.append(
                f"{kind} boundary conditions (pbc={list(structure.pbc)}) are "
                f"not supported (supported: {supported})"
            )
    if not info.reads_charge and structure.charge not in (None, NEUTRAL_CHARGE):
        violations.append(
            f"charge={structure.charge} is given, but the variant does not "
            "read charge and treats every structure as neutral"
        )
    if not info.reads_spin and structure.spin_multiplicity not in (None, SINGLET):
        violations.append(
            f"spin_multiplicity={structure.spin_multiplicity} is given, but "
            "the variant does not read spin"
        )
    return violations


def _atomic_number(element: str) -> int:
    return SYMBOLS.index(element)


def check_structure_support(
    info: VariantInfo, structure: StructureData
) -> StructureData:
    """Check ``structure`` against the declared support in ``info``.

    Raises ``UnsupportedStructureError`` naming every violation. Returns the
    structure with ``None`` charge and spin filled in as a neutral singlet
    where the variant reads them; the given structure is not changed.
    """
    violations = _violations(info, structure)
    if violations:
        raise UnsupportedStructureError(
            "The model variant does not support this structure: "
            + "; ".join(violations)
            + "."
        )
    update = {}
    if info.reads_charge and structure.charge is None:
        update["charge"] = NEUTRAL_CHARGE
    if info.reads_spin and structure.spin_multiplicity is None:
        update["spin_multiplicity"] = SINGLET
    if update:
        return structure.model_copy(update=update)
    return structure
