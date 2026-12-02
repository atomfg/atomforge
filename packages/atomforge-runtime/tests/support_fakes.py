"""Test doubles for declared structure support. Kept apart from
runtime_fakes so that the existing tests do not depend on the new
VariantInfo fields."""

from __future__ import annotations

from typing import Literal

from atomforge_core.model.executor import ModelExecutor
from atomforge_core.model.metadata import VariantInfo
from atomforge_core.model.result import ModelResult
from atomforge_core.model.spec import ModelSpec
from atomforge_core.property import Property
from atomforge_core.structure import StructureData
from atomforge_core.structure_support import UnsupportedStructureError
from atomforge_runtime.registry.model.model_registration import ModelRegistration
from atomforge_runtime.registry.model.model_registry import ModelRegistry

from runtime_fakes import build_model_registration


class LimitedModel(ModelSpec):
    kind: Literal["fake-limited"] = "fake-limited"


def limited_variant_info(spec: LimitedModel) -> VariantInfo:
    return VariantInfo(
        elements=frozenset({"H", "O"}),
        periodicity=frozenset({"isolated"}),
        reads_charge=True,
        reads_spin=False,
    )


class RecordingExecutor(ModelExecutor[ModelSpec]):
    """Records every structure it is asked to compute."""

    received: list[StructureData] = []

    def compute(
        self, structure: StructureData, properties: frozenset[Property]
    ) -> ModelResult:
        type(self).received.append(structure)
        energy = -1.0 if Property.ENERGY in properties else None
        forces = (
            [[0.0, 0.0, 0.0] for _ in structure.numbers]
            if Property.FORCES in properties
            else None
        )
        return ModelResult(energy=energy, forces=forces)


class SelfCheckingModel(ModelSpec):
    kind: Literal["fake-self-checking"] = "fake-self-checking"


class SelfCheckingExecutor(ModelExecutor[SelfCheckingModel]):
    """Raises for a limit known only after loading, as DPA's type map is."""

    def compute(
        self, structure: StructureData, properties: frozenset[Property]
    ) -> ModelResult:
        if 6 in structure.numbers:
            raise UnsupportedStructureError("the checkpoint has no type for C")
        return ModelResult(energy=-1.0, forces=[[0.0] * 3 for _ in structure.numbers])


def _registration(kind, spec, executor, variant_info=None) -> ModelRegistration:
    from atomforge_core.registry.symbol_path import SymbolPath

    return ModelRegistration(
        kind=kind,
        model_spec=spec,
        metadata_path=SymbolPath("runtime_fakes:FakeMetadata"),
        executor_class_path=SymbolPath(f"support_fakes:{executor}"),
        supported_properties_path=SymbolPath("runtime_fakes:FakeSupportedProperties"),
        environment_factory_path=SymbolPath("runtime_fakes:FakeEnvironmentFactory"),
        resource_capabilities_path=SymbolPath("runtime_fakes:FakeResourceCapabilities"),
        variant_info_path=(
            None
            if variant_info is None
            else SymbolPath(f"support_fakes:{variant_info}")
        ),
        source=["runtime-test-plugin"],
    )


def build_support_model_registry() -> ModelRegistry:
    """fake-model (no variant_info, so it reads neither charge nor spin),
    fake-limited (declares its support) and fake-self-checking."""
    registry = ModelRegistry()
    for registration in (
        build_model_registration(),
        _registration(
            "fake-limited", LimitedModel, "RecordingExecutor", "limited_variant_info"
        ),
        _registration("fake-self-checking", SelfCheckingModel, "SelfCheckingExecutor"),
    ):
        registry._register(registration, registration.kind)
    return registry
