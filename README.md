# atomforge

atomforge runs atomistic simulations with machine learning interatomic
potentials and other models, each in its own isolated environment. Models
whose dependencies conflict can be used side by side from one script, without
managing their environments by hand, and every result comes with the
provenance of the environment, model and task that produced it.

## Install

```bash
uv add atomfg atomforge-mace      # or: pip install atomfg atomforge-mace
```

atomforge itself comes with a Lennard-Jones model; each family of models is a
plugin, `atomforge-<model>`. The distribution is called `atomfg` for now; the
package you import and the command line tool are `atomforge`. See the
[installation page](https://atomfg.github.io/atomforge/installation/).

## Example

A single-point calculation with the built-in Lennard-Jones model:

```python
from atomforge.backend.subprocess.backend import SubprocessBackend
from atomforge_builtins.model.ase_lj import LennardJones
from atomforge_builtins.task.single_point import SinglePoint
from atomforge_core.structure import StructureData

structure = StructureData(
    positions=[[0, 0, 0], [1, 0, 0]],
    numbers=[1, 1],
    cell=[[5, 0, 0], [0, 5, 0], [0, 0, 5]],
    pbc=[False, False, False],
)
task = SinglePoint(structure=structure, properties=["energy", "forces"])

with SubprocessBackend() as backend:
    result = backend.execute(task, LennardJones())

print(result.energy, result.forces)
```

To use another model, put its plugin's spec in place of `LennardJones()`;
atomforge builds the model's environment the first time it is used.

## Documentation

[atomfg.github.io/atomforge](https://atomfg.github.io/atomforge/):

- [Introduction](https://atomfg.github.io/atomforge/mental_model/)
- [Installation](https://atomfg.github.io/atomforge/installation/)
- [Tutorials](https://atomfg.github.io/atomforge/tutorials/)
- [Concepts](https://atomfg.github.io/atomforge/concepts/)
- [Testing a model plugin](https://atomfg.github.io/atomforge/development/plugin-testing/)
- [Changelog](https://github.com/atomfg/atomforge/blob/main/CHANGELOG.md)

## License

Apache-2.0, see [LICENSE](https://github.com/atomfg/atomforge/blob/main/LICENSE).
