from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
import tomllib

import pytest
from pydantic import ValidationError

from atomforge_core.env.env import EnvironmentSpec
from atomforge_core.env.factory import EnvironmentFactory
from atomforge_core.model.declarations import (
    check_resource_capabilities,
    check_supported_properties,
    is_per_variant,
)
from atomforge_core.model.executor import ModelExecutor
from atomforge_core.model.metadata import ModelMetadata, VariantInfo
from atomforge_core.model.spec import ModelSpec
from atomforge_core.model.weights import LocalWeights
from atomforge_core.property import Property
from atomforge_core.registry.model_manifest import ModelManifest
from atomforge_core.resources.resource_caps import ResourceCapabilities
from atomforge_core.resources.resource_models import ExecutionResources
from atomforge_core.structure import StructureData
from atomforge_core.structure_support import (
    UnsupportedStructureError,
    check_structure_support,
)
from atomforge_core.task.executor import TaskExecutor
from atomforge_runtime.registry.model.model_helpers import (
    ManifestToRegistrationConverter,
)
from atomforge_runtime.registry.model.model_registry import ModelRegistry

from atomforge_testing import physics
from atomforge_testing.physics import ModelPhysics, ReferenceTolerances, Tolerances
from atomforge_testing.variants import with_variant  # noqa: F401 - re-exported
from atomforge_testing.capabilities import (  # noqa: F401 - re-exported
    PROPERTY_CHECKS,
    assert_energies_result,
    assert_energy_result,
    assert_forces_result,
    assert_magmoms_result,
    assert_stress_result,
)


def default_runtime_structure() -> StructureData:
    from atomforge_testing.structures import small_molecule

    return small_molecule()


def default_runtime_exec_resources() -> ExecutionResources:
    return ExecutionResources(accelerator="cpu", precision="f32")


def default_model_spec_factory(model_cls: type[ModelSpec]) -> ModelSpec:
    return model_cls()


def normalize_distribution_name(name: str) -> str:
    return name.replace("_", "-").lower()


PHYSICS_STRUCTURE_NAMES = ("molecule", "slab", "bulk")


@dataclass(frozen=True)
class ModelManifestCase:
    manifest: ModelManifest
    entry_point_name: str
    entry_point_package: str
    pyproject_path: Path
    expected_entry_point_target: str
    model_spec_factory: Callable[[type[ModelSpec]], ModelSpec] = (
        default_model_spec_factory
    )
    runtime_structure: StructureData | None = None
    runtime_exec_resources: ExecutionResources | None = None
    runtime_skip_reason: str | None = None
    # Per-precision ("f32", "f64") replacements for the physics checks'
    # default tolerances (atomforge_testing.physics.DEFAULT_TOLERANCES).
    tolerances: Mapping[str, Tolerances] | None = None
    # Physical properties the model has; the physics checks that rely on a
    # property it declares absent are skipped.
    physics: ModelPhysics = ModelPhysics()
    # Structures for the physics checks, by name ("molecule", "slab", "bulk").
    # None uses atomforge_testing.structures.reference_structures(); a mapping
    # replaces them, and the checks of a structure it leaves out are skipped.
    physics_structures: Mapping[str, StructureData] | None = None
    # Replacement for the reference comparison's tolerances
    # (atomforge_testing.physics.REFERENCE_TOLERANCES).
    reference_tolerances: ReferenceTolerances | None = None
    # The variants (by variant name) the runtime contracts run, with the
    # settings of the case's spec. None runs the case's spec only, or every
    # generated variant under --atomforge-all-variants.
    variants: tuple[str, ...] | None = None
    # For a spec that declares ``weights``: writes the given variant's own
    # parameters under ``directory`` and returns them as LocalWeights.
    local_weights_factory: Callable[[ModelSpec, Path], LocalWeights] | None = None

    def __post_init__(self) -> None:
        if self.physics_structures is not None:
            unknown = set(self.physics_structures) - set(PHYSICS_STRUCTURE_NAMES)
            if unknown:
                raise ValueError(
                    f"unknown physics structure names {sorted(unknown)}; "
                    f"expected some of {list(PHYSICS_STRUCTURE_NAMES)}"
                )


def build_model_spec(case: ModelManifestCase, registration) -> ModelSpec:
    model_spec = case.model_spec_factory(registration.model_spec)
    assert isinstance(model_spec, registration.model_spec)
    return model_spec


class _ManifestCaseContract:
    """Helpers shared by every contract. Subclasses set ``manifest_case``."""

    manifest_case: ModelManifestCase
    # The variant this test runs (set by the atomforge_variant fixture); None
    # is the case's own spec.
    _variant_name: str | None = None

    @pytest.fixture(autouse=True)
    def _atomforge_select_variant(self, atomforge_variant):
        self._variant_name = atomforge_variant

    @property
    def case(self) -> ModelManifestCase:
        try:
            return self.manifest_case
        except AttributeError as exc:
            raise AssertionError(
                f"{type(self).__name__} must define manifest_case"
            ) from exc

    def _convert_manifest(self):
        converter = ManifestToRegistrationConverter()
        return converter(
            self.case.manifest,
            entry_point_name=self.case.entry_point_name,
            entry_point_package=self.case.entry_point_package,
        )

    def _build_model_spec(self, environment_profile: str | None = None) -> ModelSpec:
        """The case's representative spec, optionally with another
        environment profile."""
        registration, _ = self._convert_manifest()
        model_spec = build_model_spec(self.case, registration)
        if self._variant_name is not None:
            model_spec = with_variant(model_spec, self._variant_name)
        if environment_profile is None:
            return model_spec
        payload = model_spec.model_dump()
        payload["environment_profile"] = environment_profile
        return type(model_spec).model_validate(payload)

    def _build_environment_spec(
        self, environment_profile: str | None = None
    ) -> EnvironmentSpec:
        model_spec = self._build_model_spec(environment_profile)
        return self._environment_factory()(model_spec)

    def _environment_factory(self) -> EnvironmentFactory:
        registration, _ = self._convert_manifest()
        return registration.load_environment_factory()


