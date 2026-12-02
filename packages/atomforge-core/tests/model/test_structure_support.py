"""Acceptance tests for declared structure support ("Declaring which
structures a model variant supports" in the engineering log).

A variant declares in its ``VariantInfo`` which elements and boundary
conditions it accepts and whether it reads charge and spin;
``check_structure_support`` checks a structure against that declaration and
fills in a neutral singlet where the variant reads charge or spin.
"""

import pytest

from atomforge_core.model.metadata import VariantInfo
from atomforge_core.structure import StructureData
from atomforge_core.structure_support import (
    UnsupportedStructureError,
    check_structure_support,
    structure_periodicity,
)

BOX = [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]]


def structure(
    numbers=(1, 8),
    pbc=(False, False, False),
    charge=None,
    spin_multiplicity=None,
) -> StructureData:
    return StructureData(
        positions=[[float(i), 0.0, 0.0] for i in range(len(numbers))],
        cell=BOX,
        numbers=list(numbers),
        pbc=list(pbc),
        charge=charge,
        spin_multiplicity=spin_multiplicity,
    )


# VariantInfo fields


def test_structure_support_fields_default_to_undeclared_and_not_read():
    info = VariantInfo()

    assert info.elements is None
    assert info.periodicity is None
    assert info.reads_charge is False
    assert info.reads_spin is False


def test_variant_info_holds_the_declared_support():
    info = VariantInfo(
        elements=frozenset({"H", "C", "N", "O"}),
        periodicity=frozenset({"isolated"}),
        reads_charge=True,
        reads_spin=True,
    )

    assert info.elements == frozenset({"H", "C", "N", "O"})
    assert info.periodicity == frozenset({"isolated"})


def test_variant_info_rejects_an_unknown_element_symbol():
    with pytest.raises(ValueError, match="Xx"):
        VariantInfo(elements=frozenset({"H", "Xx"}))


def test_variant_info_rejects_an_unknown_periodicity():
    with pytest.raises(ValueError, match="slab"):
        VariantInfo(periodicity=frozenset({"isolated", "slab"}))


# Periodicity of a structure


@pytest.mark.parametrize(
    ("pbc", "expected"),
    [
        ((False, False, False), "isolated"),
        ((True, True, True), "periodic"),
        ((True, True, False), "mixed"),
        ((False, False, True), "mixed"),
    ],
)
def test_structure_periodicity(pbc, expected):
    assert structure_periodicity(structure(pbc=pbc)) == expected


# The error


def test_unsupported_structure_error_is_a_value_error():
    assert issubclass(UnsupportedStructureError, ValueError)


# Nothing declared


def test_undeclared_support_accepts_any_elements_and_boundary_conditions():
    info = VariantInfo()
    for s in (
        structure(numbers=(29, 79, 92)),
        structure(pbc=(True, True, False)),
        structure(pbc=(True, True, True)),
    ):
        check_structure_support(info, s)


# Elements


def test_declared_elements_accept_a_structure_within_them():
    info = VariantInfo(elements=frozenset({"H", "C", "O"}))

    check_structure_support(info, structure(numbers=(6, 8, 1, 1)))


def test_declared_elements_reject_others_and_name_them():
    info = VariantInfo(elements=frozenset({"H", "C", "O"}))

    with pytest.raises(UnsupportedStructureError) as error:
        check_structure_support(info, structure(numbers=(6, 29, 1, 78)))

    message = str(error.value)
    assert "Cu" in message
    assert "Pt" in message


# Periodicity


@pytest.mark.parametrize(
    ("declared", "pbc"),
    [
        ({"isolated"}, (False, False, False)),
        ({"periodic"}, (True, True, True)),
        ({"isolated", "periodic"}, (True, True, True)),
        ({"isolated", "periodic", "mixed"}, (True, False, True)),
    ],
)
def test_declared_periodicity_accepts(declared, pbc):
    info = VariantInfo(periodicity=frozenset(declared))

    check_structure_support(info, structure(pbc=pbc))


