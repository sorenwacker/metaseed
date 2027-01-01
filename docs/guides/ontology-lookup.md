# Ontology Term Lookup

Metaseed provides integrated ontology term lookup using the OLS4 (Ontology Lookup Service) API. This enables users to search and select standardized ontology terms when editing metadata.

## Overview

Fields with `type: ontology_term` automatically get:

- **Search dialog**: **Tab** in the field, or its search button, searches for the text typed in the field among the field's ontologies
- **OLS4 integration**: Real-time queries to the EBI Ontology Lookup Service
- **Label and identifier**: a term chosen in a table cell shows as "label (ID)"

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

### Searching for a term

An ontology field does not suggest terms as you type; the suggestions were taken out to keep the form uncluttered. To find a term:

1. Type a word or a term's label in the field, for example *leaf*.
2. Press **Tab**, or press the search button beside the field.
3. The search dialog opens with the typed text as its query, restricted to the field's ontologies, which its title names (*Search Ontology: PO*). Each result shows the term's identifier, its label, its ontology and the start of its description.
4. Press **+** on a term. A field that holds one term takes it and the dialog closes; a field that holds several adds it to the chosen terms above the results, and **Done** writes them to the field.

A field that already holds a term identifier (`PO:0025034`) opens the dialog with that term among the chosen ones and an empty search box. Text that is not an identifier was shown there as a chosen term, beside an empty search box.

Fields that name another record (a sample's *Input*) do suggest names as you type: the matching names appear below the field after 300 ms, the arrow keys move between them, and Enter or a click takes one.

### Display Format

The field stores the term's identifier (`UO:0000015`), and the form shows it. In a table cell, a term chosen in the search dialog is shown as **label (ID)**, `centimeter (UO:0000015)`, until the table is drawn again; the cell still stores only the identifier.

### Where it is offered

Every input that holds an `ontology_term` field has the lookup: the field in an entity's form, a cell of the main table, and a cell of a table under **Related Entities**. In a table cell, press **Tab** or click the search button in the cell; the chosen term is saved to that row.

The suggestions are drawn over the page, below the input, or above it when the window has more room there. In a table they are not cut off by the table's edge: in the last row of a table under **Related Entities** the list of matching records was hidden by the table, so nothing could be seen or clicked.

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
| Tab | Otherwise, in an empty field or an ontology field: open the search dialog, searching for the field's text when it is not a term identifier |
| Enter | Select highlighted item |
| Escape | Close dropdown or modal |
| Arrow Up/Down | Navigate suggestions |

## See Also

- [Schema Specification](../api/schema-specs.md) - Field type reference
- [OLS4 Ontologies Browser](https://www.ebi.ac.uk/ols4/ontologies) - Browse all available ontologies
- [OLS4 API Documentation](https://www.ebi.ac.uk/ols4/docs/api) - OLS4 REST API reference
