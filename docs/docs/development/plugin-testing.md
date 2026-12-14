# Testing a model plugin

Use `atomforge-testing` to check that a model plugin is wired the way AtomForge
expects.

## 1. Add the Test Dependency

```toml
[dependency-groups]
dev = [
    "atomforge-testing[runtime,regression]",
    "pytest>=9.0.3",
]
```

For local development, add path sources pointing at your local `atomforge` checkout.
The official plugins are laid out with the plugin two levels below the workspace root
(`<root>/atomforge` next to `<root>/plugins/atomforge-<name>`), which gives:

```toml
[tool.uv.sources]
atomforge_core = { path = "../../atomforge/packages/atomforge-core", editable = true }
atomforge_testing = { path = "../../atomforge/packages/atomforge-testing", editable = true }
```

Adjust the relative paths if your plugin sits somewhere else relative to `atomforge`.

The sources are for development only and never reach the published plugin. In
CI, install without them (`uv sync --no-sources`), so the plugin is tested
against atomforge from PyPI, the way users install it. The template's
`.github/workflows/tests.yml` does this, on Python 3.11, the oldest that
atomforge supports.

## 2. Add One Test Class Per Model

Copy `tests/test_contracts.py` from the
[model plugin template](https://github.com/atomfg/atomforge/tree/main/templates/model-plugin) into your plugin's `tests/`
directory and fill in:

- the manifest import
- the entry point name
- the package/distribution name
- the entry point target
- a representative `model_spec_factory`

Example:

```python
from pathlib import Path

from atomforge_core.resources.resource_models import ExecutionResources
from atomforge_testing import ModelManifestCase, ModelPluginContract, structures

from my_plugin.manifest import my_model_manifest


PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
RUNTIME_RESOURCES = ExecutionResources(accelerator="cpu", precision="f32")


def my_model_spec_factory(model_cls):
    return model_cls(required_option="small")


class TestMyModel(ModelPluginContract):
    manifest_case = ModelManifestCase(
        manifest=my_model_manifest,
        entry_point_name="my_model",
        entry_point_package="my-plugin",
        pyproject_path=PYPROJECT,
        expected_entry_point_target="my_plugin.manifest:my_model_manifest",
        model_spec_factory=my_model_spec_factory,
        runtime_structure=structures.small_molecule(),
        runtime_exec_resources=RUNTIME_RESOURCES,
    )
```

`ModelPluginContract` combines all the contracts below. To use only some of
them, inherit from those instead.

## 3. Run the Tests

atomforge-testing installs a pytest plugin, so options, markers and fixtures are
available without any configuration in your `pyproject.toml` or `conftest.py`.

```bash
uv run pytest                            # wiring checks
uv run pytest --atomforge-environment    # + resolve the model environment
uv run pytest --atomforge-runtime        # + execute the model
uv run pytest --atomforge-runtime --atomforge-cuda  # + NVIDIA GPU (CUDA) pairs
uv run pytest --atomforge-runtime --atomforge-rocm  # + AMD GPU (ROCm) pairs
uv run pytest --atomforge-runtime --atomforge-mps   # + Apple MPS pairs
```

The options are the only way to enable the slower checks. The markers
`atomforge_environment`, `atomforge_runtime`, `atomforge_cuda`,
`atomforge_rocm` and `atomforge_mps` only select:
`uv run pytest --atomforge-runtime -m atomforge_runtime` runs just the runtime
checks.

Your own runtime tests can mark themselves with `@pytest.mark.atomforge_runtime`
and use the session-scoped `atomforge_backend` fixture, one backend shared by
the whole session (see the template's `tests/test_torch_lj.py`). Mark methods
rather than classes that other test classes inherit from: pytest collects class
marks through inheritance.

## Type Checking

The atomforge packages are typed and ship a `py.typed` marker, so a type checker such as [ty](https://docs.astral.sh/ty/) or mypy checks your spec, executor and manifest against their annotations. The contracts above test behaviour; a type checker catches a mismatched signature, such as a `compute` that does not return a `ModelResult`, before any test runs.

## What the Contracts Check

- `ModelManifestContract`: manifest type, entry point text, and strict loading.
- `ModelManifestSymbolContract`: one checklist test per manifest symbol.
- `ModelSpecContract`: representative spec construction, and round trips through
  Python and JSON dumps (specs reach the worker as JSON). The generated
  variants (`Spec.variants()`): there is at least one, their names are unique,
  each survives JSON, and the factory's spec is one of them (a failure here
  usually means a variant field is not brought to canonical form). With a
  `variant_info` in the manifest, it covers every variant, and two variants
  share a `checkpoint` only if their `training_data` or `level_of_theory`
  differ (the heads of a multihead model).
- `ModelRegistryContract`: installed package discovery through `ModelRegistry`.
- `ModelEnvironmentContract`: environment factory determinism, provider
  requirements, and dependency summary consistency.
- `ModelEnvironmentResolutionContract`: opt-in provider dry-run resolution for
  the model environment.
- `ModelSinglePointRuntimeContract`: opt-in execution through the backend:
  - `test_declared_property_is_returned[<profile>-<property>]`: each declared
    property, requested alone, comes back finite and in the right shape: `energy` a
    number, `forces` one 3-vector per atom, `stress` 3×3, `energies` and
    `magmoms` one value per atom. Stress is requested on a periodic structure:
    the case's `runtime_structure` if it is periodic, otherwise
    `structures.periodic_bulk()`.
  - The runtime structure (and the bulk used for stress) must lie within the
    variant's declared [structure support](../concepts/models.md#structure-support);
    otherwise the test fails and asks for a `runtime_structure` the variant
    supports. A physics structure outside the support is skipped with the
    reason. Declarations are trusted: no contract tries to verify them.
  - `test_declared_resources_execute_strictly[<profile>-<accelerator>-<precision>]`:
    a single point runs with `strict=True` for every accelerator and
    precision pair your `ResourceCapabilities` declares (each accelerator with
    the precisions declared for it). A capability left as `None` runs as
    `default`. `cuda` pairs need `--atomforge-cuda`, `rocm` pairs
    `--atomforge-rocm` and `mps` pairs `--atomforge-mps`.
  - When the supported properties or resource capabilities are functions of
    the spec and the case runs several variants, the parameters are the union
    over those variants, and a test whose variant does not declare its
    property or pair skips with the variant named
    (`<kind>/<variant> does not declare cpu-f64`). The symbol contracts call
    the function on the case's spec and on every generated variant.
- `ModelResultTypesContract`: opt-in checks of what `compute` itself returns,
  before a task result converts it. Runs the `describe_model_result` task for
  each declared property on its own and for all of them together
  (`[<profile>-<property>]`, `[<profile>-all]`):
  - `test_requested_properties_are_described`: no requested property comes
    back as `None`.
  - `test_energy_is_a_float`: an instance of `float` (`np.float64` qualifies,
    `np.float32` does not).
  - `test_forces_are_a_float64_array_of_shape_n_by_3`,
    `test_stress_is_a_float64_array_of_shape_3_by_3`,
    `test_energies_are_a_float64_array_of_shape_n`,
    `test_magmoms_are_a_float64_array_of_shape_n`: float64 `numpy.ndarray`s,
    whatever precision the model ran in.
  - `test_<property>_is_finite` / `test_<property>_are_finite`: no NaN or
    infinity.
  - `test_result_is_not_changed_by_a_later_compute`: computing again on a
    moved copy of the structure does not change the first result, so the
    result does not share memory with state the model reuses.

  See [How the plugin tests work](plugin-tests.md#how-the-result-types-are-checked)
  for why this is separate from the single-point checks, and how to fix a
  failure.
- `ModelPhysicsContract`: opt-in model-independent physics checks, run on the
  physics structures (below) with the case's `runtime_exec_resources`:
  - `test_energy_is_invariant_under_translation[<profile>-<structure>]`
  - `test_energy_is_invariant_under_rotation[<profile>-molecule]`
  - `test_forces_sum_to_zero[<profile>-molecule]`
  - `test_forces_match_energy_gradient[<profile>-<structure>]`: central finite
    differences of the energy on the three largest force components, in f64
    if the model declares it. Fails as uninformative if the largest component
    is below ten times the tolerance, since a wrong sign could then pass.
  - `test_repeated_request_gives_same_result[<profile>-<structure>]`
  - `test_per_atom_energies_sum_to_energy[<profile>-<structure>]`
  - `test_stress_is_symmetric[<profile>-slab]`, `[<profile>-bulk]`

  Deviations are compared with tolerances per precision
  (`atomforge_testing.physics.DEFAULT_TOLERANCES`, measured on the existing
  plugins; `default` precision uses the f32 set). Replace them per precision
  with the case's `tolerances={"f32": Tolerances(...)}`.

  A model that lacks a property a check relies on declares it in the case, and
  the checks that rely on it are skipped:

  ```python
  # Direct forces, rotational symmetry learned from data.
  physics=ModelPhysics(conservative_forces=False, rotation_invariant=False)
  ```

  Zero net force needs conservative and translation-invariant forces;
  symmetric stress needs conservative and rotation-invariant ones.

- `ModelReferenceContract`: opt-in comparison with reference values stored
  next to your tests, through pytest-regressions (needs the `regression`
  extra):
  - `test_matches_reference[<profile>-<structure>]`: energy per atom, forces,
    and stress (when declared, on periodic structures) on each physics
    structure, against `tests/<test module>/<kind>-<variant>-<structure>.npz`, within
    `atomforge_testing.physics.REFERENCE_TOLERANCES` (absolute; replace with
    the case's `reference_tolerances=ReferenceTolerances(...)`).
  - A missing reference fails the `[tested-…]` test, which records it on CPU
    at the highest declared precision; commit the file. `--force-regen`
    rewrites references that differ, `--regen-all` all of them. Other
    profiles compare with the `tested` reference and never write.
- `ModelLocalWeightsContract`: opt-in, collected only when the spec declares
  `weights: LocalWeights | None`. The case's
  `local_weights_factory(spec, directory) -> LocalWeights` writes the
  variant's own parameters (for example the pretrained checkpoint it
  downloads) under `directory`:
  - `test_local_weights_give_the_variant_results`: the spec with these
    weights gives the variant's energy, forces and stress within the reference
    tolerances.
  - `test_changed_local_weights_are_rejected`: weights whose recorded hash no
    longer matches their contents fail with a message about the hash.

The runtime, physics, reference and local weights contracts run the factory's
spec. To run other variants, name them in the case
(`variants=("conservative-inf-omat", "direct-inf-omat")`), which keeps the
factory's settings, or pass `--atomforge-all-variants` to run every variant
the spec generates. With more than one variant, the variant comes first in
the test id.

Every contract that builds or runs the model runs once per environment
profile: the values of your spec's `environment_profile` `Literal` (e.g.
`tested` and `latest`), or only `tested` if the field is not a `Literal`. The
profile comes first in the test id (`[latest-stress]`, `[latest-bulk]`), so
the `latest` profile gets the same runtime, physics and reference checks as
`tested`, with no second test class. The contracts are parametrized from the
manifest when pytest collects them; if a manifest symbol cannot be loaded,
those tests are skipped and `ModelManifestSymbolContract` reports the error.

Reference structures are available from `atomforge_testing.structures`:

- `small_molecule()`, `periodic_bulk()`, `isolated_atom()`: small structures
  for the single-point runtime contract.
- `reference_structures()`: the physics structures, near equilibrium with
  every atom slightly displaced (seeded, so always the same):
  `"molecule"` (ethanol), `"slab"` (Cu(111), 2×2, three layers) and `"bulk"`
  (diamond Si). A model that cannot run one of them, or needs others, sets
  `physics_structures={"molecule": ...}` in its case; the checks of a
  structure left out are skipped.

For how the contracts turn this class into tests, and why a test runs, is
skipped or fails, see [How the plugin tests work](plugin-tests.md).

## Common Failures

- `Unknown Model kind`: the plugin entry point is not installed or discoverable.
- `Entry point package ... must be listed`: manifest `distribution` does not
  match the installed package name.
- `returned undeclared requirements`: environment factory returned requirements
  missing from `DependencySummary`.
- Environment resolver failures: the provider cannot solve the generated model
  environment, often due to incompatible Python or dependency constraints.
- Runtime import errors: the model environment requirements are incomplete.
- `File not found in data directory, created: ...npz`: a new reference was
  recorded; check it in and run again.
- `no reference ...; run test_matches_reference[tested-...]`: a non-`tested`
  profile ran before any reference was recorded.
- `the reference contract needs pytest-regressions and numpy`: add
  `atomforge-testing[regression]` to the test dependencies.
