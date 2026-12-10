"""Each built-in task's spec names its result type, and the manifest agrees.

``TaskSpec`` is generic in its result type, which is what types
``SubprocessBackend.execute``. The manifest names the result model separately
(the registry reads it before importing the spec), so the two must match.
"""

from importlib import import_module
from importlib.metadata import entry_points

import pytest

from atomforge_core.task.spec import TaskSpec


def _load(path) -> object:
    module, attr = str(path).split(":")
    return getattr(import_module(module), attr)


def _builtin_task_manifests():
    eps = entry_points(group="atomforge.task")
    return sorted(
        (ep for ep in eps if ep.value.startswith("atomforge_builtins.")),
        key=lambda ep: ep.name,
    )


def _result_type_parameter(spec: type[TaskSpec]):
    for cls in spec.__mro__:
        metadata = getattr(cls, "__pydantic_generic_metadata__", None)
        if metadata and metadata["origin"] is TaskSpec and metadata["args"]:
            return metadata["args"][0]
    return None


def test_every_builtin_task_is_covered():
    assert len(_builtin_task_manifests()) == 7


@pytest.mark.parametrize("ep", _builtin_task_manifests(), ids=lambda ep: ep.name)
def test_spec_type_parameter_is_the_manifest_result_model(ep):
    manifest = ep.load()
    spec = _load(manifest.spec_model)
    result_model = _load(manifest.result_model)
    assert _result_type_parameter(spec) is result_model
