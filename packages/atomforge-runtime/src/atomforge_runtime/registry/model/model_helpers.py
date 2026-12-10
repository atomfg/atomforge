from typing import Any

from atomforge_runtime.registry.base_converter import (
    ManifestToRegistrationConverterBase,
)
from atomforge_core.registry.errors import RegistryCoreError
from atomforge_core.model.spec import ModelSpec
from atomforge_runtime.registry.helpers import distribution_list
from atomforge_core.registry.model_manifest import ModelManifest
from atomforge_runtime.registry.model.model_registration import ModelRegistration


class ModelRegistryError(RegistryCoreError):
    pass


class ManifestToRegistrationConverter(ManifestToRegistrationConverterBase):
    error_class = ModelRegistryError

    def _load_components(self, manifest: ModelManifest) -> dict[str, Any]:
        return {
            "model_spec": self._load_subclass(
                manifest.model_spec, ModelSpec, "Model spec"
            ),
        }

    def _build_registration(
        self,
        manifest: ModelManifest,
        components: dict[str, Any],
    ) -> ModelRegistration[Any]:
        return ModelRegistration(
            kind=manifest.kind,
            model_spec=components["model_spec"],
            metadata_path=manifest.metadata,
            executor_class_path=manifest.executor_cls,
            supported_properties_path=manifest.supported_properties,
            environment_factory_path=manifest.environment_factory_cls,
            resource_capabilities_path=manifest.resource_capabilities,
            probe_path=manifest.probe,
            variant_info_path=manifest.variant_info,
            task_overrides=manifest.task_overrides,
            source=distribution_list(manifest.distribution),
        )


def manifest_to_registration(
    manifest: ModelManifest, entry_point_name: str, entry_point_package: str
) -> tuple[ModelRegistration, str]:
    try:
        converter = ManifestToRegistrationConverter()
        return converter(manifest, entry_point_name, entry_point_package)
    except ModelRegistryError as exc:
        raise ModelRegistryError(
            f"Error registering '{entry_point_name}' from '{entry_point_package}': {exc}"
        ) from exc
    except Exception as exc:
        raise ModelRegistryError(
            f"Unexpected error registering '{entry_point_name}' from '{entry_point_package}': {exc}"
        ) from exc
