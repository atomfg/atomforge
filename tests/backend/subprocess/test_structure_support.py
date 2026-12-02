"""Acceptance tests for declared structure support through the backend
("Declaring which structures a model variant supports" in the engineering
log).

The real worker module runs with the current interpreter (no uv environment
is created) and the built-in ``trivial`` model, which has no ``variant_info``
and so reads neither charge nor spin: a charged structure is outside its
support.
"""

import sys
from pathlib import Path

import pytest

from atomforge.backend.subprocess.backend import SubprocessBackend
from atomforge.env.base.handle import EnvironmentHandle
from atomforge.env.base.info import EnvironmentInfo
from atomforge.settings.settings import AtomforgeSettings
from atomforge_builtins.model.trivial_model import Trivial
from atomforge_builtins.task.single_point import SinglePoint
from atomforge_core.structure import StructureData


@pytest.fixture
def real_worker_backend(mocker, tmp_path):
    """A backend whose environments are the current interpreter."""
    backend = SubprocessBackend(
        settings=AtomforgeSettings(
            env_search_paths=(tmp_path,), env_install_path=tmp_path
        )
    )
    handle = EnvironmentHandle(name="current", provider="uv", path=tmp_path)
    mocker.patch.object(
        backend._environment_provider, "ensure_environment", return_value=handle
    )
    mocker.patch.object(
        backend._environment_provider,
        "inspect_environment",
        return_value=EnvironmentInfo(
            handle=handle, path=tmp_path, python_executable=Path(sys.executable)
        ),
    )
    yield backend
    backend.shutdown()


def water(charge=None, spin_multiplicity=None) -> StructureData:
    return StructureData(
        positions=[[4.5, 0.0, 0.0], [5.5, 0.0, 0.0]],
        cell=[[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]],
        numbers=[1, 8],
        pbc=[False, False, False],
        charge=charge,
        spin_multiplicity=spin_multiplicity,
    )


def test_execute_raises_value_error_naming_the_charge(real_worker_backend):
    with pytest.raises(ValueError, match="charge"):
        real_worker_backend.execute(SinglePoint(structure=water(charge=-1)), Trivial())


def test_try_execute_records_an_incompatibility(real_worker_backend):
    record = real_worker_backend.try_execute(
        SinglePoint(structure=water(charge=-1)), model=Trivial()
    )

    assert record.status == "incompatibility", record.error
    assert "charge" in record.error.message


def test_open_shell_structure_is_an_incompatibility(real_worker_backend):
    record = real_worker_backend.try_execute(
        SinglePoint(structure=water(spin_multiplicity=2)), model=Trivial()
    )

    assert record.status == "incompatibility", record.error
    assert "spin" in record.error.message


def test_neutral_singlet_runs(real_worker_backend):
    record = real_worker_backend.try_execute(
        SinglePoint(structure=water(charge=0, spin_multiplicity=1)),
        model=Trivial(),
    )

    assert record.status == "success", record.error


def test_backend_keeps_working_after_an_incompatibility(real_worker_backend):
    real_worker_backend.try_execute(
        SinglePoint(structure=water(charge=-1)), model=Trivial()
    )

    record = real_worker_backend.try_execute(
        SinglePoint(structure=water()), model=Trivial()
    )

    assert record.status == "success", record.error


def test_charged_relaxation_is_an_incompatibility(real_worker_backend):
    # bfgs runs through ASE atoms; the charge must survive the conversion
    # to reach the check.
    from atomforge_builtins.task.bfgs import BFGS

    record = real_worker_backend.try_execute(
        BFGS(structure=water(charge=-1), max_steps=2), model=Trivial()
    )

    assert record.status == "incompatibility", record.error
    assert "charge" in record.error.message
