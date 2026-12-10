from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, Generic, TypeVar

from typing_extensions import Self

from atomforge_runtime.registry.strict import (
    RegistryStrictValidationError,
    StrictValidationFailure,
)


RegistrationT = TypeVar("RegistrationT")


class EntryPointRegistryBase(Generic[RegistrationT]):
    entry_point_group: str
    manifest_type: type
    # (manifest, entry_point_name=..., entry_point_package=...) ->
    # (registration, kind)
    converter: Callable[..., tuple[RegistrationT, str]]
    kind_label: str

    def __init__(self) -> None:
        self._registrations: dict[str, RegistrationT] = {}

    def _register(self, registration: RegistrationT, kind: str) -> None:
        if kind in self._registrations:
            raise ValueError(f"{self.kind_label} already registered: {kind}")
        self._registrations[kind] = registration

    def get(self, kind: str) -> RegistrationT:
        try:
            return self._registrations[kind]
        except KeyError as exc:
            raise KeyError(f"Unknown {self.kind_label}: {kind}") from exc

    def __iter__(self) -> Iterator[tuple[str, RegistrationT]]:
        return iter(self._registrations.items())

    def _load_entry_points(self) -> None:
        from importlib.metadata import entry_points

        eps = entry_points(group=self.entry_point_group)
        entry_point_packages: dict[str, str] = {}

        for ep in eps:
            manifest = ep.load()

            if not isinstance(manifest, self.manifest_type):
                raise TypeError(
                    f"Entry point '{ep.name}' must be a {self.manifest_type.__name__} instance"
                )

            if ep.dist is None:
                raise ValueError(
                    f"Entry point '{ep.name}' does not come from an installed "
                    "distribution"
                )
            package = ep.dist.name
            registration, kind = self.converter(
                manifest, entry_point_name=ep.name, entry_point_package=package
            )

            if kind in self._registrations:
                raise ValueError(
                    f"{self.kind_label} already registered: {ep.name} (from {package} and {entry_point_packages[kind]})"
                )

            self._register(registration, kind)
            entry_point_packages[kind] = package

    def _collect_registration_strict_failures(
        self, registration: Any
    ) -> list[StrictValidationFailure]:
        collect_checks = getattr(registration, "_strict_validation_entries", None)
        if collect_checks is None:
            registration.validate_strict()
            return []

        failures = []
        for field_name, path, loader in collect_checks():
            try:
                loader()
            except Exception as exc:
                failures.append(
                    StrictValidationFailure(
                        kind_label=self.kind_label,
                        registration_kind=registration.kind,
                        field_name=field_name,
                        path=None if path is None else str(path),
                        message=str(exc),
                    )
                )
        return failures

    @classmethod
    def default(cls) -> Self:
        instance = cls()
        instance._load_entry_points()
        return instance

    @classmethod
    def strict(cls) -> Self:
        instance = cls.default()
        failures = []
        for _, registration in instance:
            failures.extend(
                instance._collect_registration_strict_failures(registration)
            )
        if failures:
            raise RegistryStrictValidationError(failures)
        return instance
