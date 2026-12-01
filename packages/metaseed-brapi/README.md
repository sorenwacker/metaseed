# metaseed-brapi

The BrAPI adapter for [metaseed](https://pypi.org/project/metaseed/): import trials and studies from a BrAPI server into the MIAPPE profile, and export BrAPI JSON. Install it through metaseed's extra:

```bash
pip install 'metaseed[brapi]'
```

It is imported as `metaseed.brapi`, requires `metaseed` at its own version, and is described in [Integration Adapters](https://sorenwacker.github.io/metaseed/architecture/integration-adapters/) and [ADR 007](https://sorenwacker.github.io/metaseed/architecture/decisions/007-profiles-and-adapters-are-plugins/).