class ModelManifestContract(_ManifestCaseContract):
    def test_manifest_is_model_manifest(self):
        assert isinstance(self.case.manifest, ModelManifest)

    def test_pyproject_entry_point_targets_manifest(self):
        pyproject = tomllib.loads(self.case.pyproject_path.read_text())
        model_entry_points = (
            pyproject.get("project", {})
            .get("entry-points", {})
            .get("atomforge.model", {})
        )

        assert self.case.entry_point_name in model_entry_points
        assert (
            model_entry_points[self.case.entry_point_name]
            == self.case.expected_entry_point_target
        )

    def test_manifest_converts_to_model_registration(self):
        _, kind = self._convert_manifest()

        assert kind == self.case.manifest.kind

    def test_registration_validate_strict_loads_manifest_paths(self):
        registration, _ = self._convert_manifest()

        registration.validate_strict()


class ModelManifestSymbolContract(_ManifestCaseContract):
    def test_model_spec_symbol_is_model_spec_subclass(self):
        model_spec = self.case.manifest.model_spec.load_symbol()

        assert isinstance(model_spec, type)
        assert issubclass(model_spec, ModelSpec)

    def test_executor_symbol_is_model_executor_subclass(self):
        executor_cls = self.case.manifest.executor_cls.load_symbol()

        assert isinstance(executor_cls, type)
        assert issubclass(executor_cls, ModelExecutor)

    def _per_variant(self, path, check) -> None:
        """A value is checked; a function of the spec is checked on the case's
        spec and on every generated variant, and must give the same result
        when called again."""
        declaration = path.load_symbol()
        try:
            if not is_per_variant(declaration):
                check(declaration)
                return
            spec_cls = self.case.manifest.model_spec.load_symbol()
            specs = [self.case.model_spec_factory(spec_cls), *spec_cls.variants()]
            for spec in specs:
                value = check(declaration(spec))
                assert check(declaration(spec)) == value, (
                    f"{path} gave different results for {spec.variant_id}"
                )
        except TypeError as exc:
            raise AssertionError(f"{path}: {exc}") from exc

    def test_supported_properties_symbol_is_property_set(self):
        self._per_variant(
            self.case.manifest.supported_properties, check_supported_properties
        )

    def test_environment_factory_symbol_is_environment_factory_subclass(self):
        environment_factory_cls = (
            self.case.manifest.environment_factory_cls.load_symbol()
        )

        assert isinstance(environment_factory_cls, type)
        assert issubclass(environment_factory_cls, EnvironmentFactory)

    def test_metadata_symbol_is_model_metadata(self):
        metadata = self.case.manifest.metadata.load_symbol()

        assert isinstance(metadata, ModelMetadata)

    def test_resource_capabilities_symbol_is_resource_capabilities(self):
        self._per_variant(
            self.case.manifest.resource_capabilities, check_resource_capabilities
        )

    def test_optional_probe_symbol_is_callable_when_present(self):
        probe_path = self.case.manifest.probe
        if probe_path is None:
            pytest.skip("manifest does not declare a resource probe")

        probe = probe_path.load_symbol()

        assert callable(probe)
        assert not isinstance(probe, type)

    def test_task_override_symbols_are_task_executor_subclasses(self):
        if not self.case.manifest.task_overrides:
            pytest.skip("manifest does not declare task override executors")

        for task_kind, executor_path in self.case.manifest.task_overrides.items():
            executor_cls = executor_path.load_symbol()
            assert isinstance(executor_cls, type), task_kind
            assert issubclass(executor_cls, TaskExecutor), task_kind


class ModelEnvironmentContract(_ManifestCaseContract):
    """Environment factory checks, run once per environment profile that the
    model spec allows."""

    def test_environment_factory_builds_model_environment(
        self, atomforge_environment_profile
    ):
        env_spec = self._build_environment_spec(atomforge_environment_profile)

        assert isinstance(env_spec, EnvironmentSpec)

    def test_environment_factory_is_deterministic_for_model_spec(
        self, atomforge_environment_profile
    ):
        first = self._build_environment_spec(atomforge_environment_profile)
        second = self._build_environment_spec(atomforge_environment_profile)

        assert second == first

    def test_environment_provider_requirements_include_entry_point_package(
        self, atomforge_environment_profile
    ):
        env_spec = self._build_environment_spec(atomforge_environment_profile)
        expected = normalize_distribution_name(self.case.entry_point_package)
        provider_requirements = {
            normalize_distribution_name(requirement)
            for requirement in env_spec.provider_requirements
        }

        assert expected in provider_requirements

    def test_environment_requirements_are_declared_in_dependency_summary(
        self, atomforge_environment_profile
    ):
        env_spec = self._build_environment_spec(atomforge_environment_profile)
        factory = self._environment_factory()
        declared = factory.dependency_summary.declared_requirements()

        assert frozenset(env_spec.requirements).issubset(declared)

    def test_environment_python_matches_dependency_summary(
        self, atomforge_environment_profile
    ):
        env_spec = self._build_environment_spec(atomforge_environment_profile)
        factory = self._environment_factory()
        expected_python = factory.dependency_summary.python

        if expected_python is not None:
            assert env_spec.python == expected_python

    def test_environment_channels_include_dependency_summary_channels(
        self, atomforge_environment_profile
    ):
        env_spec = self._build_environment_spec(atomforge_environment_profile)
        factory = self._environment_factory()
        expected_channels = set(factory.dependency_summary.channels)

        assert expected_channels.issubset(set(env_spec.channels))


def default_environment_provider(tmp_path):
    from atomforge.env.uv import UVEnvironmentProvider
    from atomforge.settings.settings import AtomforgeSettings

    settings = AtomforgeSettings()
    if settings.env_provider_kind == "uv":
        return UVEnvironmentProvider(search_path=(tmp_path,), install_path=tmp_path)

    raise AssertionError(
        f"Unsupported environment provider: {settings.env_provider_kind}"
    )


