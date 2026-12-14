from typing import Any

from atomforge_runtime.registry.base_converter import (
    ManifestToRegistrationConverterBase,
)
from atomforge_core.registry.errors import RegistryCoreError
from atomforge_core.registry.task_manifest import TaskManifest
from atomforge_runtime.registry.task.task_registration import TaskRegistration
from atomforge_core.task.spec import TaskSpec
from atomforge_runtime.registry.helpers import distribution_list


class TaskRegistryError(RegistryCoreError):
    pass


class ManifestToRegistrationConverter(ManifestToRegistrationConverterBase):
    error_class = TaskRegistryError

    def _load_components(self, manifest: TaskManifest) -> dict[str, Any]:
        return {
            "spec_model": self._load_subclass(
                manifest.spec_model, TaskSpec, "Spec model"
            ),
        }

    def _build_registration(
        self,
        manifest: TaskManifest,
        components: dict[str, Any],
    ) -> TaskRegistration[Any, Any]:
        return TaskRegistration(
            kind=manifest.kind,
            spec_model=components["spec_model"],
            executor_class_path=manifest.executor_cls,
            result_model_path=manifest.result_model,
            capability_spec_path=manifest.capability_spec,
            environment_factory_path=manifest.environment_factory_cls,
            source=distribution_list(manifest.distribution),
        )


def manifest_to_registration(
    manifest: TaskManifest, entry_point_name: str, entry_point_package: str
) -> tuple[TaskRegistration, str]:

    try:
        converter = ManifestToRegistrationConverter()
        return converter(manifest, entry_point_name, entry_point_package)
    except TaskRegistryError as e:
        raise TaskRegistryError(
            f"Error registering '{entry_point_name}' from '{entry_point_package}': {e}"
        ) from e
    except Exception as e:
        raise TaskRegistryError(
            f"Unexpected error registering '{entry_point_name}' from '{entry_point_package}': {e}"
        ) from e