@pytest.mark.parametrize(
    ("declared", "pbc"),
    [
        ({"isolated"}, (True, True, True)),
        ({"periodic"}, (False, False, False)),
        ({"isolated", "periodic"}, (True, False, True)),
    ],
)
def test_declared_periodicity_rejects_and_names_the_boundary_conditions(declared, pbc):
    info = VariantInfo(periodicity=frozenset(declared))

    with pytest.raises(UnsupportedStructureError) as error:
        check_structure_support(info, structure(pbc=pbc))

    assert structure_periodicity(structure(pbc=pbc)) in str(error.value)


# Charge and spin, for a variant that does not read them


@pytest.mark.parametrize(
    ("charge", "spin_multiplicity"),
    [(None, None), (0, None), (None, 1), (0, 1)],
)
def test_neutral_singlet_passes_a_variant_that_does_not_read_charge_or_spin(
    charge, spin_multiplicity
):
    s = structure(charge=charge, spin_multiplicity=spin_multiplicity)

    checked = check_structure_support(VariantInfo(), s)

    assert checked.charge == charge
    assert checked.spin_multiplicity == spin_multiplicity


@pytest.mark.parametrize("charge", [-1, 1, 2])
def test_a_variant_that_does_not_read_charge_rejects_a_charged_structure(charge):
    with pytest.raises(UnsupportedStructureError, match="charge"):
        check_structure_support(VariantInfo(), structure(charge=charge))


@pytest.mark.parametrize("spin_multiplicity", [2, 3])
def test_a_variant_that_does_not_read_spin_rejects_an_open_shell_structure(
    spin_multiplicity,
):
    with pytest.raises(UnsupportedStructureError, match="spin"):
        check_structure_support(
            VariantInfo(), structure(spin_multiplicity=spin_multiplicity)
        )


def test_charge_and_spin_are_checked_separately():
    info = VariantInfo(reads_charge=True)

    check_structure_support(info, structure(charge=-1))
    with pytest.raises(UnsupportedStructureError, match="spin"):
        check_structure_support(info, structure(charge=-1, spin_multiplicity=2))


# Charge and spin, for a variant that reads them


def test_none_is_a_neutral_singlet_for_a_variant_that_reads_charge_and_spin():
    info = VariantInfo(reads_charge=True, reads_spin=True)

    checked = check_structure_support(info, structure())

    assert checked.charge == 0
    assert checked.spin_multiplicity == 1


def test_only_the_fields_a_variant_reads_are_filled_in():
    checked = check_structure_support(VariantInfo(reads_charge=True), structure())

    assert checked.charge == 0
    assert checked.spin_multiplicity is None


def test_given_charge_and_spin_reach_a_variant_that_reads_them():
    info = VariantInfo(reads_charge=True, reads_spin=True)

    checked = check_structure_support(info, structure(charge=-1, spin_multiplicity=2))

    assert checked.charge == -1
    assert checked.spin_multiplicity == 2


def test_filling_in_does_not_change_the_given_structure():
    info = VariantInfo(reads_charge=True, reads_spin=True)
    s = structure()

    check_structure_support(info, s)

    assert s.charge is None
    assert s.spin_multiplicity is None


def test_the_checked_structure_keeps_everything_else():
    info = VariantInfo(reads_charge=True, reads_spin=True)
    s = structure(numbers=(6, 8), pbc=(True, True, True))

    checked = check_structure_support(info, s)

    assert checked.numbers == s.numbers
    assert checked.positions == s.positions
    assert checked.cell == s.cell
    assert checked.pbc == s.pbc


# Several violations


def test_every_violation_is_named():
    info = VariantInfo(
        elements=frozenset({"H", "O"}), periodicity=frozenset({"isolated"})
    )

    with pytest.raises(UnsupportedStructureError) as error:
        check_structure_support(
            info, structure(numbers=(1, 29), pbc=(True, True, True), charge=-1)
        )

    message = str(error.value)
    assert "Cu" in message
    assert "periodic" in message
    assert "charge" in message