def format_environment_resolution_failure(result) -> str:
    command = " ".join(result.command or ())
    return "\n".join(
        [
            "Environment resolution failed.",
            f"provider: {result.provider}",
            f"command: {command}",
            f"project_path: {result.project_path}",
            f"message: {result.message}",
            "stdout:",
            result.stdout,
            "stderr:",
            result.stderr,
        ]
    )


class ModelEnvironmentResolutionContract(_ManifestCaseContract):
    @pytest.mark.atomforge_environment
    def test_environment_resolves_with_default_provider(
        self, tmp_path, atomforge_environment_profile
    ):
        provider = default_environment_provider(tmp_path)
        env_spec = self._build_environment_spec(atomforge_environment_profile)

        result = provider.resolve_environment(env_spec)

        assert result.success, format_environment_resolution_failure(result)


class ModelSpecContract(_ManifestCaseContract):
    def test_model_spec_factory_returns_registered_model_spec(self):
        registration, _ = self._convert_manifest()
        model_spec = build_model_spec(self.case, registration)

        assert isinstance(model_spec, registration.model_spec)

    def test_model_spec_kind_matches_manifest_kind(self):
        model_spec = self._build_model_spec()

        assert model_spec.kind == self.case.manifest.kind

    def test_model_spec_round_trips_through_model_dump(self):
        registration, _ = self._convert_manifest()
        model_spec = build_model_spec(self.case, registration)

        restored = registration.model_spec.model_validate(model_spec.model_dump())

        assert restored.model_dump() == model_spec.model_dump()

    def test_model_spec_round_trips_through_json(self):
        model_spec = self._build_model_spec()
        spec_cls = type(model_spec)

        try:
            restored = spec_cls.model_validate_json(model_spec.model_dump_json())
        except ValidationError as exc:
            raise AssertionError(
                f"{spec_cls.__name__} does not survive a JSON round trip, which "
                f"is how specs reach the worker:\n{exc}"
            ) from exc

        assert restored == model_spec

    def test_model_spec_defaults_to_tested_environment_profile(self):
        model_spec = self._build_model_spec()

        assert model_spec.environment_profile == "tested"
        assert model_spec.model_dump()["environment_profile"] == "tested"
        assert "environment_profile" not in model_spec.scientific_payload()

    def test_model_spec_rejects_unknown_environment_profile(self):
        registration, _ = self._convert_manifest()
        model_spec = build_model_spec(self.case, registration)
        payload = model_spec.model_dump()
        payload["environment_profile"] = "unsupported"

        with pytest.raises(ValidationError):
            registration.model_spec.model_validate(payload)

    def _spec_class(self) -> type[ModelSpec]:
        registration, _ = self._convert_manifest()
        return registration.model_spec

    def test_model_spec_generates_variants(self):
        variants = self._spec_class().variants()

        assert variants, (
            f"{self._spec_class().__name__}.variants() is empty: no combination "
            "of its variant fields validates with default settings"
        )

    def test_variant_names_are_unique(self):
        names = [v.variant_name for v in self._spec_class().variants()]
        duplicates = sorted({name for name in names if names.count(name) > 1})

        assert not duplicates, (
            f"variants share the names {duplicates}: variant_name must tell "
            "every generated variant apart"
        )

    def test_variants_round_trip_through_json(self):
        spec_cls = self._spec_class()
        for variant in spec_cls.variants():
            restored = spec_cls.model_validate_json(variant.model_dump_json())
            assert restored == variant, (
                f"variant {variant.variant_id} changes in a JSON round trip: "
                f"{variant!r} became {restored!r}"
            )

    def test_model_spec_is_a_generated_variant(self):
        model_spec = self._build_model_spec()
        names = [v.variant_name for v in type(model_spec).variants()]

        assert model_spec.variant_name in names, (
            f"the case's spec is variant '{model_spec.variant_name}', which is "
            f"not among the generated variants {names}. Its variant fields are "
            "probably not in canonical form: a mode='before' validator must set "
            "a variant field that has no effect to None, for defaults too"
        )

    def test_variant_info_covers_every_variant(self):
        registration, _ = self._convert_manifest()
        variant_info = registration.load_variant_info()
        if variant_info is None:
            return
        for variant in registration.model_spec.variants():
            try:
                info = variant_info(variant)
            except Exception as exc:  # noqa: BLE001 - reported as the failure
                raise AssertionError(
                    f"variant_info raised for {variant.variant_id}: {exc!r}"
                ) from exc
            assert isinstance(info, VariantInfo), (
                f"variant_info returned {info!r} for {variant.variant_id}, "
                "not a VariantInfo"
            )

    def test_variant_info_checkpoints_are_unique(self):
        registration, _ = self._convert_manifest()
        variant_info = registration.load_variant_info()
        if variant_info is None:
            return
        # Variants may share a file when they are fit to different reference
        # data, as the heads of a multihead model are; otherwise a shared
        # checkpoint means a variant field that has no effect.
        by_model: dict[tuple, list[str]] = {}
        for variant in registration.model_spec.variants():
            info = variant_info(variant)
            if info.checkpoint is not None:
                key = (info.checkpoint, info.training_data, info.level_of_theory)
                by_model.setdefault(key, []).append(variant.variant_id)
        shared = {key[0]: ids for key, ids in by_model.items() if len(ids) > 1}

        assert not shared, (
            f"variants share checkpoints {shared} with the same training data "
            "and level of theory: each generated variant should be one trained "
            "model. A variant field with no effect for some values should be "
            "set to None by a mode='before' validator"
        )


