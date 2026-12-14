"""``declared_result_type`` reads the result type a task names as the type
parameter of ``TaskSpec``."""

from typing import Generic, Literal

from typing_extensions import TypeVar

from atomforge_core.property import Property
from atomforge_core.task.result import TaskResult
from atomforge_core.task.spec import TaskSpec, declared_result_type


class _Result(TaskResult):
    kind: Literal["t"] = "t"


class _Typed(TaskSpec[_Result]):
    kind: Literal["t"] = "t"

    def required_model_properties(self) -> frozenset[Property]:
        return frozenset()


class _TypedChild(_Typed):
    pass


class _Untyped(TaskSpec):
    kind: Literal["u"] = "u"

    def required_model_properties(self) -> frozenset[Property]:
        return frozenset()


R = TypeVar("R", bound=TaskResult)
S = TypeVar("S", bound=TaskResult)


class _GenericBase(TaskSpec[R], Generic[R]):
    kind: Literal["g"] = "g"

    def required_model_properties(self) -> frozenset[Property]:
        return frozenset()


class _GenericMiddle(_GenericBase[S], Generic[S]):
    pass


class _Specialized(_GenericMiddle[_Result]):
    pass


def test_type_parameter_is_the_declared_result_type():
    assert declared_result_type(_Typed) is _Result


def test_subclass_inherits_the_declared_result_type():
    assert declared_result_type(_TypedChild) is _Result


def test_spec_without_type_parameter_declares_task_result():
    assert declared_result_type(_Untyped) is TaskResult


def test_unresolved_type_parameter_declares_task_result():
    assert declared_result_type(_GenericBase) is TaskResult


def test_result_type_is_resolved_through_generic_bases():
    assert declared_result_type(_GenericBase[_Result]) is _Result
    assert declared_result_type(_Specialized) is _Result
