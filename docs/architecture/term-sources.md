# Term sources

Where an ontology term is looked up is a question with more than one answer. OLS4 is the default and covers most of what the shipped profiles name, but it is not complete and it is not always reachable:

- OLS4 hosts `to` but not `co_321`, which MIAPPE names beside it. Asked about a Crop Ontology term, OLS answers "no such term" — about a vocabulary it does not carry.
- A consortium's own list exists nowhere public.
- A SEEK instance's controlled vocabularies are local to that instance by construction.
- A laptop in a glasshouse has no network, and work must continue.

So OLS is one adapter. A term source is anything that can answer the same questions, and the application asks a router rather than a service.

## The port

`metaseed.services.term_check.TermSource` is the interface an adapter implements:

| Method | Answers |
| --- | --- |
| `get_term_sync(term_id)` | The term, or `None` when this source does not have it. Raise to say it could not be asked — `None` is an answer about the term, not about the service |
| `has_ontology_sync(ontology_id)` | Whether this source carries that ontology; `None` when it cannot say |
| `search_sync(query, ontology, limit)` | Matching terms, for a picker. Optional |
| `is_within_sync(term_id, ancestor)` | Whether the term sits beneath that one. Optional |
| `capabilities()` | What the source says about itself, before it is asked. Optional |

`has_ontology_sync` is what makes a missing term interpretable. Without it, "not found" and "not carried" are the same answer, and every Crop Ontology term reads as invalid.

## Adapters in the box

| Adapter | Module | Carries |
| --- | --- | --- |
| `OntologyService` | `services.ontology` | OLS4, cached and rate limited |
| `LocalVocabulary` | `services.local_terms` | One vocabulary as a JSON file |
| `VocabularyStore` | `services.local_terms` | A directory of them, layered |

