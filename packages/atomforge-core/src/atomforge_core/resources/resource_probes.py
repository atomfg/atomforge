from pydantic import BaseModel, ConfigDict, Field
from typing import Callable, Literal

from atomforge_core.model.spec import ModelSpecT

Accelerator = Literal["cpu", "cuda", "rocm", "mps"]


def _cpu_only() -> frozenset[Accelerator]:
    return frozenset({"cpu"})


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    available_accelerators: frozenset[Accelerator] = Field(default_factory=_cpu_only)
    reasons: dict[Accelerator, str] = Field(default_factory=dict)


ResourceProbe = Callable[[ModelSpecT], ProbeResult]
