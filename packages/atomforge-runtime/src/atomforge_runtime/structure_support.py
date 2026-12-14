"""The worker's check of every structure against the variant's declared
support (``atomforge_core.structure_support``)."""

from __future__ import annotations

from typing import Any

from atomforge_core.model.executor import ModelExecutor
from atomforge_core.model.metadata import VariantInfo
from atomforge_core.model.result import ModelResult
from atomforge_core.property import Property
from atomforge_core.model.spec import ModelSpec
from atomforge_core.structure import StructureData
from atomforge_core.structure_support import check_structure_support
from atomforge_runtime.registry.model.model_registration import ModelRegistration


def variant_info_for(
    registration: ModelRegistration[Any], spec: ModelSpec
) -> VariantInfo:
    """The variant's declared facts; an empty VariantInfo (no declared
    support, reads neither charge nor spin) when the manifest has no
    ``variant_info``."""
    variant_info = registration.load_variant_info()
    if variant_info is None:
        return VariantInfo()
    return variant_info(spec)


class SupportCheckedExecutor(ModelExecutor):
    """Wraps a model executor so that every ``compute()`` first checks the
    structure against the declared support, and receives it with charge and
    spin filled in where the variant reads them. Everything else is the
    wrapped executor's. A task override that calls the model by another
    method than ``compute()`` is not checked."""

    def __init__(self, executor: ModelExecutor, info: VariantInfo) -> None:
        super().__init__(executor.spec, executor.resolved_resources)
        self.wrapped = executor
        self.variant_info = info

    def compute(
        self, structure: StructureData, properties: frozenset[Property]
    ) -> ModelResult:
        checked = check_structure_support(self.variant_info, structure)
        return self.wrapped.compute(checked, properties)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.wrapped, name)
