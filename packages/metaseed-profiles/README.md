# metaseed-profiles

The profiles of the metadata standards for [metaseed](https://pypi.org/project/metaseed/): MIAPPE, ISA, Darwin Core, DiSSCo, REMBI and Health-RI core, each with an example dataset. Install it through metaseed's extra:

```bash
pip install 'metaseed[profiles]'
```

It requires `metaseed` at its own version and registers itself through the `metaseed.plugins` entry point; see [ADR 007](https://sorenwacker.github.io/metaseed/architecture/decisions/007-profiles-and-adapters-are-plugins/).
