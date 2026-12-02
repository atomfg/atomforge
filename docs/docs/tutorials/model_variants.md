# Tutorial: Model variants


[Download notebook](model_variants.ipynb)

Most plugins provide several trained models, called variants. This
tutorial runs one structure through several variants of Orb v3 and shows
what happens when a variant cannot take the structure: here, a charged
molecule given to models that do not read charge.

``` python
from atomforge.backend.subprocess.backend import SubprocessBackend
from atomforge_builtins.task.single_point import SinglePoint
from atomforge_core.structure import StructureData
from atomforge_orb import OrbV3
```

## Listing the variants

`variants()` generates a spec for every variant of a model kind. Each
has a `variant_id`, which identifies the trained model across atomforge:

``` python
for spec in OrbV3.variants():
    print(spec.variant_id)
```

    orb-v3/direct-inf-omat
    orb-v3/direct-inf-mpa
    orb-v3/direct-omol
    orb-v3/direct-20-omat
    orb-v3/direct-20-mpa
    orb-v3/conservative-inf-omat
    orb-v3/conservative-inf-mpa
    orb-v3/conservative-omol
    orb-v3/conservative-20-omat
    orb-v3/conservative-20-mpa

The same list, with each variant’s training data and declared structure
support, is printed by `atomforge model variants orb-v3` on the command
line.

The variants are ordinary specs, so they can be filtered by their
fields. We keep the conservative models with unlimited neighbours: one
for each training set.

``` python
variants = [
    spec
    for spec in OrbV3.variants()
    if spec.force_mode == "conservative" and spec.cutoff in ("inf", None)
]
[spec.variant_id for spec in variants]
```

    ['orb-v3/conservative-inf-omat',
     'orb-v3/conservative-inf-mpa',
     'orb-v3/conservative-omol']

## A charged molecule

The hydroxide ion, OH⁻, has total charge −1 and, with ten electrons, is
a singlet:

``` python
hydroxide = StructureData(
    positions=[[0.0, 0.0, 0.0], [0.97, 0.0, 0.0]],
    numbers=[8, 1],
    cell=[[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]],
    pbc=[False, False, False],
    charge=-1,
    spin_multiplicity=1,
)
task = SinglePoint(structure=hydroxide, properties=["energy"])
```

## Running every variant

`execute` returns the result or raises an exception. `try_execute`
instead returns an `ExecutionRecord` for every outcome, which suits a
loop where some calculations may not run:

``` python
with SubprocessBackend() as backend:
    for spec in variants:
        record = backend.try_execute(task, spec)
        print(spec.variant_id, record.status)
        if record.status == "success":
            print(f"    energy = {record.result.energy:.4f} eV")
        else:
            print(f"    {record.error.message}")
```

    orb-v3/conservative-inf-omat incompatibility
        The model variant does not support this structure: charge=-1 is given, but the variant does not read charge and treats every structure as neutral.
    orb-v3/conservative-inf-mpa incompatibility
        The model variant does not support this structure: charge=-1 is given, but the variant does not read charge and treats every structure as neutral.
    orb-v3/conservative-omol success
        energy = -2062.7952 eV

Only the model trained on OMol25 reads the total charge. The models
trained on OMat24 and MPtrj have no input for it: they would compute the
energy of a neutral OH, which is not the structure we asked for. Each
variant declares which structures it supports, and the worker checks
every structure against that declaration before the model computes. A
structure outside it is an *incompatibility* rather than an error: the
model did not fail, it was not asked. `execute` raises a `ValueError`
with the same message.

What a variant declares (elements, boundary conditions, and whether it
reads charge and spin) is described in
[Models](../concepts/models.md#structure-support).