class ModelRegistryContract(_ManifestCaseContract):
    def _discovered_registration(self):
        registry = ModelRegistry.default()
        return registry.get(self.case.manifest.kind)

    def test_model_is_discoverable_by_default_registry(self):
        registration = self._discovered_registration()

        assert registration is not None

    def test_discovered_registration_kind_matches_manifest(self):
        registration = self._discovered_registration()

        assert registration.kind == self.case.manifest.kind

    def test_discovered_registration_source_includes_entry_point_package(self):
        registration = self._discovered_registration()
        expected = normalize_distribution_name(self.case.entry_point_package)
        sources = {
            normalize_distribution_name(source) for source in registration.source
        }

        assert expected in sources

    def test_discovered_registration_model_spec_matches_manifest_path(self):
        registration = self._discovered_registration()

        assert registration.model_spec is self.case.manifest.model_spec.load_symbol()


class _RuntimeContract(_ManifestCaseContract):
    """Helpers for contracts that execute the model through the backend.

    Runtime tests are marked on the methods, not the class: pytest collects
    class marks through the MRO, so a class mark would gate every test of a
    bundle that inherits the contract.
    """

    def _supported_properties(self) -> frozenset[Property]:
        """What the spec this test runs declares."""
        registration, _ = self._convert_manifest()
        return registration.load_supported_properties(self._build_model_spec())

    def _resource_capabilities(self) -> ResourceCapabilities:
        """The resources the spec this test runs declares."""
        registration, _ = self._convert_manifest()
        return registration.load_resource_capabilities(self._build_model_spec())

    def _who(self) -> str:
        """The kind, or the variant when the case runs several."""
        if self._variant_name is None:
            return self.case.manifest.kind
        return self._build_model_spec().variant_id

    def _require(self, *properties: Property) -> None:
        missing = [p.value for p in properties if p not in self._supported_properties()]
        if missing:
            pytest.skip(f"{self._who()} does not declare {', '.join(missing)}")

    def _require_resources(self, resources: ExecutionResources) -> None:
        """Skip a declared pair (a parameter from the union over the case's
        variants) that the running variant does not declare."""
        capabilities = self._resource_capabilities()
        accelerator = (
            None if resources.accelerator == "default" else resources.accelerator
        )
        precision = None if resources.precision == "default" else resources.precision
        if (accelerator, precision) not in capabilities.pairs():
            pytest.skip(
                f"{self._who()} does not declare {resources.accelerator}-"
                f"{resources.precision}"
            )

    def _variant_info(self) -> VariantInfo:
        """The declared facts of the spec this test runs; an empty
        VariantInfo when the manifest has none."""
        registration, _ = self._convert_manifest()
        variant_info = registration.load_variant_info()
        if variant_info is None:
            return VariantInfo()
        return variant_info(self._build_model_spec())

    def _unsupported(self, structure: StructureData) -> str | None:
        """Why the variant's declared support excludes ``structure``, or None
        when it is supported."""
        try:
            check_structure_support(self._variant_info(), structure)
        except UnsupportedStructureError as exc:
            return str(exc)
        return None

    def _require_supported_runtime_structure(
        self, structure: StructureData, what: str
    ) -> StructureData:
        reason = self._unsupported(structure)
        if reason is not None:
            pytest.fail(
                f"{self._who()} does not support the {what}: {reason} Set "
                "runtime_structure in the ModelManifestCase to a structure "
                "the variant supports (a periodic one if it declares stress)."
            )
        return structure

    def _runtime_structure(self) -> StructureData:
        if self.case.runtime_structure is not None:
            structure = self.case.runtime_structure
        else:
            structure = default_runtime_structure()
        return self._require_supported_runtime_structure(structure, "runtime structure")

    def _structure_for(self, prop: Property) -> StructureData:
        structure = self._runtime_structure()
        if prop is Property.STRESS and not any(structure.pbc):
            from atomforge_testing.structures import periodic_bulk

            return self._require_supported_runtime_structure(
                periodic_bulk(), "periodic bulk structure used for stress"
            )
        return structure

    def _physics_structure(self, name: str) -> StructureData:
        if self.case.physics_structures is None:
            from atomforge_testing.structures import reference_structures

            structures = reference_structures()
        else:
            structures = self.case.physics_structures
        if name not in structures:
            pytest.skip(f"the case has no {name} physics structure")
        structure = structures[name]
        reason = self._unsupported(structure)
        if reason is not None:
            pytest.skip(f"{self._who()} does not support the {name}: {reason}")
        return structure

    def _runtime_exec_resources(self) -> ExecutionResources:
        if self.case.runtime_exec_resources is not None:
            return self.case.runtime_exec_resources
        return default_runtime_exec_resources()

    def _execute_single_point(
        self,
        backend,
        properties: frozenset[Property],
        structure: StructureData,
        resources: ExecutionResources,
        environment_profile: str | None = None,
    ):
        if self.case.runtime_skip_reason is not None:
            pytest.skip(self.case.runtime_skip_reason)

        from atomforge_builtins.task.single_point import SinglePoint

        task = SinglePoint(structure=structure, properties=properties)
        model = self._build_model_spec(environment_profile)
        return backend.execute(task, model=model, exec_resources=resources)


class ModelSinglePointRuntimeContract(_RuntimeContract):
    """Runs the model through the backend: every declared property, and every
    declared resource combination with strict resources."""

    @pytest.mark.atomforge_runtime
    def test_declared_property_is_returned(
        self,
        atomforge_backend,
        atomforge_environment_profile,
        atomforge_declared_property,
    ):
        prop = atomforge_declared_property
        self._require(prop)
        structure = self._structure_for(prop)

        result = self._execute_single_point(
            atomforge_backend,
            frozenset({prop}),
            structure,
            self._runtime_exec_resources(),
            atomforge_environment_profile,
        )

        PROPERTY_CHECKS[prop](result, structure)

    @pytest.mark.atomforge_runtime
    def test_declared_resources_execute_strictly(
        self,
        atomforge_backend,
        atomforge_environment_profile,
        atomforge_declared_resources,
    ):
        self._require_resources(atomforge_declared_resources)
        supported = self._supported_properties()
        if Property.ENERGY in supported:
            prop = Property.ENERGY
        else:
            prop = next(p for p in Property if p in supported)
        structure = self._structure_for(prop)

        result = self._execute_single_point(
            atomforge_backend,
            frozenset({prop}),
            structure,
            atomforge_declared_resources,
            atomforge_environment_profile,
        )

        PROPERTY_CHECKS[prop](result, structure)


