"""The user-facing import API: what ``atomforge`` exports at the top level.

See the engineering log entry "Design: a user-facing import API in
`atomforge`" (2026-12-10) for the inclusion rule.
"""

import importlib
import subprocess
import sys

import pytest

import atomforge
import atomforge.backend

# Exported name -> module that defines it.
CANONICAL = {
    # Backend
    "SubprocessBackend": "atomforge.backend.subprocess.backend",
    "AtomforgeSettings": "atomforge.settings.settings",
    # Inputs
    "StructureData": "atomforge_core.structure",
    "ExecutionResources": "atomforge_core.resources.resource_models",
    "LocalWeights": "atomforge_core.model.weights",
    # Outputs
    "ExecutionRecord": "atomforge_core.provenance",
    "ExecutionErrorRecord": "atomforge_core.provenance",
    "Provenance": "atomforge_core.provenance",
    # Tasks
    "SinglePoint": "atomforge_builtins.task.single_point.spec",
    "BatchSinglePoint": "atomforge_builtins.task.batch_single_point.spec",
    "Optimize": "atomforge_builtins.task.optimize.spec",
    "BFGS": "atomforge_builtins.task.bfgs.spec",
    "AnalyzeSymmetry": "atomforge_builtins.task.analyze_symmetry.spec",
    "DescribeModelResult": "atomforge_builtins.task.describe_model_result.spec",
    "AtomicDescriptor": "atomforge_builtins.task.atomic_descriptor.spec",
    # Task results
    "SinglePointResult": "atomforge_builtins.task.single_point.result",
    "BatchSinglePointResult": "atomforge_builtins.task.batch_single_point.result",
    "OptimizeResult": "atomforge_builtins.task.optimize.result",
    "BFGSResult": "atomforge_builtins.task.bfgs.result",
    "AnalyzeSymmetryResult": "atomforge_builtins.task.analyze_symmetry.result",
    "DescribeModelResultResult": (
        "atomforge_builtins.task.describe_model_result.result"
    ),
    "AtomicDescriptorResult": "atomforge_builtins.task.atomic_descriptor.result",
    # Task options
    "OptimizeConstraint": "atomforge_builtins.task.optimize.spec",
    "FixAtomsConstraint": "atomforge_builtins.task.optimize.spec",
    "FixCartesianConstraint": "atomforge_builtins.task.optimize.spec",
    # Built-in model
    "LennardJones": "atomforge_builtins.model.ase_lj.spec",
}


def test_all_is_exactly_the_agreed_surface():
    assert sorted(atomforge.__all__) == sorted(CANONICAL)


@pytest.mark.parametrize("name", sorted(CANONICAL))
def test_export_is_the_canonical_object(name):
    module = importlib.import_module(CANONICAL[name])
    assert getattr(atomforge, name) is getattr(module, name)


def test_backend_package_exports_subprocess_backend():
    assert atomforge.backend.SubprocessBackend is atomforge.SubprocessBackend


def test_atomic_descriptor_package_exports_its_result():
    from atomforge_builtins.task import atomic_descriptor

    assert "AtomicDescriptorResult" in atomic_descriptor.__all__


def test_import_atomforge_stays_light():
    unwanted = ["ase", "atomforge.ase", "torch", "tensorflow", "atomforge.cli"]
    code = (
        f"import sys, atomforge; print([m for m in {unwanted!r} if m in sys.modules])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"
