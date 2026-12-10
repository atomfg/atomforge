"""atomforge: run atomistic models in isolated environments.

Everything a user script needs is importable from here; models come from
their plugins (``from atomforge_mace import MACE``) and the ASE integration
from ``atomforge.ase``.
"""

from atomforge.backend.subprocess.backend import SubprocessBackend
from atomforge.settings.settings import AtomforgeSettings
from atomforge_builtins.model.ase_lj import LennardJones
from atomforge_builtins.task.analyze_symmetry import (
    AnalyzeSymmetry,
    AnalyzeSymmetryResult,
)
from atomforge_builtins.task.atomic_descriptor import (
    AtomicDescriptor,
    AtomicDescriptorResult,
)
from atomforge_builtins.task.batch_single_point import (
    BatchSinglePoint,
    BatchSinglePointResult,
)
from atomforge_builtins.task.bfgs import BFGS, BFGSResult
from atomforge_builtins.task.describe_model_result import (
    DescribeModelResult,
    DescribeModelResultResult,
)
from atomforge_builtins.task.optimize import (
    FixAtomsConstraint,
    FixCartesianConstraint,
    Optimize,
    OptimizeConstraint,
    OptimizeResult,
)
from atomforge_builtins.task.single_point import SinglePoint, SinglePointResult
from atomforge_core.model.weights import LocalWeights
from atomforge_core.provenance import (
    ExecutionErrorRecord,
    ExecutionRecord,
    Provenance,
)
from atomforge_core.resources.resource_models import ExecutionResources
from atomforge_core.structure import StructureData

__all__ = [
    # Backend
    "SubprocessBackend",
    "AtomforgeSettings",
    # Inputs
    "StructureData",
    "ExecutionResources",
    "LocalWeights",
    # Outputs
    "ExecutionRecord",
    "ExecutionErrorRecord",
    "Provenance",
    # Tasks
    "SinglePoint",
    "BatchSinglePoint",
    "Optimize",
    "BFGS",
    "AnalyzeSymmetry",
    "DescribeModelResult",
    "AtomicDescriptor",
    # Task results
    "SinglePointResult",
    "BatchSinglePointResult",
    "OptimizeResult",
    "BFGSResult",
    "AnalyzeSymmetryResult",
    "DescribeModelResultResult",
    "AtomicDescriptorResult",
    # Task options
    "OptimizeConstraint",
    "FixAtomsConstraint",
    "FixCartesianConstraint",
    # Built-in model
    "LennardJones",
]
