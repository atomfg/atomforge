"""variant_info callables for the declared structure support tests. Kept
apart from testing_fakes so that the existing tests do not depend on the new
VariantInfo fields."""

from atomforge_core.model.metadata import VariantInfo


def organic_variant_info(spec) -> VariantInfo:
    """H, C and O only: the molecule and the default runtime structure (H2O)
    are supported, the Cu slab and the Si bulk are not."""
    return VariantInfo(elements=frozenset({"H", "C", "O"}))


def isolated_variant_info(spec) -> VariantInfo:
    """Any element, isolated structures only."""
    return VariantInfo(periodicity=frozenset({"isolated"}))


def metals_variant_info(spec) -> VariantInfo:
    """Cu only: the default runtime structure (H2O) is not supported."""
    return VariantInfo(elements=frozenset({"Cu"}))


def no_support_declared_variant_info(spec) -> VariantInfo:
    return VariantInfo()