@dataclass(frozen=True)
class ResultDescription:
    """The describe_model_result task's description of one request: which
    properties were requested, on how many atoms, the ``fields`` (property
    name to description), and the fields that a compute on a later structure
    changed."""

    properties: frozenset[Property]
    n_atoms: int
    fields: dict
    changed_by_later_compute: list[str]


# How far the later structure moves the first atom (along x, in Å).
LATER_DISPLACEMENT = 0.1


def _moved(structure: StructureData) -> StructureData:
    """The same atoms, cell and periodicity, with the first atom moved."""
    positions = [list(position) for position in structure.positions]
    positions[0][0] += LATER_DISPLACEMENT
    return structure.model_copy(update={"positions": positions})


def _array_of(field: dict) -> tuple:
    return (field["type"], field.get("dtype"), field.get("shape"))


def _float64_array(*shape: int) -> tuple:
    return ("numpy.ndarray", "float64", list(shape))


class ModelResultTypesContract(_RuntimeContract):
    """Checks the types and shapes of the raw ``ModelResult`` that ``compute``
    returns, before any task result coerces it. Runs the describe_model_result
    task for each declared property on its own and for all of them together
    (the ``atomforge_result_request`` parameter), and asserts one thing per
    test.

    ``energy`` must be a ``float`` (``np.float64`` qualifies, ``np.float32``
    does not); the other properties float64 arrays of their declared shapes.
    A result must not change when the model computes again: each request
    computes a second time on a moved copy of the structure."""

    @pytest.fixture
    def result_description(
        self,
        atomforge_backend,
        atomforge_environment_profile,
        atomforge_result_request,
        atomforge_result_descriptions,
    ) -> ResultDescription:
        if self.case.runtime_skip_reason is not None:
            pytest.skip(self.case.runtime_skip_reason)
        properties = atomforge_result_request
        declared = self._supported_properties()
        if len(properties) == 1:
            self._require(*properties)
        else:
            # "all": everything this variant declares.
            properties = frozenset(properties & declared)
        key = (
            id(atomforge_backend),
            id(self.case),
            self._variant_name,
            atomforge_environment_profile,
            properties,
        )
        if key not in atomforge_result_descriptions:
            atomforge_result_descriptions[key] = self._describe(
                atomforge_backend, atomforge_environment_profile, properties
            )
        return atomforge_result_descriptions[key]

    def _describe(self, backend, profile, properties) -> ResultDescription:
        from atomforge_builtins.task.describe_model_result import (
            DescribeModelResult,
        )

        if Property.STRESS in properties:
            structure = self._structure_for(Property.STRESS)
        else:
            structure = self._runtime_structure()
        result = backend.execute(
            DescribeModelResult(
                structure=structure,
                properties=properties,
                later_structure=_moved(structure),
            ),
            model=self._build_model_spec(profile),
            exec_resources=self._runtime_exec_resources(),
        )
        return ResultDescription(
            properties=properties,
            n_atoms=len(structure.numbers),
            fields=result.fields,
            changed_by_later_compute=result.changed_by_later_compute,
        )

    def _field(self, description: ResultDescription, prop: Property) -> dict:
        if prop not in description.properties:
            pytest.skip(f"{prop.value} is not requested")
        if prop.value not in description.fields:
            pytest.skip(
                f"{prop.value} was not returned; "
                "see test_requested_properties_are_described"
            )
        return description.fields[prop.value]

    @pytest.mark.atomforge_runtime
    def test_requested_properties_are_described(self, result_description):
        missing = sorted(
            prop.value
            for prop in result_description.properties
            if prop.value not in result_description.fields
        )
        assert not missing, f"requested but returned as None: {missing}"

    @pytest.mark.atomforge_runtime
    def test_energy_is_a_float(self, result_description):
        field = self._field(result_description, Property.ENERGY)
        assert field["is_float"], f"energy must be a float, got {field}"

    @pytest.mark.atomforge_runtime
    def test_energy_is_finite(self, result_description):
        field = self._field(result_description, Property.ENERGY)
        assert field["finite"] is True, f"energy is not finite: {field}"

    @pytest.mark.atomforge_runtime
    def test_forces_are_a_float64_array_of_shape_n_by_3(self, result_description):
        field = self._field(result_description, Property.FORCES)
        expected = _float64_array(result_description.n_atoms, 3)
        assert _array_of(field) == expected, (
            f"forces must be a float64 array of shape {expected[2]}, got {field}"
        )

    @pytest.mark.atomforge_runtime
    def test_forces_are_finite(self, result_description):
        field = self._field(result_description, Property.FORCES)
        assert field["finite"] is True, f"forces are not finite: {field}"

    @pytest.mark.atomforge_runtime
    def test_stress_is_a_float64_array_of_shape_3_by_3(self, result_description):
        field = self._field(result_description, Property.STRESS)
        assert _array_of(field) == _float64_array(3, 3), (
            f"stress must be a float64 array of shape [3, 3], got {field}"
        )

    @pytest.mark.atomforge_runtime
    def test_stress_is_finite(self, result_description):
        field = self._field(result_description, Property.STRESS)
        assert field["finite"] is True, f"stress is not finite: {field}"

    @pytest.mark.atomforge_runtime
    def test_energies_are_a_float64_array_of_shape_n(self, result_description):
        field = self._field(result_description, Property.ENERGIES)
        expected = _float64_array(result_description.n_atoms)
        assert _array_of(field) == expected, (
            f"energies must be a float64 array of shape {expected[2]}, got {field}"
        )

    @pytest.mark.atomforge_runtime
    def test_energies_are_finite(self, result_description):
        field = self._field(result_description, Property.ENERGIES)
        assert field["finite"] is True, f"energies are not finite: {field}"

    @pytest.mark.atomforge_runtime
    def test_magmoms_are_a_float64_array_of_shape_n(self, result_description):
        field = self._field(result_description, Property.MAGMOMS)
        expected = _float64_array(result_description.n_atoms)
        assert _array_of(field) == expected, (
            f"magmoms must be a float64 array of shape {expected[2]}, got {field}"
        )

    @pytest.mark.atomforge_runtime
    def test_magmoms_are_finite(self, result_description):
        field = self._field(result_description, Property.MAGMOMS)
        assert field["finite"] is True, f"magmoms are not finite: {field}"

    @pytest.mark.atomforge_runtime
    def test_result_is_not_changed_by_a_later_compute(self, result_description):
        changed = result_description.changed_by_later_compute
        assert changed == [], (
            f"a later compute changed the returned {changed}: the result "
            "shares memory with state the model reuses"
        )


