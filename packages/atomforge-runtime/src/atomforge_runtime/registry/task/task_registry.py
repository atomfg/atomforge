from typing import Any

from atomforge_runtime.registry.registry import EntryPointRegistryBase
from atomforge_runtime.registry.task.task_helpers import manifest_to_registration
from atomforge_runtime.registry.task.task_registration import TaskRegistration
from atomforge_core.registry.task_manifest import TaskManifest


class TaskRegistry(EntryPointRegistryBase[TaskRegistration[Any, Any]]):
    entry_point_group = "atomforge.task"
    manifest_type = TaskManifest
    converter = staticmethod(manifest_to_registration)
    kind_label = "Task kind"
