from abc import abstractmethod
from dataclasses import dataclass
from typing import Protocol
import typing

from atomforge_core.model.executor import ModelExecutor
from atomforge_core.resources.resource_models import ResolvedResources
from atomforge_core.task.executability import CompatibilityCheck

from typing import TypeVar

from atomforge_core.task.result import TaskResult
from atomforge_core.task.spec import TaskSpec

# A protocol takes its spec contravariantly and returns its result covariantly.
_SpecT_contra = TypeVar("_SpecT_contra", bound=TaskSpec, contravariant=True)
_ResultT_co = TypeVar("_ResultT_co", bound=TaskResult, covariant=True)


@dataclass(frozen=True)
class TaskExecutionContext:
    model_executor: ModelExecutor | None = None
    resolved_resources: ResolvedResources | None = None


def require_model_executor(
    context: TaskExecutionContext, *, task_kind: str
) -> ModelExecutor:
    if context.model_executor is None:
        raise ValueError(
            f"Task of kind {task_kind} requires a model executor, but none was provided"
        )
    return context.model_executor


@typing.runtime_checkable
class TaskExecutor(Protocol[_SpecT_contra, _ResultT_co]):
    @classmethod
    def check_compatibility(
        cls,
        spec: _SpecT_contra,
        context: TaskExecutionContext,
    ) -> CompatibilityCheck:
        return CompatibilityCheck(ok=True)

    @abstractmethod
    def execute(
        self, spec: _SpecT_contra, context: TaskExecutionContext
    ) -> _ResultT_co:
        raise NotImplementedError
