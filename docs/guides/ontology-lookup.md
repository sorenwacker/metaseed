# Ontology Term Lookup

Metaseed provides integrated ontology term lookup using the OLS4 (Ontology Lookup Service) API. This enables users to search and select standardized ontology terms when editing metadata.

## Overview

Fields with `type: ontology_term` automatically get:

- **Autocomplete**: Type-ahead suggestions as you type
- **Modal search**: Full search interface via Tab key or search button
- **OLS4 integration**: Real-time queries to the EBI Ontology Lookup Service
- **Smart display**: Selected terms show as "label (ID)" for readability

## Field Configuration

### Basic Ontology Field

```yaml
fields:
  - name: organism
    type: ontology_term
    description: Scientific name of the organism
```

This creates an input that searches across all ontologies in OLS4.

### Scoped to Specific Ontologies

Use `ontologies` to restrict searches to specific ontology IDs:

```yaml
fields:
  # Single ontology
  - name: organism
    type: ontology_term
    ontologies: ["ncbitaxon"]
    description: Organism from NCBI Taxonomy

  # Multiple ontologies
  - name: trait
    type: ontology_term
    ontologies: ["pato", "to"]
    description: Trait from PATO or Trait Ontology
```

Common ontology IDs:

| ID | Ontology |
|----|----------|
| `ncbitaxon` | NCBI Taxonomy (organisms) |
| `pato` | Phenotype and Trait Ontology |
| `envo` | Environment Ontology |
| `go` | Gene Ontology |
| `obi` | Ontology for Biomedical Investigations |
| `po` | Plant Ontology |
| `chebi` | Chemical Entities of Biological Interest |
| `uo` | Units of Measurement Ontology |
| `co_321` | Crop Ontology - Wheat traits |
| `agro` | Agronomy Ontology |
| `peco` | Plant Experimental Conditions Ontology |

Browse all available ontologies at [OLS4 Ontologies](https://www.ebi.ac.uk/ols4/ontologies). The lowercase ontology ID shown in the URL (e.g., `ncbitaxon` from `/ols4/ontologies/ncbitaxon`) is the value to use in the `ontologies` field.

## User Interface

### Autocomplete

When typing in an ontology term field:

1. Start typing (minimum 1 character)
2. Suggestions appear after 300ms debounce
3. Use arrow keys to navigate
4. Press Enter or click to select
5. Press Escape to dismiss

Each suggestion shows:
- Term ID (e.g., `PATO:0000001`)
- Label (e.g., "quality")
- Source ontology
- Description (truncated)

### Display Format

After selection, terms display as **"label (ID)"** for readability:

- `centimeter (UO:0000015)` instead of `UO:0000015`
- `temperature (PATO:0000146)` instead of `PATO:0000146`

The underlying data stores only the ID for interoperability.

### Where it is offered

Every input that holds an `ontology_term` field has the lookup: the field in an entity's form, a cell of the main table, and a cell of a table under **Related Entities**. In a table cell, press **Tab** or click the search button in the cell; the chosen term is saved to that row.

The suggestions are drawn over the page, below the input, or above it when the window has more room there. In a table they are not cut off by the table's edge: in the last row of a table under **Related Entities** the list of matching records was hidden by the table, so nothing could be seen or clicked.

### Modal Search

For more detailed browsing:

1. Press **Tab** when the input is focused, or
2. Click the search button (magnifying glass icon)

The modal provides:
- Full-text search across term labels and descriptions
- Multi-select capability
- Chip display of selected terms
- Detailed term information

### When nothing is found

Every lookup ends with something on screen: matches, a statement that nothing matched, or a statement that the search failed. It never closes or goes blank without saying why.

- **No match:** the message repeats the query and names the scope searched, e.g. `No terms found for "tomato" in NCBITaxon` or `No Study matches "tomato"`. A field restricted to one ontology searches only that ontology, so a common name that ontology does not carry finds nothing; the scope in the message shows which field you are in. NCBITaxon, for example, finds *Solanum lycopersicum* but not "tomato".
- **Source not asked:** when OLS or another source could not answer, the message says `Not searched` and names it, so an outage is not read as an empty result. After OLS fails to answer once, metaseed does not ask it again for a minute: searches, term checks and the Validate button report *not searched* or *not checked* at once during that minute, then ask again.
- **Request failed:** the lookup says the search failed instead of closing.

This applies to the ontology search, the inline suggestions of a field that references another entity, and the search dialog of such a field.

## API Endpoint

The lookup uses the `/api/ontology/search` endpoint:

```
GET /api/ontology/search?q=temperature&ontology=pato
```

**Parameters:**
- `q` (required): Search query
- `ontology` (optional): Ontology ID(s) to filter results (comma-separated)

**Response:**
```json
{
  "results": [
    {
      "value": "PATO:0000146",
      "label": "temperature",
      "description": "A physical quality...",
      "ontology": "PATO"
    }
  ]
}
```

## Profile Configuration

Define available ontologies in your profile's `ontologies` section:

```yaml
spec_version: "0.4"
name: my-profile
version: "1.0"

ontologies:
  PATO:
    name: Phenotype and Trait Ontology
    uri: http://purl.obolibrary.org/obo/pato.owl
    ols_id: pato
  ENVO:
    name: Environment Ontology
    uri: http://purl.obolibrary.org/obo/envo.owl
    ols_id: envo

entities:
  Sample:
    fields:
      - name: quality
        type: ontology_term
        ontologies: ["pato"]
      - name: environment
        type: ontology_term
        ontologies: ["envo"]
```

The `ols_id` field maps to the OLS4 ontology identifier used for API queries.

## HTML/CSS Classes

For developers extending the UI:

| Class | Purpose |
|-------|---------|
| `lookup-input` | Enables autocomplete behavior |
| `ontology-lookup-btn` | Search button that opens modal |
| `autocomplete-dropdown` | Suggestion dropdown container |
| `ontology-autocomplete` | Ontology-specific dropdown styling |

Data attributes:
- `data-lookup-type="ontology"` - Identifies ontology lookup
- `data-ontologies="pato,envo"` - Scopes to specific ontologies (comma-separated)

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| Tab | Select highlighted item (when dropdown visible) |
| Tab | In a field naming another record that holds text, with no dropdown shown yet: keep the text and move to the next field |
| Tab | Otherwise, in an empty field or an ontology field: open search modal |
| Enter | Select highlighted item |
| Escape | Close dropdown or modal |
| Arrow Up/Down | Navigate suggestions |

## See Also

- [Schema Specification](../api/schema-specs.md) - Field type reference
- [OLS4 Ontologies Browser](https://www.ebi.ac.uk/ols4/ontologies) - Browse all available ontologies
- [OLS4 API Documentation](https://www.ebi.ac.uk/ols4/docs/api) - OLS4 REST API reference
