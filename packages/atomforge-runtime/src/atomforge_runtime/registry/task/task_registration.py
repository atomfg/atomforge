from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Generic, cast

from atomforge_core.env.factory import EnvironmentFactory
from atomforge_core.registry.symbol_path import SymbolPath
from atomforge_core.task.capability import TaskCapabilitySpec
from atomforge_core.task.executor import TaskExecutor
from atomforge_core.task.result import TaskResult, TaskResultT
from atomforge_core.task.spec import TaskSpecT, declared_result_type
from atomforge_runtime.registry.loading import (
    load_environment_factory,
    load_instance,
    load_subclass,
)


@dataclass(frozen=True)
class TaskRegistration(Generic[TaskSpecT, TaskResultT]):
    """A registered task: its spec class, and paths to its other components,
    each loaded on first use and then kept (``cached_property`` writes to the
    instance's ``__dict__``, which a frozen dataclass allows)."""

    kind: str
    spec_model: type[TaskSpecT]
    result_model_path: SymbolPath
    executor_class_path: SymbolPath | None
    capability_spec_path: SymbolPath
    environment_factory_path: SymbolPath
    source: list[str]

    # The type parameters come from the registry's caller; loading checks the
    # loaded symbol against the base class only, hence the casts.

    @cached_property
    def _result_model(self) -> type[TaskResultT]:
        loaded = load_subclass(
            self.result_model_path,
            TaskResult,
            registration_label="Task registration",
            kind=self.kind,
            field_name="result_model",
        )
        # The spec's type parameter types SubprocessBackend.execute; this
        # class is what the result is validated with. They must agree.
        declared = declared_result_type(self.spec_model)
        if not issubclass(loaded, declared):
            raise TypeError(
                f"Task registration '{self.kind}': the manifest's result_model "
                f"{_qualname(loaded)} is not the result type its spec "
                f"{_qualname(self.spec_model)} declares "
                f"(TaskSpec[{_qualname(declared)}]); name the same class in "
                "both, or a subclass of it in result_model"
            )
        return cast("type[TaskResultT]", loaded)

    @cached_property
    def _executor_class(self) -> type[TaskExecutor[TaskSpecT, TaskResultT]] | None:
        if self.executor_class_path is None:
            return None
        loaded = load_subclass(
            self.executor_class_path,
            TaskExecutor,
            registration_label="Task registration",
            kind=self.kind,
            field_name="executor_class",
        )
        return cast("type[TaskExecutor[TaskSpecT, TaskResultT]]", loaded)

    @cached_property
    def _capability_spec(self) -> TaskCapabilitySpec:
        return load_instance(
            self.capability_spec_path,
            TaskCapabilitySpec,
            registration_label="Task registration",
            kind=self.kind,
            field_name="capability_spec",
        )

    @cached_property
    def _environment_factory(self) -> EnvironmentFactory[TaskSpecT]:
        return load_environment_factory(
            self.environment_factory_path,
            distribution=self.source,
            registration_label="Task registration",
            kind=self.kind,
            field_name="environment_factory",
        )

    def load_result_model(self) -> type[TaskResultT]:
        return self._result_model

    def load_executor_class(self) -> type[TaskExecutor[TaskSpecT, TaskResultT]] | None:
        return self._executor_class

    def has_default_executor(self) -> bool:
        return self.executor_class_path is not None

    def load_capability_spec(self) -> TaskCapabilitySpec:
        return self._capability_spec

    def load_environment_factory(self) -> EnvironmentFactory[TaskSpecT]:
        return self._environment_factory

    def _strict_validation_entries(
        self,
    ) -> list[tuple[str, SymbolPath | None, Callable[[], Any]]]:
        return [
            ("result_model", self.result_model_path, self.load_result_model),
            ("executor_class", self.executor_class_path, self.load_executor_class),
            (
                "capability_spec",
                self.capability_spec_path,
                self.load_capability_spec,
            ),
            (
                "environment_factory",
                self.environment_factory_path,
                self.load_environment_factory,
            ),
        ]

    def validate_strict(self) -> None:
        for _, _, loader in self._strict_validation_entries():
            loader()


def _qualname(cls: type) -> str:
    return f"{cls.__module__}:{cls.__qualname__}"
