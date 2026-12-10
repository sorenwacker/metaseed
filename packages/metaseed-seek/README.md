# metaseed-seek

The FAIRDOM-SEEK adapter for [metaseed](https://pypi.org/project/metaseed/): set up a profile's model on a SEEK instance (vocabularies, Sample Types, ISA Templates, Extended Metadata Types), push a dataset as ISA content, export SEEK-importable ISA RDF, the `metaseed seek` commands, the SEEK pages of the web interface, and the `seek` and `seek-ready-template` profiles. Install it through metaseed's extra:

```bash
pip install 'metaseed[seek]'
```

It is imported as `metaseed.seek`, requires `metaseed` at its own version, and is described in [Publishing to FAIRDOM-SEEK](https://sorenwacker.github.io/metaseed/guides/seek-export/) and [ADR 007](https://sorenwacker.github.io/metaseed/architecture/decisions/007-profiles-and-adapters-are-plugins/).