A term is written as a CURIE (`PO:0009005`), an underscored id (`NCBITaxon_3702`, `CO_321_0000123`) or an OBO PURL (`http://purl.obolibrary.org/obo/PO_0009005`). `term_check.ontology_of` reads its ontology and `term_check.obo_iri` its IRI; `OntologyService` asks OLS with both, so the prefix the check accepts is the ontology OLS is asked about. The service once read the prefix itself, took `http` from a PURL, asked OLS about a term that does not exist and reported a valid value as not a term of its ontology (#680).

An adapter is not required to live in metaseed. Anything with those methods can be one of a router's sources — an AgroPortal client, a SEEK instance's vocabularies, a lab's internal service.

### When OLS does not answer

Every request `OntologyService` makes goes through one method, `_get`: the rate limit, the request and the outage window live there. When a request cannot be made (a refused connection, a timeout, a dropped read) or OLS answers with a server error, the service stops asking for `OUTAGE_SECONDS` (60): every lookup in that window raises at once, without a request and without taking a place in the rate limit, so it is reported as *not checked*. Before #773 each lookup asked again. Validate on a dataset naming 30 terms sent 30 failing requests on every click, past 60 in a minute the rate limiter held every lookup in the process (the term picker's too), and against a slow OLS each term waited up to 30 seconds. The first request after the window asks again.

The outage is logged once, by `_get`, as it opens the window; a lookup inside the window logs nothing. The router and the term check log a `TermSourceUnavailableError` from any source at debug level only, because the source reports its own outage; any other exception from a source is a broken source and stays a warning with its traceback, every time (#620). Before #910 every lookup in the window logged three warnings, two of them with a traceback: **Validate** on 916 samples naming two taxa wrote 1.9 MB of log, and on a server whose root logger renders tracebacks with highlighted source, as the MCP SDK's handler does, it took 55 seconds instead of 2.

## The router

`metaseed.services.terms.get_term_source()` returns the `TermRouter` the application asks. Its rule:

1. If a source claims the ontology a term id names (`has_ontology_sync` returns `True`), that source is **authoritative** for it. A term missing there is missing, and no other source is asked — otherwise a local vocabulary that deliberately narrows a public ontology would be silently widened again by the public one.
2. Being authoritative applies to an answer, not to a failure. A claimant that could not be reached has not spoken, so the remaining sources are asked.
3. Otherwise every source is asked in order, and the first answer wins.
4. When no source answered and at least one could not be asked, the router raises `TermSourceUnavailableError`. It does not return `None`: `None` means *asked, and it is not there*, and acting on that reports the user's value as wrong because a service was down. The check turns the exception into *not checked* — never invalid.
5. A search follows the same rule. A source that cannot be reached is skipped and the others answer; when none of them returned a hit and at least one could not be asked, the search raises `TermSourceUnavailableError` instead of returning an empty list, because an empty list means *nothing matches*. The term picker and the MCP search tools report this as *not searched*.
6. Listing the ontologies follows it too: a source whose listing fails raises `TermSourceUnavailableError` from the router, whatever the source raised.

The `metaseed ontology` commands (`term`, `search`, `suggest`, `list`) share one rule for these: `TermSourceUnavailableError` exits with code 4 (*not checked*, which says nothing about the input), and a configuration with no source that can answer exits with code 3. Before #704 `term` exited with code 2, telling a script the term id was wrong, and `list` exited with code 0.

Order is composition, not preference given at each call: local vocabularies are registered ahead of OLS, so offline work resolves without a network round trip.

### From verdict to finding

`check_term` answers with a verdict: valid, invalid, or *not checked*. One function, `metaseed.validators.term_finding.term_finding`, turns a verdict into a `ValidationError`, and every validator that checks terms uses it — the dataset validator (rule `ontology_term`) and the export CV checks `validate_cv_terms` (rule `cv_compliance`):

- an invalid value is an error of kind `value`, under the validator's rule;
- a value that could not be checked is a finding of kind `not_checked`, under the rule with `_not_checked` appended. Its `blocks` is false: it says how much of the data went unverified, and it does not make the data wrong;
- a valid value is no finding.

The dataset validator lists the *not checked* findings among its warnings. `metaseed validate` lists them under "Not checked" and does not fail on them alone. Before #702 the export CV checks dropped them, so during an OLS outage a PRIDE or MetaboLights dataset was reported compliant when none of its accessions had been checked.

### Who holds the router

`get_term_source()` builds the configured router (local vocabularies, then OLS) once per process and returns the same one after that, together with its OLS client (`get_ontology_service()`), so the OLS cache and rate limiter apply to everything the process asks. It is called where an application is composed, and the router is passed from there:

- the web interface: `create_app(term_source=...)` keeps it on `app.state.term_source`, and its routes and plugin routes use that;
- the MCP server: `MCPContext.term_source`, which the ontology tools use;
- the command line: each `metaseed ontology` command;
- the library entry points a person calls without composing anything: `DatasetValidator(term_source=None)`, `validate_ontology_term`, `validate_cv_terms` and an entity helper's `validate()`.

`check_term` and `check_entity_terms` take the source from their caller and look nothing up. A host with sources of its own builds a `TermRouter` and passes it to `create_app` or `MCPContext`:

```python
from metaseed.services.terms import TermRouter, get_term_source

router = TermRouter(sources=[my_adapter, *get_term_source().sources])
app = create_app(term_source=router)
```

The router was once kept in a context variable. A web request runs in a copy of the server's context, so each request built a new router and a new OLS client, and the cache and rate limit never applied (#697). `tests/test_ui/test_the_term_sources_live_as_long_as_the_app.py` fails when a module outside the composers above calls `get_term_source()`.

## Searching by identifier

OLS searches term names, so typing a taxon's number found organisms with that number in their name (`3702` found *Bradyrhizobium sp. LCM 3702*, not *Arabidopsis thaliana*). When the text looks like an identifier, `OntologyService.search_sync` also asks OLS by the identifier fields (`obo_id`, `short_form`) and lists the term whose identifier is exactly that first, followed by the name matches. An identifier is a number, `PREFIX:number`, `PREFIX_number` or the term's OBO IRI; a bare number is read within the ontology the search is scoped to, so `3702` in an NCBITaxon field finds `NCBITaxon:3702`.

## Scoping to a branch

`ontologies:` says which ontologies a field takes. It cannot say *which part* of
one, so a column meant for a technology type accepts any term in the ontology —
and a profile built from a single domain ontology cannot distinguish its columns
at all (#229).

`within` names the term whose descendants are the valid values:

```yaml
- name: technology_type
  type: ontology_term
  ontologies: [jerm]
  within: JERM:00025        # only terms beneath Technology type
  ontology_term: JERM:00025 # unchanged: what the column means
```

The two keys are different questions. `ontology_term` says what the column
*means*; `within` says what may go in it.

A source that cannot restrict to a subtree is **skipped** for that query rather
than allowed to answer unrestricted — handing a whole ontology to a column that
asked for one branch is precisely what the restriction exists to prevent. A flat
local vocabulary has no hierarchy, so it does not serve branch-scoped queries.

`within` constrains validation as well as the picker. A rule that narrows what a
column may hold, enforced only where values are *offered*, is a rule anyone can
walk around by typing or importing — so the check asks the same question the
picker does:

| Method | Answers |
| --- | --- |
| `is_within_sync(term_id, ancestor)` | Whether the term sits beneath that one; `None` when this source cannot say |

The third answer is what keeps this honest. A flat vocabulary has no parents to
walk and a service that did not respond has not said no; both report **not
checked**, and only a source that can see the hierarchy and looked may call a
value wrong. A term is within itself: "within this branch" reads inclusively.

`OntologyService` answers from OLS4's `hierarchicalAncestors` endpoint — the
same relation `childrenOf` scopes the picker by, so the two cannot disagree
about what the branch contains. Two readings of an OLS answer matter:

- **200 with no ancestors is not proof of anything.** OLS returns exactly that
  both for a term it does not carry — every `CO_715` value, since it does not
  host that ontology — and for one genuinely at the top of its tree. The two are
  indistinguishable from here, so neither is called wrong.
- **A truncated page is not an answer either.** If the ancestor list runs past
  one page and the branch root was not on it, the result is *not checked*, not
  "not beneath".

The measured effect on shipped data was nothing: two fields declare `within` —
`Event.event_accession_number` in miappe 1.1 and 1.2 — and no shipped example
populates either. When one is populated with a Crop Ontology term, the answer is
*not checked* rather than a pass, because OLS does not carry CO_715 and no local
vocabulary for it ships. That is the honest report, and it is what a local
`co_715` vocabulary would change.

## What a source says about itself

`capabilities()` returns a `SourceCapabilities`: a name, whether the source can serve *interactive* lookup, how expensive it is to materialise, and a note.

**Latency is a correctness property here, not a quality of service.** A picker is a person waiting at a keyboard; plan07 measured OLS answering PO in 51 seconds and PATO in 32, against 20-55 ms from a local store. At that speed the feature is not slow, it is unusable — while looking fully implemented, because nothing in the system could tell the difference. So a source declares it, and `search_sync(..., interactive=True)` leaves out the ones that cannot serve a picker. Validation asks with it off: a slow source is still exactly the right thing to ask whether a term exists.

**Silence means "as good as it has always been".** An adapter that implements nothing here is read as interactive with its cost unstated. A default that disabled the picker for every existing installation would be a worse answer than the problem.

**A skip is reported.** `TermRouter.not_interactive()` names the sources a picker left out, and `/api/ontology/search` returns them as `not_asked` for the dialog to show. A shorter list of results is otherwise indistinguishable from there being less to find, which is the same silent-degradation failure the router's three-outcome checking exists to prevent.

**Cost is declared, not acted on here.** `Materialisation` is `none` (a remote service holds nothing), `cheap`, `large`, or `unknown`. metaseed materialises nothing, so it skips nothing on this basis and no code here branches on it; the declaration exists so a consumer that *does* import ontologies — GAZ is around 180 MB, ChEBI and NCBITaxon the same class — reads one interface instead of inventing its own. `TermRouter.capabilities()` reports the worst case it holds, because a consumer deciding whether to materialise needs that rather than an average.

## Local vocabularies

A vocabulary is a JSON file, kept apart from the specifications that use it:

```json
{
  "ontology": "co_321",
  "terms": {"CO_321:0000123": "plant height", "CO_321:0000456": "grain yield"}
}
```

A specification names an ontology and says nothing about where its terms come from:

```yaml
- name: trait_accession_number
  type: ontology_term
  ontologies: ["to", "co_321"]
```

That separation is deliberate. One vocabulary serves many specifications, it is versioned on its own, and updating it does not mean editing every profile that uses it.

### Extending one

Several files may declare the same ontology. They layer in filename order, later terms winning, and each term remembers which file supplied it:

```
vocabularies/
  co_321.10-snapshot.json     # the public snapshot
  co_321.20-consortium.json   # terms this project adds
```

Neither file has to be edited to accommodate the other, which is the point: a project extends a vocabulary someone else maintains without forking it, and `VocabularyStore.source_of(term_id)` says which file an answer came from.

`METASEED_VOCABULARIES` names the directory to load at startup. Unset, or pointing nowhere, means no local vocabularies and OLS alone — which is the behaviour that existed before this.

## The gate

`tests/test_term_sources_are_adapters.py` fails when a module reaches for OLS directly instead of asking the router — importing `get_ontology_service`, or calling OLS4's HTTP API — outside the adapter boundary. The rule is that OLS is one mechanism; the gate is what keeps it one.

The adapter (`metaseed.services.ontology`) is the only module that speaks OLS4's HTTP API; there is no exemption. The MCP tools answer from the router their context holds, including `get_ontology_term`, whose answer carries what the adapter reads from OLS (definition, synonyms, `is_obsolete`, the OBO namespace), and `list_ontologies`, which asks the router's `list_ontologies_sync`. The tool module once kept an OLS client of its own for those two: it ignored `METASEED_OLS_BASE_URL`, the cache and the rate limiter, asked OLS a second time for a term the router had already fetched, and reported a rate-limited OLS (HTTP 429) as "Term not found" (#700).
