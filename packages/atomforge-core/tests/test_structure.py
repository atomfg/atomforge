import pytest
from pydantic import ValidationError

from atomforge_core.structure import StructureData

CELL = [[5.0, 0.0, 0.0], [0.0, 5.0, 0.0], [0.0, 0.0, 5.0]]


@pytest.mark.parametrize("pbc", [[True], [True, True], [True, True, True, True]])
def test_pbc_must_have_three_entries(pbc):
    # Before the typing pass, pbc was annotated list[bool, bool, bool], which
    # pydantic reads as list[bool], so any length was accepted.
    with pytest.raises(ValidationError):
        StructureData(positions=[[0, 0, 0]], numbers=[1], cell=CELL, pbc=pbc)


def test_pbc_with_three_entries_is_accepted():
    structure = StructureData(
        positions=[[0, 0, 0]], numbers=[1], cell=CELL, pbc=[True, False, True]
    )
    assert structure.pbc == [True, False, True]
