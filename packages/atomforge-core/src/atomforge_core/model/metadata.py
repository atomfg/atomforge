from dataclasses import dataclass, field
from typing import Any, Mapping, Literal, get_args


@dataclass(frozen=True)
class Reference:
    label: str
    url: str
    kind: Literal["repo", "paper", "docs", "homepage"]


@dataclass(frozen=True)
class ModelMetadata:
    id: str
    name: str
    method_family: Literal["empirical", "mlip", "dft"]
    implementation: str | None = None
    references: tuple[Reference, ...] = ()
    tags: frozenset[str] = frozenset()
    extras: Mapping[str, Any] = field(default_factory=dict)
    description: str | None = None


Periodicity = Literal["isolated", "periodic", "mixed"]
PERIODICITIES: frozenset[str] = frozenset(get_args(Periodicity))


@dataclass(frozen=True)
class VariantInfo:
    """Declared facts about one variant of a model kind, from the manifest's
    optional ``variant_info`` callable (``spec -> VariantInfo``). Every field
    is optional.

    The structure support fields (``elements``, ``periodicity``,
    ``reads_charge``, ``reads_spin``) are enforced: the worker checks every
    structure against them before ``compute()``
    (``atomforge_core.structure_support``). The other fields are descriptive.
    """

    description: str | None = None
    # Datasets the parameters were trained on, e.g. ("OMat24", "sAlex").
    training_data: tuple[str, ...] = ()
    # Reference method of the training labels, e.g. "PBE", "r2SCAN".
    level_of_theory: str | None = None
    # Name or URL of the checkpoint, with its revision where there is one.
    checkpoint: str | None = None
    # Number of trained parameters.
    parameters: int | None = None
    # Chemical symbols the parameters cover; None = not declared, unchecked.
    elements: frozenset[str] | None = None
    # Boundary conditions the variant accepts: "isolated" (no periodic
    # direction), "periodic" (all three), "mixed" (some); None = any.
    periodicity: frozenset[Periodicity] | None = None
    # Whether the variant reads StructureData.charge / .spin_multiplicity.
    # A variant that does not read one rejects a non-neutral value; for one
    # that does, None means a neutral singlet (charge 0, multiplicity 1).
    reads_charge: bool = False
    reads_spin: bool = False

    def __post_init__(self) -> None:
        from atomforge_core.elements import KNOWN_SYMBOLS

        if self.elements is not None:
            unknown = sorted(set(self.elements) - KNOWN_SYMBOLS)
            if unknown:
                raise ValueError(f"unknown element symbols {unknown}")
        if self.periodicity is not None:
            unknown = sorted(set(self.periodicity) - PERIODICITIES)
            if unknown:
                raise ValueError(
                    f"unknown periodicity {unknown}; expected some of "
                    f"{sorted(PERIODICITIES)}"
                )
