from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Generic, TypeVar, cast

from atomforge_core.env.factory import EnvironmentFactory
from atomforge_core.model.executor import ModelExecutor
from atomforge_core.model.metadata import ModelMetadata, VariantInfo
from atomforge_core.property import Property
from atomforge_core.resources.resource_caps import ResourceCapabilities
from atomforge_core.model.spec import ModelSpecT
from atomforge_core.resources.resource_probes import ResourceProbe
from atomforge_core.registry.symbol_path import SymbolPath
from atomforge_core.task.executor import TaskExecutor
from atomforge_core.model.declarations import (
    check_resource_capabilities,
    check_supported_properties,
    is_per_variant,
    kind_declaration,
    resolve_declaration,
    union_resource_capabilities,
    union_supported_properties,
)
from atomforge_runtime.registry.loading import (
    load_callable,
    load_environment_factory,
    load_instance,
    load_subclass,
    load_symbol_path,
)

T = TypeVar("T")


def _same_kind_of_error(exc: Exception, message: str) -> Exception:
    """A TypeError or ValueError with ``message``. Not ``type(exc)``: a
    subclass such as pydantic's ValidationError cannot be built from a
    message."""
    return TypeError(message) if isinstance(exc, TypeError) else ValueError(message)


@dataclass(frozen=True)
class ModelRegistration(Generic[ModelSpecT]):
    kind: str
    model_spec: type[ModelSpecT]
    metadata_path: SymbolPath
    executor_class_path: SymbolPath
    supported_properties_path: SymbolPath
    environment_factory_path: SymbolPath
    resource_capabilities_path: SymbolPath
    probe_path: SymbolPath | None = None
    variant_info_path: SymbolPath | None = None
    source: list[str] = field(default_factory=list)
    task_overrides: dict[str, SymbolPath] = field(default_factory=dict)

    # Per-kind results of declarations that are functions of the spec.
    _kind_declarations: dict[str, Any] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    # Components are loaded on first use and then kept: cached_property
    # writes to the instance's __dict__, which a frozen dataclass allows. The
    # spec type parameter comes from the registry's caller; loading checks
    # against the base class only, hence the casts.

    @cached_property
    def _metadata(self) -> ModelMetadata:
        return load_instance(
            self.metadata_path,
            ModelMetadata,
            registration_label="Model registration",
            kind=self.kind,
            field_name="metadata",
        )

    @cached_property
    def _executor_class(self) -> type[ModelExecutor[ModelSpecT]]:
        loaded = load_subclass(
            self.executor_class_path,
            ModelExecutor,
            registration_label="Model registration",
            kind=self.kind,
            field_name="executor_class",
        )
        return cast("type[ModelExecutor[ModelSpecT]]", loaded)

    @cached_property
    def _environment_factory(self) -> EnvironmentFactory[ModelSpecT]:
        return load_environment_factory(
            self.environment_factory_path,
            distribution=self.source,
            registration_label="Model registration",
            kind=self.kind,
            field_name="environment_factory",
        )

    @cached_property
    def _probe(self) -> ResourceProbe | None:
        if self.probe_path is None:
            return None
        return load_callable(
            self.probe_path,
            registration_label="Model registration",
            kind=self.kind,
            field_name="probe",
            reject_classes=True,
        )

    @cached_property
    def _variant_info(self) -> Callable[[ModelSpecT], VariantInfo] | None:
        if self.variant_info_path is None:
            return None
        return load_callable(
            self.variant_info_path,
            registration_label="Model registration",
            kind=self.kind,
            field_name="variant_info",
            reject_classes=True,
        )

    @cached_property
    def _supported_properties(self) -> object:
        return self._load_declaration(
            self.supported_properties_path,
            "supported_properties",
            check_supported_properties,
        )

    @cached_property
    def _resource_capabilities(self) -> object:
        return self._load_declaration(
            self.resource_capabilities_path,
            "resource_capabilities",
            check_resource_capabilities,
        )

    @cached_property
    def _task_override_executors(self) -> dict[str, type[TaskExecutor]]:
        return {}

    def load_metadata(self) -> ModelMetadata:
        return self._metadata

    def load_executor_class(self) -> type[ModelExecutor[ModelSpecT]]:
        return self._executor_class

    def _load_declaration(
        self, path: SymbolPath, field_name: str, check: Callable[[object], object]
    ) -> object:
        """The manifest's value or function of the spec."""
        try:
            declaration = load_symbol_path(path)
            if not is_per_variant(declaration):
                check(declaration)
        except (TypeError, ValueError) as exc:
            raise _same_kind_of_error(
                exc,
                f"Model registration '{self.kind}' failed to load {field_name} "
                f"from '{path}': {exc}",
            ) from exc
        return declaration

    def _declaration_for(
        self,
        declaration: object,
        spec: ModelSpecT | None,
        field_name: str,
        check: Callable[[object], T],
        union: Callable[[Iterable[T]], T],
    ) -> T:
        try:
            if spec is not None:
                return resolve_declaration(declaration, spec, check)
            # The kind as a whole: the union over its variants, computed once.
            if field_name not in self._kind_declarations:
                self._kind_declarations[field_name] = kind_declaration(
                    declaration, self.model_spec, check, union
                )
            return self._kind_declarations[field_name]
        except (TypeError, ValueError) as exc:
            target = "the kind" if spec is None else f"'{spec.variant_id}'"
            raise _same_kind_of_error(
                exc,
                f"Model registration '{self.kind}' failed to declare {field_name} "
                f"for {target}: {exc}",
            ) from exc

    def load_supported_properties(
        self, spec: ModelSpecT | None = None
    ) -> frozenset[Property]:
        """The properties ``spec`` supports or, without a spec, those that
        some variant of the kind supports."""
        return self._declaration_for(
            self._supported_properties,
            spec,
            "supported_properties",
            check_supported_properties,
            union_supported_properties,
        )

    def load_environment_factory(self) -> EnvironmentFactory[ModelSpecT]:
        return self._environment_factory

    def load_resource_capabilities(
        self, spec: ModelSpecT | None = None
    ) -> ResourceCapabilities:
        """The resources ``spec`` supports or, without a spec, the union over
        the variants of the kind."""
        return self._declaration_for(
            self._resource_capabilities,
            spec,
            "resource_capabilities",
            check_resource_capabilities,
            union_resource_capabilities,
        )

    def load_probe(self) -> ResourceProbe | None:
        return self._probe

    def load_variant_info(self) -> Callable[[ModelSpecT], VariantInfo] | None:
        """The manifest's ``variant_info`` callable, or None if it has none."""
        return self._variant_info

    def check_task_override(self, task_kind: str) -> bool:
        return task_kind in self.task_overrides

    def load_task_override_executor_class(
        self, task_kind: str
    ) -> type[TaskExecutor] | None:
        if task_kind not in self.task_overrides:
            return None
        executors = self._task_override_executors
        if task_kind not in executors:
            executors[task_kind] = load_subclass(
                self.task_overrides[task_kind],
                TaskExecutor,
                registration_label="Model registration",
                kind=self.kind,
                field_name=f"task_overrides[{task_kind}]",
            )
        return executors[task_kind]

    def load_all_task_override_executors(self) -> dict[str, type[TaskExecutor]]:
        executors: dict[str, type[TaskExecutor]] = {}
        for task_kind in self.task_overrides:
            executor = self.load_task_override_executor_class(task_kind)
            if executor is not None:
                executors[task_kind] = executor
        return executors

    def _strict_validation_entries(
        self,
    ) -> list[tuple[str, object, Callable[[], Any]]]:
        return [
            ("metadata", self.metadata_path, self.load_metadata),
            ("executor_class", self.executor_class_path, self.load_executor_class),
            (
                "supported_properties",
                self.supported_properties_path,
                self.load_supported_properties,
            ),
            (
                "environment_factory",
                self.environment_factory_path,
                self.load_environment_factory,
            ),
            (
                "resource_capabilities",
                self.resource_capabilities_path,
                self.load_resource_capabilities,
            ),
            ("probe", self.probe_path, self.load_probe),
            (
                "task_override_executors",
                self.task_overrides,
                self.load_all_task_override_executors,
            ),
        ]

    def validate_strict(self) -> None:
        for _, _, loader in self._strict_validation_entries():
            loader()
