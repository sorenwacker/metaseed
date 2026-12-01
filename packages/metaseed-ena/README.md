# metaseed-ena

The ENA adapter for [metaseed](https://pypi.org/project/metaseed/): import public metadata for an accession, export SRA submission XML, and the ena profile. Install it through metaseed's extra:

```bash
pip install 'metaseed[ena]'
```

It is imported as `metaseed.ena`, requires `metaseed` at its own version, and is described in [Integration Adapters](https://sorenwacker.github.io/metaseed/architecture/integration-adapters/) and [ADR 007](https://sorenwacker.github.io/metaseed/architecture/decisions/007-profiles-and-adapters-are-plugins/).
