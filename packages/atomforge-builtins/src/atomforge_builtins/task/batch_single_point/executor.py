from typing import TypeVar

from atomforge_core.property import Property
from atomforge_core.task.executability import CompatibilityCheck
from atomforge_core.task.executor import (
    TaskExecutionContext,
    TaskExecutor,
    require_model_executor,
)

from atomforge_builtins.task.batch_single_point.result import BatchSinglePointResult
from atomforge_builtins.task.batch_single_point.spec import BatchSinglePoint

T = TypeVar("T")


def _computed(value: T | None, prop: Property) -> T:
    if value is None:
        raise ValueError(f"The model did not compute the requested {prop.value}.")
    return value


class BatchSinglePointExecutor(TaskExecutor[BatchSinglePoint, BatchSinglePointResult]):
    @classmethod
    def check_compatibility(
        cls, spec: BatchSinglePoint, context: TaskExecutionContext
    ) -> CompatibilityCheck:
        return CompatibilityCheck(ok=True)

    def execute(
        self, spec: BatchSinglePoint, context: TaskExecutionContext
    ) -> BatchSinglePointResult:
        model_executor = require_model_executor(context, task_kind=spec.kind)
        structures = spec.structures
        properties = spec.properties
        results = []
        for structure in structures:
            model_result = model_executor.compute(structure, properties)
            results.append(model_result)

        energies = None
        if Property.ENERGY in properties:
            energies = [_computed(result.energy, Property.ENERGY) for result in results]

        forces = None
        if Property.FORCES in properties:
            forces = [_computed(result.forces, Property.FORCES) for result in results]

        return BatchSinglePointResult(
            energy=energies,
            forces=forces,
        )
