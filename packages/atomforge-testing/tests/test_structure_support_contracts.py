"""Acceptance tests for declared structure support in the contracts
("Declaring which structures a model variant supports" in the engineering
log).

Declarations are trusted, so no contract tries to verify them. A contract
only avoids structures the variant declares it does not support: a physics
structure outside the support is skipped; the runtime structure, and the bulk
structure used for stress, must be supported, and a test that needs one that
is not fails with a message to set ``runtime_structure``.

Each test runs the contracts in an inner pytest session against a backend
that runs a fake executor in process, as in test_physics_contracts.py.
"""

from pathlib import Path
import re
import sys

import pytest

TESTS_PATH = Path(__file__).resolve().parent

if str(TESTS_PATH) not in sys.path:
    sys.path.insert(0, str(TESTS_PATH))

import testing_fakes  # noqa: E402

PYPROJECT = """\
[project]
name = "fake-plugin"

[project.entry-points.'atomforge.model']
fake = "testing_fakes:fake_manifest"
"""

CASE_MODULE = """\
from pathlib import Path

from atomforge_core.registry.model_manifest import ModelManifest
from atomforge_testing import ModelManifestCase

PYPROJECT = Path(__file__).parent / "pyproject.toml"

MANIFEST = ModelManifest(
    kind="fake-model",
    model_spec="testing_fakes:FakeModel",
    executor_cls="testing_fakes:SpringExecutor",
    supported_properties="testing_fakes:{properties}",
    environment_factory_cls="testing_fakes:FakeEnvironmentFactory",
    metadata="testing_fakes:FakeMetadata",
    resource_capabilities="testing_fakes:F32F64Capabilities",
    variant_info="structure_support_fakes:{variant_info}",
    distribution="fake-plugin",
)

CASE = ModelManifestCase(
    manifest=MANIFEST,
    entry_point_name="fake",
    entry_point_package="fake-plugin",
    pyproject_path=PYPROJECT,
    expected_entry_point_target="testing_fakes:fake_manifest",
)
"""

IN_PROCESS_BACKEND_CONFTEST = """\
import pytest

from fake_case import CASE
from testing_fakes import InProcessBackend


@pytest.fixture(scope="session")
def atomforge_backend():
    return InProcessBackend(CASE.manifest)
"""

PHYSICS_TESTS = """\
from fake_case import CASE
from atomforge_testing import ModelPhysicsContract


class TestFake(ModelPhysicsContract):
    manifest_case = CASE
"""

RUNTIME_TESTS = """\
from fake_case import CASE
from atomforge_testing import ModelSinglePointRuntimeContract


class TestFake(ModelSinglePointRuntimeContract):
    manifest_case = CASE
"""


def write_project(
    pytester, tests, *, variant_info, properties="SpringSupportedProperties"
):
    pytester.makefile(".toml", pyproject=PYPROJECT)
    pytester.makepyfile(
        fake_case=CASE_MODULE.format(variant_info=variant_info, properties=properties)
    )
    pytester.makeconftest(IN_PROCESS_BACKEND_CONFTEST)
    pytester.makepyfile(test_contracts=tests)
    pytester.syspathinsert()


OUTCOME = re.compile(r"::(\w+)\[([^\]]*)\] (PASSED|FAILED|SKIPPED|ERROR)")


def outcomes(result) -> dict[tuple[str, str], str]:
    """Outcome per (test name, parameter id)."""
    found = {}
    for line in result.outlines:
        match = OUTCOME.search(line)
        if match:
            found[(match.group(1), match.group(2))] = match.group(3)
    return found


def by_structure(found, name: str) -> set[str]:
    """Outcomes of the physics checks that ran on one structure."""
    return {
        outcome for (_, param), outcome in found.items() if param.split("-")[-1] == name
    }


def run(pytester):
    return pytester.runpytest_inprocess("--atomforge-runtime", "-v", "-rs")


@pytest.fixture(autouse=True)
def reset_recorders():
    testing_fakes.InProcessBackend.instances = []


def structures_requested():
    return [
        task.structure
        for backend in testing_fakes.InProcessBackend.instances
        for task, _, _ in backend.requests
    ]


# Physics structures


def test_physics_structures_with_undeclared_elements_are_skipped(pytester):
    write_project(pytester, PHYSICS_TESTS, variant_info="organic_variant_info")

    found = outcomes(run(pytester))

    assert by_structure(found, "molecule") == {"PASSED"}
    assert by_structure(found, "slab") == {"SKIPPED"}
    assert by_structure(found, "bulk") == {"SKIPPED"}


def test_physics_structures_with_undeclared_periodicity_are_skipped(pytester):
    write_project(pytester, PHYSICS_TESTS, variant_info="isolated_variant_info")

    found = outcomes(run(pytester))

    assert by_structure(found, "molecule") == {"PASSED"}
    assert by_structure(found, "slab") == {"SKIPPED"}
    assert by_structure(found, "bulk") == {"SKIPPED"}


def test_skipped_physics_structure_gives_the_reason(pytester):
    write_project(pytester, PHYSICS_TESTS, variant_info="organic_variant_info")

    result = run(pytester)

    assert "Cu" in result.stdout.str()


def test_unsupported_physics_structures_are_never_sent(pytester):
    write_project(pytester, PHYSICS_TESTS, variant_info="organic_variant_info")

    run(pytester)

    sent = {n for s in structures_requested() for n in s.numbers}
    assert sent <= {1, 6, 8}


def test_declaring_no_support_runs_every_physics_structure(pytester):
    write_project(
        pytester, PHYSICS_TESTS, variant_info="no_support_declared_variant_info"
    )

    found = outcomes(run(pytester))

    for name in ("molecule", "slab", "bulk"):
        assert by_structure(found, name) == {"PASSED"}


# The runtime structure


def test_unsupported_runtime_structure_fails_with_guidance(pytester):
    write_project(pytester, RUNTIME_TESTS, variant_info="metals_variant_info")

    result = run(pytester)

    found = outcomes(result)
    property_tests = {
        param: outcome
        for (name, param), outcome in found.items()
        if name == "test_declared_property_is_returned"
    }
    assert property_tests
    assert set(property_tests.values()) == {"FAILED"}
    assert "runtime_structure" in result.stdout.str()


def test_unsupported_stress_structure_fails_with_guidance(pytester):
    # H2O is supported, the Si bulk used for stress is not.
    write_project(pytester, RUNTIME_TESTS, variant_info="organic_variant_info")

    result = run(pytester)

    found = outcomes(result)
    stress = {
        outcome
        for (name, param), outcome in found.items()
        if name == "test_declared_property_is_returned" and param.endswith("stress")
    }
    energy = {
        outcome
        for (name, param), outcome in found.items()
        if name == "test_declared_property_is_returned" and param.endswith("energy")
    }
    assert stress == {"FAILED"}
    assert energy == {"PASSED"}
    assert "runtime_structure" in result.stdout.str()