# Rigid motions used by the invariance checks; arbitrary but fixed.
TRANSLATION = (0.37, -0.21, 0.13)
ROTATION_AXIS = (1.0, 1.0, 1.0)
ROTATION_DEGREES = 37.0


ALL_STRUCTURES = pytest.mark.parametrize("structure_name", PHYSICS_STRUCTURE_NAMES)
MOLECULE = pytest.mark.parametrize("structure_name", ["molecule"])
PERIODIC = pytest.mark.parametrize("structure_name", ["slab", "bulk"])


class ModelPhysicsContract(_RuntimeContract):
    """Model-independent physics checks on runtime results, compared with the
    tolerances of the precision the model ran at
    (atomforge_testing.physics). Each check runs on the reference structures
    it applies to, or on the case's ``physics_structures``."""

    def _require_physics(self, *properties: str) -> None:
        missing = self.case.physics.missing(*properties)
        if missing:
            declared = ", ".join(f"{name}=False" for name in missing)
            pytest.skip(f"the case declares ModelPhysics({declared})")

    def _tolerances(self, resources: ExecutionResources) -> Tolerances:
        return physics.tolerances_for(resources.precision, self.case.tolerances)

    def _run(self, backend, profile, structure, properties, resources=None):
        return self._execute_single_point(
            backend,
            frozenset(properties),
            structure,
            resources or self._runtime_exec_resources(),
            profile,
        )

    def _finite_difference_resources(self) -> ExecutionResources:
        resources = self._runtime_exec_resources()
        capabilities = self._resource_capabilities()
        if capabilities.precision is None:
            return resources
        if capabilities.accelerator is None:
            precisions = capabilities.precisions_on(None)
        elif resources.accelerator in capabilities.accelerator:
            precisions = capabilities.precisions_on(resources.accelerator)
        else:
            # "default" or "gpu": the accelerator is not known before
            # resolution, so keep the case's precision.
            precisions = []
        if "f64" in (precisions or []):
            return resources.model_copy(update={"precision": "f64"})
        return resources

    @pytest.mark.atomforge_runtime
    @ALL_STRUCTURES
    def test_energy_is_invariant_under_translation(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require_physics("translation_invariant")
        self._require(Property.ENERGY)
        structure = self._physics_structure(structure_name)
        tolerance = self._tolerances(self._runtime_exec_resources())

        before = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            structure,
            {Property.ENERGY},
        )
        after = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            physics.translated(structure, TRANSLATION),
            {Property.ENERGY},
        )

        deviation = physics.energy_per_atom_difference(
            before.energy, after.energy, len(structure.numbers)
        )
        assert deviation <= tolerance.energy_per_atom, (
            f"energy of the {structure_name} changed by {deviation:.3g} "
            f"eV/atom under a rigid translation "
            f"(tolerance {tolerance.energy_per_atom:.3g})"
        )

    @pytest.mark.atomforge_runtime
    @MOLECULE
    def test_energy_is_invariant_under_rotation(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require_physics("rotation_invariant")
        self._require(Property.ENERGY)
        structure = self._physics_structure(structure_name)
        tolerance = self._tolerances(self._runtime_exec_resources())

        before = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            structure,
            {Property.ENERGY},
        )
        after = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            physics.rotated(structure, ROTATION_AXIS, ROTATION_DEGREES),
            {Property.ENERGY},
        )

        deviation = physics.energy_per_atom_difference(
            before.energy, after.energy, len(structure.numbers)
        )
        assert deviation <= tolerance.energy_per_atom, (
            f"energy of the molecule changed by {deviation:.3g} eV/atom under "
            f"a rigid rotation (tolerance {tolerance.energy_per_atom:.3g})"
        )

    @pytest.mark.atomforge_runtime
    @MOLECULE
    def test_forces_sum_to_zero(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require_physics("conservative_forces", "translation_invariant")
        self._require(Property.FORCES)
        structure = self._physics_structure(structure_name)
        tolerance = self._tolerances(self._runtime_exec_resources())

        result = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            structure,
            {Property.FORCES},
        )

        deviation = physics.net_force_per_atom(result.forces)
        assert deviation <= tolerance.forces, (
            f"net force on the molecule is {deviation:.3g} eV/Å per atom "
            f"(tolerance {tolerance.forces:.3g})"
        )

    @pytest.mark.atomforge_runtime
    @ALL_STRUCTURES
    def test_forces_match_energy_gradient(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require_physics("conservative_forces")
        self._require(Property.ENERGY, Property.FORCES)
        structure = self._physics_structure(structure_name)
        resources = self._finite_difference_resources()
        tolerance = self._tolerances(resources)
        step = tolerance.finite_difference_step

        forces = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            structure,
            {Property.FORCES},
            resources,
        ).forces
        coordinates = physics.largest_force_coordinates(forces)
        largest = abs(forces[coordinates[0][0]][coordinates[0][1]])
        needed = physics.INFORMATIVE_FACTOR * tolerance.finite_difference
        assert largest >= needed, (
            f"uninformative: the largest force component on the "
            f"{structure_name} is {largest:.3g} eV/Å, too small against the "
            f"finite-difference tolerance {tolerance.finite_difference:.3g} to "
            f"tell a wrong sign (needs {needed:.3g}); give the case a "
            f"physics structure with larger forces"
        )

        errors = {}
        for atom, axis in coordinates:
            plus, minus = (
                self._run(
                    atomforge_backend,
                    atomforge_environment_profile,
                    physics.displaced(structure, atom, axis, sign * step),
                    {Property.ENERGY},
                    resources,
                ).energy
                for sign in (1, -1)
            )
            expected = physics.central_difference_force(plus, minus, step)
            errors[(atom, "xyz"[axis])] = abs(forces[atom][axis] - expected)

        worst = max(errors, key=errors.__getitem__)
        assert errors[worst] <= tolerance.finite_difference, (
            f"force on atom {worst[0]} of the {structure_name} along "
            f"{worst[1]} differs from minus the energy gradient (central "
            f"difference, step {step} Å, {resources.precision}) by "
            f"{errors[worst]:.3g} eV/Å "
            f"(tolerance {tolerance.finite_difference:.3g})"
        )

    @pytest.mark.atomforge_runtime
    @ALL_STRUCTURES
    def test_repeated_request_gives_same_result(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require(Property.ENERGY)
        properties = {Property.ENERGY, Property.FORCES} & self._supported_properties()
        structure = self._physics_structure(structure_name)
        tolerance = self._tolerances(self._runtime_exec_resources())

        first = self._run(
            atomforge_backend, atomforge_environment_profile, structure, properties
        )
        second = self._run(
            atomforge_backend, atomforge_environment_profile, structure, properties
        )

        energy_deviation = physics.energy_per_atom_difference(
            first.energy, second.energy, len(structure.numbers)
        )
        assert energy_deviation <= tolerance.energy_per_atom, (
            f"two identical requests on the {structure_name} differ by "
            f"{energy_deviation:.3g} eV/atom "
            f"(tolerance {tolerance.energy_per_atom:.3g})"
        )
        if Property.FORCES in properties:
            force_deviation = physics.max_abs_difference(first.forces, second.forces)
            assert force_deviation <= tolerance.forces, (
                f"two identical requests on the {structure_name} differ by "
                f"{force_deviation:.3g} eV/Å in the forces "
                f"(tolerance {tolerance.forces:.3g})"
            )

    @pytest.mark.atomforge_runtime
    @ALL_STRUCTURES
    def test_per_atom_energies_sum_to_energy(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require(Property.ENERGY, Property.ENERGIES)
        structure = self._physics_structure(structure_name)
        tolerance = self._tolerances(self._runtime_exec_resources())

        result = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            structure,
            {Property.ENERGY, Property.ENERGIES},
        )

        deviation = physics.per_atom_energies_deviation(result.energies, result.energy)
        assert deviation <= tolerance.energy_per_atom, (
            f"per-atom energies of the {structure_name} sum to the energy only "
            f"within {deviation:.3g} eV/atom "
            f"(tolerance {tolerance.energy_per_atom:.3g})"
        )

    @pytest.mark.atomforge_runtime
    @PERIODIC
    def test_stress_is_symmetric(
        self, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        self._require_physics("conservative_forces", "rotation_invariant")
        self._require(Property.STRESS)
        structure = self._physics_structure(structure_name)
        tolerance = self._tolerances(self._runtime_exec_resources())

        result = self._run(
            atomforge_backend,
            atomforge_environment_profile,
            structure,
            {Property.STRESS},
        )

        deviation = physics.stress_asymmetry(result.stress)
        assert deviation <= tolerance.stress, (
            f"stress of the {structure_name} is asymmetric by "
            f"{deviation:.3g} eV/Å³ (tolerance {tolerance.stress:.3g})"
        )


class ModelReferenceContract(_RuntimeContract):
    """Compares results on the physics structures with references stored next
    to the plugin's tests (pytest-regressions' ``ndarrays_regression``; needs
    ``atomforge-testing[regression]``).

    One reference per variant and structure, named
    ``<kind>-<variant>-<structure>.npz``. The
    ``tested`` profile's test records it when it is missing, or under
    ``--force-regen`` or ``--regen-all``: on CPU, at the highest declared
    precision. Every profile compares its result, at the case's runtime
    resources, with the same reference and the reference tolerances.
    """

    def _reference_tolerances(self) -> ReferenceTolerances:
        if self.case.reference_tolerances is not None:
            return self.case.reference_tolerances
        return physics.REFERENCE_TOLERANCES

    @pytest.mark.atomforge_runtime
    @ALL_STRUCTURES
    def test_matches_reference(
        self, request, atomforge_backend, atomforge_environment_profile, structure_name
    ):
        from atomforge_testing import reference

        self._require(Property.ENERGY)
        structure = self._physics_structure(structure_name)
        regression = reference.ndarrays_regression(request)
        name = reference.reference_name(
            self.case.manifest.kind,
            self._build_model_spec().variant_name,
            structure_name,
        )
        path = request.getfixturevalue("original_datadir") / f"{name}.npz"
        regenerating = request.config.getoption(
            "force_regen"
        ) or request.config.getoption("regen_all")
        records = atomforge_environment_profile == reference.RECORDING_PROFILE

        if not records:
            if regenerating:
                pytest.skip(
                    "references are being regenerated; only the "
                    f"{reference.RECORDING_PROFILE} profile records them"
                )
            if not path.is_file():
                pytest.fail(
                    f"no reference {path}; run test_matches_reference"
                    f"[{reference.RECORDING_PROFILE}-{structure_name}] to record it",
                    pytrace=False,
                )

        supported = self._supported_properties()
        properties = {Property.ENERGY}
        if Property.FORCES in supported:
            properties.add(Property.FORCES)
        if Property.STRESS in supported and any(structure.pbc):
            properties.add(Property.STRESS)

        if records and (regenerating or not path.is_file()):
            capabilities = self._resource_capabilities()
            resources = reference.recording_resources(capabilities)
            profile = reference.RECORDING_PROFILE
        else:
            resources = self._runtime_exec_resources()
            profile = atomforge_environment_profile

        result = self._execute_single_point(
            atomforge_backend, frozenset(properties), structure, resources, profile
        )

        regression.check(
            reference.arrays(result, len(structure.numbers)),
            basename=name,
            tolerances=reference.tolerances(self._reference_tolerances()),
        )


def _close(first, second, tolerance: float) -> float:
    """The largest absolute difference between two nested sequences of
    numbers, or between two numbers."""
    if isinstance(first, (int, float)):
        return abs(float(first) - float(second))
    if len(first) != len(second):
        return float("inf")
    return max((_close(a, b, tolerance) for a, b in zip(first, second)), default=0.0)


class ModelLocalWeightsContract(_RuntimeContract):
    """For a spec that declares ``weights: LocalWeights | None``: the case's
    ``local_weights_factory`` writes a variant's own parameters to a file,
    and the spec with these weights must give the variant's results. A file
    changed after the weights were made must be rejected. Collected only when
    the spec declares ``weights``."""

    def _local_weights(self, model_spec: ModelSpec, directory: Path) -> LocalWeights:
        factory = self.case.local_weights_factory
        if factory is None:
            pytest.fail(
                f"{type(model_spec).__name__} declares weights, so the case needs "
                "a local_weights_factory(spec, directory) -> LocalWeights that "
                "writes the variant's own parameters",
                pytrace=False,
            )
        weights = factory(model_spec, directory)
        assert isinstance(weights, LocalWeights), (
            f"local_weights_factory returned {weights!r}, not LocalWeights"
        )
        return weights

    def _properties_and_structure(self):
        structure = self._runtime_structure()
        properties = set(self._supported_properties()) & {
            Property.ENERGY,
            Property.FORCES,
            Property.STRESS,
        }
        if not any(structure.pbc):
            properties.discard(Property.STRESS)
        return frozenset(properties), structure

    def _single_point(self, backend, model_spec, properties, structure):
        if self.case.runtime_skip_reason is not None:
            pytest.skip(self.case.runtime_skip_reason)
        from atomforge_builtins.task.single_point import SinglePoint

        return backend.execute(
            SinglePoint(structure=structure, properties=properties),
            model=model_spec,
            exec_resources=self._runtime_exec_resources(),
        )

    @pytest.mark.atomforge_runtime
    @pytest.mark.atomforge_local_weights
    def test_local_weights_give_the_variant_results(self, atomforge_backend, tmp_path):
        model_spec = self._build_model_spec()
        weights = self._local_weights(model_spec, tmp_path)
        with_weights = type(model_spec).model_validate(
            {**model_spec.model_dump(), "weights": weights.model_dump()}
        )
        properties, structure = self._properties_and_structure()
        tolerances = self.case.reference_tolerances or physics.REFERENCE_TOLERANCES

        expected = self._single_point(
            atomforge_backend, model_spec, properties, structure
        )
        actual = self._single_point(
            atomforge_backend, with_weights, properties, structure
        )

        n_atoms = len(structure.numbers)
        if Property.ENERGY in properties:
            difference = abs(actual.energy - expected.energy) / n_atoms
            assert difference <= tolerances.energy_per_atom, (
                f"energy per atom with the local weights of {model_spec.variant_id} "
                f"differs by {difference:.3g} eV (tolerance "
                f"{tolerances.energy_per_atom:.3g})"
            )
        if Property.FORCES in properties:
            difference = _close(actual.forces, expected.forces, tolerances.forces)
            assert difference <= tolerances.forces, (
                f"forces with the local weights of {model_spec.variant_id} differ "
                f"by {difference:.3g} eV/Å (tolerance {tolerances.forces:.3g})"
            )
        if Property.STRESS in properties:
            difference = _close(actual.stress, expected.stress, tolerances.stress)
            assert difference <= tolerances.stress, (
                f"stress with the local weights of {model_spec.variant_id} differs "
                f"by {difference:.3g} (tolerance {tolerances.stress:.3g})"
            )

    @pytest.mark.atomforge_runtime
    @pytest.mark.atomforge_local_weights
    def test_changed_local_weights_are_rejected(self, atomforge_backend, tmp_path):
        model_spec = self._build_model_spec()
        weights = self._local_weights(model_spec, tmp_path)
        # The weights as recorded before their file changed: a hash their
        # contents no longer have. Changing the file instead would not test
        # the check when a worker session already holds these contents, which
        # it rightly reuses.
        recorded = weights.model_copy(update={"sha256": "0" * 64})
        with_weights = type(model_spec).model_validate(
            {**model_spec.model_dump(), "weights": recorded.model_dump()}
        )
        properties, structure = self._properties_and_structure()

        with pytest.raises(Exception) as raised:
            self._single_point(atomforge_backend, with_weights, properties, structure)

        assert "sha256" in str(raised.value), (
            "running with local weights changed after they were made failed, "
            f"but not because their hash was checked: {raised.value!r}"
        )


class ModelPluginContract(
    ModelManifestContract,
    ModelManifestSymbolContract,
    ModelSpecContract,
    ModelRegistryContract,
    ModelEnvironmentContract,
    ModelEnvironmentResolutionContract,
    ModelSinglePointRuntimeContract,
    ModelResultTypesContract,
    ModelPhysicsContract,
    ModelReferenceContract,
    ModelLocalWeightsContract,
):
    """Every model plugin contract. Subclass it once per model and set
    ``manifest_case``; the environment and runtime contracts run only with
    ``--atomforge-environment`` and ``--atomforge-runtime``."""
