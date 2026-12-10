from typing import Any

__all__ = [
    "Property",
    "ModelResult",
    "Reference",
    "ModelMetadata",
    "ModelSpec",
    "Variant",
    "Setting",
    "LocalWeights",
    "VariantInfo",
    "ModelExecutor",
    "ModelSpecT",
    "ResourceCapabilities",
]


def __getattr__(name: str) -> Any:
    if name == "Property":
        from ..property import Property

        return Property
    if name == "ModelResult":
        from .result import ModelResult

        return ModelResult
    if name == "Reference":
        from .metadata import Reference

        return Reference
    if name == "ModelMetadata":
        from .metadata import ModelMetadata

        return ModelMetadata
    if name == "ModelSpec":
        from .spec import ModelSpec

        return ModelSpec
    if name in ("Variant", "Setting"):
        from . import spec

        return getattr(spec, name)
    if name == "LocalWeights":
        from .weights import LocalWeights

        return LocalWeights
    if name == "VariantInfo":
        from .metadata import VariantInfo

        return VariantInfo
    if name == "ModelExecutor":
        from .executor import ModelExecutor

        return ModelExecutor
    if name == "ModelSpecT":
        from .spec import ModelSpecT

        return ModelSpecT

    if name == "ResourceCapabilities":
        from ..resources.resource_caps import ResourceCapabilities

        return ResourceCapabilities
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(__all__)
