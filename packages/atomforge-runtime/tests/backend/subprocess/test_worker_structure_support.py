"""Acceptance tests for declared structure support in the worker
("Declaring which structures a model variant supports" in the engineering
log).

The worker checks every structure a task computes against the variant's
declared support before ``compute()``, and reports a structure outside it as
an incompatibility, not an error.
"""

import pytest

from atomforge_core.protocol.request import InitModelRequest, TaskRequest
from atomforge_core.protocol.response import (
    IncompatibilityResponse,
    InitModelResponse,
    TaskResponse,
)
from atomforge_core.resources.resource_models import ExecutionResources
from atomforge_core.structure import StructureData
from atomforge_runtime.backend.subprocess.worker import SubprocessWorker
from atomforge_runtime.resources import Availability, SystemResources

from runtime_fakes import FakeTask, build_task_registry
from support_fakes import RecordingExecutor, build_support_model_registry

BOX = [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]]


def structure(
    numbers=(1, 8), pbc=(False, False, False), charge=None, spin_multiplicity=None
) -> StructureData:
    return StructureData(
        positions=[[4.5 + i, 0.0, 0.0] for i in range(len(numbers))],
        cell=BOX,
        numbers=list(numbers),
        pbc=list(pbc),
        charge=charge,
        spin_multiplicity=spin_multiplicity,
    )


@pytest.fixture
def worker():
    RecordingExecutor.received = []
    return SubprocessWorker(
        stdin=None,
        stdout=None,
        stderr=None,
        name="test_worker",
        task_registry=build_task_registry(),
        model_registry=build_support_model_registry(),
        system_resources=SystemResources(
            cpu_count=4,
            platform="test_platform",
            architecture="test_architecture",
            hostname="test_hostname",
            gpu_available=Availability.UNAVAILABLE,
        ),
    )


def init_model(worker, kind: str) -> str:
    response, _ = worker._handle_request(
        InitModelRequest(
            request_id="init",
            model_kind=kind,
            model_payload={"kind": kind},
            exec_resources=ExecutionResources(),
        )
    )
    assert isinstance(response, InitModelResponse), response
    return response.model_session_id


def run_task(worker, kind: str, s: StructureData):
    session_id = init_model(worker, kind)
    response, should_exit = worker._handle_request(
        TaskRequest(
            request_id="task",
            model_session_id=session_id,
            task_kind="fake-task",
            task_payload=FakeTask(structure=s).model_dump(),
        )
    )
    assert not should_exit
    return response


# A variant that declares its support


def test_supported_structure_runs(worker):
    response = run_task(worker, "fake-limited", structure())

    assert isinstance(response, TaskResponse), response
    assert len(RecordingExecutor.received) == 1


@pytest.mark.parametrize(
    ("s", "named"),
    [
        (structure(numbers=(1, 29)), "Cu"),
        (structure(pbc=(True, True, True)), "periodic"),
        (structure(spin_multiplicity=3), "spin"),
    ],
    ids=["element", "periodicity", "spin"],
)
def test_unsupported_structure_is_an_incompatibility(worker, s, named):
    response = run_task(worker, "fake-limited", s)

    assert isinstance(response, IncompatibilityResponse), response
    assert response.task_kind == "fake-task"
    assert named in response.reason


def test_unsupported_structure_never_reaches_the_executor(worker):
    run_task(worker, "fake-limited", structure(numbers=(1, 29)))

    assert RecordingExecutor.received == []


def test_executor_receives_a_neutral_charge_for_none(worker):
    run_task(worker, "fake-limited", structure())

    (received,) = RecordingExecutor.received
    assert received.charge == 0
    # The variant does not read spin, so it is not filled in.
    assert received.spin_multiplicity is None


def test_executor_receives_the_given_charge(worker):
    run_task(worker, "fake-limited", structure(charge=-1))

    (received,) = RecordingExecutor.received
    assert received.charge == -1


# A model without a variant_info callable reads neither charge nor spin


def test_model_without_variant_info_accepts_any_elements_and_pbc(worker):
    response = run_task(
        worker, "fake-model", structure(numbers=(29, 79), pbc=(True, False, True))
    )

    assert isinstance(response, TaskResponse), response


def test_model_without_variant_info_accepts_a_neutral_singlet(worker):
    response = run_task(worker, "fake-model", structure(charge=0, spin_multiplicity=1))

    assert isinstance(response, TaskResponse), response


def test_model_without_variant_info_rejects_a_charged_structure(worker):
    response = run_task(worker, "fake-model", structure(charge=-1))

    assert isinstance(response, IncompatibilityResponse), response
    assert "charge" in response.reason


# An executor that raises the error itself


def test_executor_raised_unsupported_structure_is_an_incompatibility(worker):
    response = run_task(worker, "fake-self-checking", structure(numbers=(6, 8)))

    assert isinstance(response, IncompatibilityResponse), response
    assert "no type for C" in response.reason


def test_worker_keeps_serving_after_an_incompatibility(worker):
    run_task(worker, "fake-limited", structure(numbers=(1, 29)))

    response = run_task(worker, "fake-limited", structure())

    assert isinstance(response, TaskResponse), response
