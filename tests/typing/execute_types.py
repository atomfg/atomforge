"""Static checks of the user-facing types, run by ty (``just typecheck-host``).

This file is never executed: the functions only exist to be type-checked.
``assert_type`` fails the check when the inferred type differs.
"""

from typing_extensions import assert_type

from atomforge import (
    BFGS,
    AnalyzeSymmetry,
    AnalyzeSymmetryResult,
    AtomicDescriptor,
    AtomicDescriptorResult,
    BatchSinglePoint,
    BatchSinglePointResult,
    BFGSResult,
    DescribeModelResult,
    DescribeModelResultResult,
    LennardJones,
    Optimize,
    OptimizeResult,
    SinglePoint,
    SinglePointResult,
    StructureData,
    SubprocessBackend,
)
from atomforge.ase import AtomforgeCalculator


def execute_returns_the_task_result(
    backend: SubprocessBackend, structure: StructureData, model: LennardJones
) -> None:
    assert_type(
        backend.execute(SinglePoint(structure=structure), model),
        SinglePointResult,
    )
    assert_type(
        backend.execute(BatchSinglePoint(structures=(structure,)), model),
        BatchSinglePointResult,
    )
    assert_type(
        backend.execute(Optimize(structure=structure), model), OptimizeResult
    )
    assert_type(backend.execute(BFGS(structure=structure), model), BFGSResult)
    assert_type(
        backend.execute(AnalyzeSymmetry(structure=structure)),
        AnalyzeSymmetryResult,
    )
    assert_type(
        backend.execute(
            DescribeModelResult(structure=structure, properties=frozenset()),
            model,
        ),
        DescribeModelResultResult,
    )
    assert_type(
        backend.execute(AtomicDescriptor(structure=structure), model),
        AtomicDescriptorResult,
    )


def annotated_script_is_accepted(
    backend: SubprocessBackend, structure: StructureData, model: LennardJones
) -> float | None:
    result: SinglePointResult = backend.execute(SinglePoint(structure=structure), model)
    return result.energy


def calculator_keeps_the_single_point_result(calc: AtomforgeCalculator) -> None:
    assert_type(calc.last_result, SinglePointResult | None)
