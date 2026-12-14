import pytest

from atomforge_core.registry.symbol_path import SymbolPath
from atomforge_runtime.registry.task.task_registration import TaskRegistration
from runtime_fakes import (
    OtherFakeResult,
    TypedFakeResult,
    TypedFakeResultSubclass,
    build_broken_task_registration,
    build_typed_task_registration,
)


def test_task_registration_without_default_executor_validates_strict():
    registration = build_broken_task_registration(executor_class_path=None)

    registration.validate_strict()
    assert isinstance(registration, TaskRegistration)


# The spec's type parameter (TaskSpec[ResultT]) is what types
# SubprocessBackend.execute; the manifest's result_model is what the host
# validates the worker's result with. Loading the result model checks that
# they agree, so the typed result cannot differ from the returned one.


def test_result_model_matching_the_spec_type_parameter_loads():
    registration = build_typed_task_registration("TypedFakeResult")

    assert registration.load_result_model() is TypedFakeResult


def test_result_model_may_subclass_the_spec_type_parameter():
    registration = build_typed_task_registration("TypedFakeResultSubclass")

    assert registration.load_result_model() is TypedFakeResultSubclass


def test_result_model_differing_from_the_spec_type_parameter_is_rejected():
    registration = build_typed_task_registration("OtherFakeResult")

    with pytest.raises(TypeError) as excinfo:
        registration.load_result_model()

    message = str(excinfo.value)
    assert "typed-fake" in message
    assert "OtherFakeResult" in message
    assert "TypedFakeResult" in message


def test_strict_validation_reports_a_mismatched_result_model():
    registration = build_typed_task_registration("OtherFakeResult")

    with pytest.raises(TypeError, match="OtherFakeResult"):
        registration.validate_strict()


def test_spec_without_type_parameter_accepts_any_result_model():
    # FakeTask subclasses TaskSpec without a parameter: TaskSpec[TaskResult].
    registration = build_broken_task_registration(
        result_model_path=SymbolPath("runtime_fakes:OtherFakeResult")
    )

    assert registration.load_result_model() is OtherFakeResult
