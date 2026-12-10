"""``kind`` is declared on the spec base classes, so a spec without one fails
at construction, and code typed against the base can read it."""

import pytest
from pydantic import ValidationError

from atomforge_core.model.spec import ModelSpec
from atomforge_core.task.spec import TaskSpec


class _ModelSpecWithoutKind(ModelSpec):
    pass


class _TaskSpecWithoutKind(TaskSpec):
    def required_model_properties(self):
        return frozenset()


@pytest.mark.parametrize("spec_cls", [_ModelSpecWithoutKind, _TaskSpecWithoutKind])
def test_spec_without_kind_fails_at_construction(spec_cls):
    with pytest.raises(ValidationError, match="kind"):
        spec_cls()
