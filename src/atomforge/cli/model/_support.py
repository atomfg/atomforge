"""Text for a variant's declared structure support."""

from atomforge_core.elements import SYMBOLS
from atomforge_core.model.metadata import VariantInfo

# Longer element lists are shown as a count.
MAX_LISTED_ELEMENTS = 20


def _elements(elements: frozenset[str]) -> str:
    if len(elements) > MAX_LISTED_ELEMENTS:
        return f"{len(elements)} elements"
    return " ".join(sorted(elements, key=SYMBOLS.index))


def support_parts(info: VariantInfo) -> list[str]:
    """The declared support, one part per declaration; empty when nothing is
    declared."""
    parts = []
    if info.elements is not None:
        parts.append(_elements(info.elements))
    if info.periodicity is not None:
        parts.append("/".join(sorted(info.periodicity)))
    read = [
        name
        for name, reads in (("charge", info.reads_charge), ("spin", info.reads_spin))
        if reads
    ]
    if read:
        parts.append(f"reads {' and '.join(read)}")
    return parts


def support_text(info: VariantInfo) -> str:
    return "; ".join(support_parts(info))


def support_lines(info: VariantInfo) -> str:
    """For ``model info``: every declaration, with what an undeclared one
    means."""
    elements = _elements(info.elements) if info.elements is not None else "not declared"
    periodicity = (
        ", ".join(sorted(info.periodicity)) if info.periodicity is not None else "any"
    )
    return (
        f"- Elements: [blue]{elements}[/blue]\n"
        f"- Boundary conditions: [blue]{periodicity}[/blue]\n"
        f"- Reads charge: [blue]{'yes' if info.reads_charge else 'no'}[/blue]\n"
        f"- Reads spin: [blue]{'yes' if info.reads_spin else 'no'}[/blue]\n"
    )
