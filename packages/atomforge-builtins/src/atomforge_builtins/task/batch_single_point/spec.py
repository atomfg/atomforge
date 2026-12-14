from typing import Literal

from pydantic import Field, field_validator

from atomforge_core.property import Property
from atomforge_core.structure import StructureData
from atomforge_core.task.spec import TaskSpec

from atomforge_builtins.task.batch_single_point.result import BatchSinglePointResult

from atomforge_builtins.task.batch_single_point.definitions import KIND


class BatchSinglePoint(TaskSpec[BatchSinglePointResult]):
    kind: Literal["batch_single_point"] = KIND
    structures: tuple[StructureData, ...]
    properties: frozenset[Property] = Field(
        default_factory=lambda: frozenset({Property.ENERGY, Property.FORCES})
    )

    def required_model_properties(self) -> frozenset[Property]:
        return self.properties

    @staticmethod
    def _normalize_properties(
        properties: list[Property] | list[str] | frozenset[Property] | None,
    ) -> frozenset[Property]:
        if properties is None:
            return frozenset({Property.ENERGY, Property.FORCES})
        elif len(properties) == 0:
            raise ValueError("At least one property must be requested.")

        requested = frozenset(
            Property(p.lower()) if isinstance(p, str) else p for p in properties
        )
        allowed = frozenset({Property.ENERGY, Property.FORCES})
        if not requested.issubset(allowed):
            raise ValueError(
                f"Invalid properties: {requested - allowed}. Valid properties are: {allowed}"
            )

        return requested

    @field_validator("properties", mode="before")
    @classmethod
    def validate_properties(
        cls, value: list[Property] | list[str] | frozenset[Property] | None
    ) -> frozenset[Property]:
        return cls._normalize_properties(value)
