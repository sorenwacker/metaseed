# LinkML

[LinkML](https://linkml.io/) is the schema language MIxS, Biolink and NMDC are maintained in. Its generators produce JSON Schema, SHACL, OWL, Pydantic models, SQL DDL and documentation from one schema. Issue #471 makes it the canonical profile format in four steps, each gated on the one before:

1. A converter from a metaseed profile to a LinkML schema, for every shipped profile.
2. A round-trip gate: profile to LinkML and back must equal the original for every shipped profile.
3. A loader that reads LinkML and builds the same internal model as today.
4. Converting the shipped profiles, removing the YAML profile format, and importing LinkML schemas such as MIxS as profile sources.

Steps 1 and 2 are implemented: `metaseed.specs.linkml` converts in both directions. Step 3 is the loader: a profile stored as LinkML loads into the same `ProfileSpec` as its YAML form (see [Reading a LinkML profile](#reading-a-linkml-profile)). The shipped profiles are still YAML until step 4.

## Converting a profile

```python
from metaseed.specs.linkml import from_linkml, to_linkml
from metaseed.specs.loader import SpecLoader

spec = SpecLoader().load_profile("1.2", "miappe")
schema = to_linkml(spec)          # a LinkML schema as a dict, ready for yaml.safe_dump
assert from_linkml(schema) == spec
```

From the command line, `metaseed profile linkml --profile miappe --version 1.2 > miappe.yaml` writes the schema, which LinkML's own tools read, for example `gen-shacl miappe.yaml` for SHACL shapes or `gen-json-schema miappe.yaml` for JSON Schema.

## Reading a LinkML profile

A profile version directory holds its profile as `profile.yaml` (metaseed's format) or as `profile.linkml.yaml` (a LinkML schema as `to_linkml` writes it), never both: a directory with both is refused with an error naming the two files, since either could be the stale one. The loader reads the LinkML file through `from_linkml` and applies the same checks as to a YAML file, so every module that uses the loaded profile sees the same `ProfileSpec` whichever format it came from; a test loads every shipped profile both ways and compares them. Saving a profile from the spec builder or the API keeps the format it is stored in.

## Mapping

| Profile | LinkML |
|---|---|
| `name`, `version`, `display_name`, `description` | `name`, `version`, `title`, `description` |
| the profile itself | `id` `urn:metaseed:profile:<name>:<version>`, with a `default_prefix` of the same name |
| `ontologies` with a `uri` | `prefixes` |
| `root_entity` | `tree_root: true` on that class |
| entity | class, with its fields as class-local `attributes` in field order |
| entity `ontology_term` | `class_uri` |
| field `type` | `range`: `string`, `integer`, `float`, `boolean`, `date`, `datetime`, `uri`; `ontology_term` becomes `uriorcurie` |
| `list` | `multivalued: true`, `range` the `items` type or class |
| `entity`, `list` of an entity | `range` the class, `inlined: true` (with `inlined_as_list` for a list) |
| `required`, `description`, `label` | `required`, `description`, `title` |
| `ontology_term` | `slot_uri` |
| `is_identifier` | `identifier: true` |
| `example` | `examples` |
| `constraints.pattern`, `minimum`, `maximum` | `pattern`, `minimum_value`, `maximum_value` |
| `constraints.min_items`, `max_items` | `minimum_cardinality`, `maximum_cardinality` |
| `options`, `constraints.enum` | an enum `<Class>_<field>` with the values as `permissible_values`, as the `range` |

Everything without a LinkML equivalent is kept as an annotation, which LinkML allows on any element and its generators ignore: the tier, codename, unit, ISA tag, SEEK settings, `within`, `reference_scope`, `unique_within`, `owns`, an entity's example, the profile's `spec_version` and validation rules, and the ontology definitions' OLS ids. An annotation's tag is `metaseed_<key>` and its value the key's value encoded as JSON. Where a native slot does not hold a value exactly (an integer example, which LinkML stores as text; the legacy item types `int` and `bool`), the value is also kept as an annotation, and reading back prefers it. That is what makes the round trip lossless rather than close.

Validation rules are kept as one annotation on the schema for now. Expressing the 30 `condition` rules natively, with `any_of`, `exactly_one_of` or LinkML rules, belongs to step 3, where their outcomes on every shipped dataset must stay the same.

## Gates

- **Lossless:** for every shipped profile, `from_linkml(to_linkml(spec)) == spec`; a key the converter drops fails the test.
- **Valid LinkML:** every converted profile loads in LinkML's `SchemaView`, and the JSON Schema and SHACL generators run on it.
