# Using different models


This tutorial shows how `atomforge` enables the use of different models
all running in isolated environments.

``` python
from atomforge import SinglePoint, StructureData, SubprocessBackend

# Importing different ModelSpecs for four different models.
from atomforge_chgnet import CHGNet
from atomforge_orb import OrbV2, OrbV3
from atomforge_sevennet import SevenNet
```

We create a `StructureData` instance

``` python
positions = [[0, 0, 0], [1, 0, 0]]

cell = [[5, 0, 0], 
    [0, 5, 0], 
    [0, 0, 5]]

pbc = [False, False, False]
numbers = [1, 1]

structure = StructureData(positions=positions, numbers=numbers, cell=cell, pbc=pbc)
```

``` python
task = SinglePoint(structure=structure, properties=["energy", "forces"])
models = [OrbV2(), OrbV3(), SevenNet()]

with SubprocessBackend() as backend:
    for model in models:
        result = backend.execute(task, model)
        print(f"{model.kind = }")
        print(f"\t{result.energy = }")
        print(f"\t{result.provenance.environment.path = }\n")
```

    model.kind = 'orb-v2'
        result.energy = -5.937650511797812
        result.provenance.environment.path = '/Users/mads-peter/.atomforge/envs/uv/1fbdb43138f466f0'

    model.kind = 'orb-v3'
        result.energy = -6.011762659672169
        result.provenance.environment.path = '/Users/mads-peter/.atomforge/envs/uv/1fbdb43138f466f0'

    model.kind = 'sevennet'
        result.energy = -5.866032600402832
        result.provenance.environment.path = '/Users/mads-peter/.atomforge/envs/uv/283f9ad339c758e6'

This performs the `SinglePoint`-task for each of the three models and
prints the predicted energy and the path to the environment in which the
calculation was done. The two `OrbVX`-models end up using the same
environment because their dependencies are identical whereas `SevenNet`
runs in a seperate environment.
