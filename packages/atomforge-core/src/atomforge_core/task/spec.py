from __future__ import annotations

from abc import abstractmethod
from typing import TYPE_CHECKING, ClassVar, Generic

from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import TypeVar

from atomforge_core.property import Property
from atomforge_core.task.execution_policy import ExecutionPolicy
from atomforge_core.task.result import TaskResult

# The result type a task produces. A task names it as the type parameter of
# its base class (``class SinglePoint(TaskSpec[SinglePointResult])``), which is
# what types ``SubprocessBackend.execute``; it does not change validation or
# serialization. Covariant, so a ``TaskSpec[SinglePointResult]`` is a
# ``TaskSpec``; a subclass without a parameter produces a ``TaskResult``.
ResultT = TypeVar("ResultT", bound=TaskResult, default=TaskResult, covariant=True)


class TaskSpec(BaseModel, Generic[ResultT]):
    model_config = ConfigDict(extra="forbid", validate_default=True)
    # Task-level execution contract. Subclasses may override this as a class
    # attribute, but it is not part of the serialized task payload.
    requires_model: ClassVar[bool] = True
    execution_policy: ExecutionPolicy = Field(default=ExecutionPolicy.DEFAULT)
    if TYPE_CHECKING:
        # Every task narrows ``kind`` to its own ``Literal`` with a default.
        # Read-only for type checkers, so that narrowing is a valid override
        # (a task is not frozen, and a writable ``str`` could not be narrowed).
        @property
        def kind(self) -> str: ...
    else:
        kind: str

    @abstractmethod
    def required_model_properties(self) -> frozenset[Property]:
        raise NotImplementedError


TaskSpecT = TypeVar("TaskSpecT", bound=TaskSpec)
