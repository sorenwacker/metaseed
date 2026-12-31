# Publishing to FAIRDOM-SEEK

Metaseed can set up a [FAIRDOM-SEEK](https://seek4science.org/) instance from a
profile and push a dataset into it, over SEEK's API. This guide is the
task-oriented walkthrough; for the RDF format and the Python entry points see
[SEEK Export](../architecture/seek-export.md).

## What the export produces

A profile and a dataset map onto SEEK in two separate ways, because SEEK treats
them differently:

| From your profile / dataset | Becomes in SEEK | How |
|-----------------------------|-----------------|-----|
| Entities that map to a JERM `Sample` (by SEEK role, or by name) | **Sample Types** and their **Controlled Vocabularies** | API — the *Provision* button |
| The entities of a loaded dataset | **Investigations, Studies, Assays, Samples** | API — the *Sync* button |
| Fields on Investigation / Study / Assay | **Extended Metadata** | Manual — a file a SEEK admin uploads |

The split is SEEK's, not metaseed's: SEEK only lets an administrator create
Extended Metadata Types, and not over its API, so that part cannot be
self-service.

## One-time setup

The SEEK page is hidden until the adapter is enabled and pointed at an instance.

1. Install the extra: `pip install 'metaseed[seek]'` (it needs `httpx`; the page
   says so if it is missing).
2. Open **Settings → Plugins**, enable **SEEK**, and set:
   - **URL** — your SEEK instance, e.g. `http://localhost:3000` (required).
   - **API key** — a SEEK personal access token (optional, but *Provision* and
     *Sync* are disabled without it, since both write to SEEK).
3. Click **Check connection**. metaseed asks the instance for the projects the
   key can see, then for the account the key belongs to, and reports one of:
   connected as that account with the number of visible projects; connected
   without a key (public data only); the key was not recognised; the host
   cannot be resolved; nothing answered at the host; the key was rejected
   (HTTP 401/403); the instance is down (HTTP 5xx); or the URL is not a SEEK
   API root (HTTP 404). Each message names the cause, so a wrong hostname is
   not reported as a bad key. SEEK answers a request with a key it does not
   know as if it had no key, still showing its public projects; asking for the
   key's account is what tells a mistyped or expired key apart (#653). The
   check reads only; it writes nothing to SEEK.
4. Pick the **Project** from the list the check returned and save it. The
   form answers *Saved.* and keeps the list, since saving a project runs the
   check again, and the project's name is stored with its id: the Plugins
   page names the saved project from then on, also after a reload, where it
   showed only the id. Every SEEK resource metaseed creates belongs
   to this project. The SEEK page
   preselects it; you can still override it there for a single action.
   `metaseed seek provision` and `metaseed seek sync` take `--project` for the
   same override. Without one, both the page and the CLI use the saved project,
   and without a saved project the instance's first project.

## The workflow

Open the **FAIRDOM-SEEK** page with **FAIRDOM-SEEK →** in the open dataset's
toolbar, or with **Open “FAIRDOM-SEEK”** on the Plugins page. It has two
numbered steps and a file-export fallback.

### 1 · Configure the model in SEEK

Choose the profile, listed by its display name as under **+ New Dataset**, and its version, and click **Set up Sample Types →**. This creates its Controlled
Vocabularies and Sample Types in the selected **Project** — a project *on your
SEEK server*, which every SEEK resource must belong to. The project saved on the
Plugins page is preselected. If the project list is empty, the page shows the
same diagnosis as **Check connection** on the Plugins page. Re-running is safe: it
reuses what already exists rather than duplicating it. A profile that needs nothing
created before a push, such as *SEEK-ready template (ISA)* 5.0, whose one fixed list of
values is SEEK's own assay class, is answered with *Nothing to set up*, not with a
count of zero.

Each vocabulary term carries the ontology IRI the configured term sources (OLS and any local vocabularies) give its label in the field's ontology; a term no source names is created with its label only. `metaseed seek provision` runs the same step through the same function, so a terminal run creates the same vocabularies as the button. A vocabulary of that title already on the instance is reused as it is, so the first run fixes its terms (#805).

This step needs no loaded dataset — it describes a *profile*, so you can
provision before you have built anything. The page keeps the profile and
version you chose after the action, so the preview and the Extended Metadata
download below it refer to what you just provisioned, not to the loaded
dataset's profile.

#### Browse what will be created first

Below the profile chooser, **What this will create in SEEK** shows the model the
selected profile and version project onto, before anything is written:

- **Sample Types** — each entity that becomes a SEEK Sample Type, expandable to
  its columns (name, type, and whether it is a controlled vocabulary). This is
  read from the same plan *Provision* executes, so it cannot drift from what is
  created.
- **Extended Metadata** — the custom fields the Investigation, Study and Assay
  records carry. SEEK's own record fields (title, description, a Study's
  experimentalists, an Assay's class, type and tags) and the nested structure
  are not listed, because they are not Extended Metadata.

The panel refreshes when you change the profile or version, and never writes to
SEEK — it is there to check a profile maps the way you expect before you
provision or sync.

A profile or version this server does not have, such as a version removed while the page was open, is answered with *Unknown profile requested.* by every download and **Check SEEK** on the page: the ISA Templates, the model .ttl and the Extended Metadata files. Reload the page to choose from the versions it has (#823).

#### Install the ISA Templates (one admin step per profile)

SEEK's ISA-JSON exporter reads each Sample Type's ISA **Template**, and
Templates can only be installed by a SEEK administrator — not over the API. The
page's **Download ISA Templates (.json) →** button produces the file for the
selected profile and version, named with both (`cropxr-combined-isa-templates_3_0_0.json`), so downloads of two versions do not overwrite each other; a SEEK admin uploads it under **Server admin →
Enable/disable features → Add default Templates** (`/templates/default_templates`), where it runs as a background
job. SEEK 1.18 has no upload entry under its **Templates** menu. The button appears only while *Compliance with ISA-JSON schemas* is enabled
on that page. Re-uploading is safe: existing Templates are kept.

The file holds every Template the sync looks up, in chain order and, within one level, in the order the profile declares its entities, so two downloads of the same profile are byte-identical and a drift check against a fresh download reports only real changes. For a profile whose entities name installed Templates (below), that is one Template per such entity, plus the generated `<profile> assay - data file (<version>)` only when an Assay entity declares no template-bound data-file entity. SEEK gives every assay that is not an assay stream a Sample Type ("The assay is missing a sample type"). An Assay record with nothing under it gets an empty Sample Type of the data-file template its Assay entity declares; not of a material template, because SEEK's ISA-JSON export fails on an assay whose material Sample Type holds no samples ("There are no samples in ..."), while an empty data-file type exports as no data files. A profile whose every Assay declares a data-file template therefore needs no generated one, and the file holds only Templates the profile names; it uploads unchanged through *Add default Templates*. The page names the generated Template, when there is one, below the list of Sample Types (#544).

SEEK links each Controlled Vocabulary column of an uploaded Template to the vocabulary titled like the column: *Add default Templates* reuses an instance vocabulary of that title whatever terms it holds (`find_by(title:)`, which sets no order; Check SEEK compares the oldest), and creates one from the column's terms only when none exists. The file has no field that names another vocabulary. On one instance, every Template column of one name therefore shares one vocabulary. The download, `metaseed seek isa-templates` and the page refuse a profile in which two template columns share a name but list different terms, naming both columns and their terms, and `metaseed spec validate` warns of it; rename one of the columns. *Sync* is not refused, since Templates installed another way can link each column to its own vocabulary. Terms in another order are the same vocabulary. Before uploading, **Check SEEK** beside the download lists every column whose title names a vocabulary on the connected instance with other terms, with both term lists, since SEEK would install the column with the instance's terms (#521).

**Check SEEK** beside the download names, for each Template in the file, whether the connected SEEK has it installed, with its id, so you can tell before pushing whether the administrator's step is still to do.

For an installed Template it also names the columns the profile has and the Template lacks, and then the check is not marked as passed. That happens when the profile was changed after its Templates were installed: SEEK keeps an installed Template when the file is uploaded again, so the push would create the new column without the Template's link, and SEEK's ISA-JSON export, which reads the Template, would leave it out. A change to a profile whose Templates are installed therefore needs a new version: raise **Version** in the Spec Builder, then download and install that version's Templates, whose titles end in the new version.

Without this step, *Sync* stops before creating anything and names every missing Template
(e.g. `no ISA Template titled '<profile> study source (<version>)'`), with where an administrator installs it. It looks up each Template the dataset's records need first, so a missing one leaves no Investigation or Sample Type behind on the instance. One upload per
profile and version is enough; every later sync reuses the installed Templates.

Every check that can refuse a push runs before *Sync* writes anything: records without a title, Template problems, Templates several installed Templates share, missing Templates, and a column whose `seek_controlled_vocab` names a vocabulary the instance does not have (`no Controlled Vocabulary titled '<title>'`; installing the Template that defines the vocabulary creates it). A refused push leaves nothing on the instance, not even the placeholder Sample Type (#789).

Each Template's title ends in the profile version, `<profile> <level> (<version>)`, because SEEK lists a Template's version only on its web page, not through its API, and does not let anyone delete a Template that *Add default Templates* installed. With the version in the title, installing a corrected version of a profile's Templates adds new titles next to the old ones, and the sync finds the ones for the dataset's profile version. Templates installed from a download made before the version was in the title keep working: where `<profile> <level> (<version>)` is not installed, the sync uses `<profile> <level>`.

A title the sync looks up must belong to one Template. Where several Templates carry it (an older download installed twice, or two installed Templates of the same name that a profile names with `seek: {template: ...}`), *Sync* stops before creating anything and names the title and the Template ids; it does not choose one. Rename all but one in SEEK (**Templates → Edit**), for example by adding the version they belong to.

#### Install the Extended Metadata Types (one admin step per profile)

A Study or Assay entity that names a type (`seek: {extended_metadata: <title>}`) sends its fields to SEEK as that Extended Metadata Type, and a prefix group of its fields fills a nested type. Only a SEEK administrator can create these types. SEEK 1.18 offers two routes, and the SEEK page offers both: one JSON file per type, which keeps the profile's types, vocabularies and nested types but takes two upload rounds, and one FAIR Data Station file, which takes one upload but builds a flat model (below).

The JSON route uploads one file per type under **Server administration → Extended Metadata Types → New**, on the *JSON file* tab. SEEK requires the file to name each vocabulary and each nested type by its id on that instance, so a type's file can only be built once the nested types it links exist there, and the SEEK page builds the files for the connected instance in two rounds:

1. **Set up Controlled Vocabularies** (or **Set up Sample Types**) in step 1 also creates the vocabularies the types use.
2. Under **Extended Metadata Types**, press **Check SEEK**. The list shows every type the profile needs, nested types first, each with its upload round and marked *installed* (with its id on the instance), *ready* (with a download), or *waiting* (naming the vocabulary or nested type that must exist first).
3. Round 1: download each *ready* file and upload it in SEEK. These are the nested types and the types that link none.
4. Round 2: press **Check SEEK** again. The Study and Assay types that link a nested type become *ready*, their files carrying the ids of the nested types just installed; download and upload them.

Each file name starts with its round (`1-nested_location.json`, `2-cropxr_combined_study_3_0_0.json`), so a set of files handed from the person who downloads to the administrator who uploads sorts in upload order. A round-2 file is offered only after round 1 is installed on the connected SEEK, because it carries the ids round 1 received there.

`metaseed seek extended-metadata -p <profile> -v <version> -o <dir>` does the same from the command line: it writes the *ready* files to `<dir>`, one per type, under the same names, and lists the others with their state.

A type holds the entity's fields that become SEEK attributes and are not the record's own (title, description, a Study's experimentalists, an Assay's class, type and tags): the fields the sync fills. The record's own fields go on the record: the sync creates a Study with its title, description and experimentalists, and an Assay with its title and description, then sets the Assay's tags, which SEEK's ISA Assay form does not take, through the API. A field in a prefix group (`seek.extended_metadata_groups: {access: data_access_protocol}`) goes into the nested type under its name without the prefix (`access_commercial_use` becomes `commercial_use`), and the type links the nested type through an attribute named after the group's value. The nested type's title is that name without a trailing `_m` (`location_m` links a type titled `location`). A field's own SEEK attribute type (`seek_attribute_type: Text`) is kept. A vocabulary is titled by the field's `seek_controlled_vocab`, else `<profile> <Entity>.<field>`; fields naming one vocabulary must list the same terms, and the page refuses a profile where they do not. An entity whose fields would fill a type but that names none gets no type, and the list names it, because the sync fills no type for it either.

SEEK's API lists no nested types, and installing several versions of a model leaves several nested types of one title (`data_access_protocol`) with different attributes. A nested type therefore counts as installed only when a type on the instance has its title and the same attributes (titles, attribute types, vocabularies, linked types), found by reading every type of the instance by id, since SEEK's index leaves nested types out (several at a time, so the check takes about a second for sixty types); a vocabulary counts when one has its title and the same terms, in any order, since the order only orders SEEK's display (#546). A Study or Assay type counts as installed by the same rule: its title and the same attributes, the nested types it links included. A type of that title with other attributes, uploaded from a file of an earlier model version or before a nested type was replaced, is not counted; the list names its id beside the *ready* download. Where several types carry the title, the sync fills the one that matches. Where none matches, it fills the newest of that title, as before, and lists each value the type has no attribute for under *Values not sent* (below).

#### Or create flat types from one FAIR Data Station file

The FAIR Data Station route creates the types in one upload. Below the JSON route, **Download Extended Metadata (.ttl) →** gives the profile's model as FAIR Data Station Turtle; a SEEK administrator uploads it under **Server administration → Extended Metadata Types → New**, on the *FAIR Data Station RDF file* tab, and confirms the types SEEK previews. SEEK shows that tab only when an administrator has enabled *FAIR Data Station* under *Enable/disable features* (which needs *ISA* and *Observation Units*, see [Required SEEK settings](../architecture/seek-export.md#required-seek-settings)).

SEEK builds the types itself, from the file, and they are not the profile's:

- one type per ISA level with fields, titled by SEEK `FDS <Level> - <profile> <version>` (`FDS Study - cropxr-combined 3.0.0`, `FDS Assay - cropxr-combined 3.0.0`), not with the titles the profile names;
- one Assay type for every Assay entity of the profile, holding the fields of all of them (for `cropxr-combined` 3.0.0, 23 attributes for five assay kinds);
- every attribute a String, whatever the field's type: no Controlled Vocabularies and no nested types; a prefix group's fields are attributes under their full names (`site_latitude`). SEEK stores a value of any type there as the text the sync sends: an integer `12` as `12`, a float `1.5` as `1.5`, a boolean as `true` or `false`, the spelling SEEK's own Boolean attributes read (measured on SEEK 1.18.3, #594).

SEEK identifies such a type by its attributes, not by its title. Each attribute carries the property IRI of its field from the file as its PID. A field's property IRI is its `ontology_term` when that term is a full IRI, or a CURIE whose prefix the profile declares under `ontologies` with a `uri`: the term states what the field means, and two profiles that share it share a type on purpose. A term two differently named fields of the profile share is not used, since SEEK would read both fields' values as one attribute. Every other field gets an IRI in the profile's own namespace, its LinkML schema id with the field name as fragment: `urn:metaseed:profile:<profile>:<version>#<field name>`, the name percent-encoded. SEEK labels an attribute by its PID's fragment, so the Sample Type pages show `plot_count`, not the whole IRI. Two profiles, or two versions of one, therefore never share a type through a field name alone. No shipped profile declares a namespace for its terms, so all their fields take the second form (#609). Up to metaseed 0.82 every property IRI was `http://schema.org/<field name>`, which schema.org does not define for most names and which made two unrelated profiles with a field of the same name one type in SEEK; a type uploaded with those IRIs is not reused by a new upload, and the sync still finds it by its title as described below. When a type of the same level with exactly those PIDs is already installed, built for another profile or version or renamed in the preview, SEEK previews no new type: it shows *Found 1 existing matching Extended Metadata Type* with that type's title, and creates nothing. The preview's title field can also be edited before the types are created. The title is a label.

The sync uses these types, and finds them as SEEK does. For a Study or Assay entity whose own type title is not on the instance, it fills the type of the entity's level whose attribute PIDs are exactly those the profile's file gives that level, whatever the type's title; of several, the one titled `FDS <Level> - <profile> <version>`, else the newest. Where no type has those PIDs, it fills the type of that title, if there is one (a type uploaded from an earlier version of the file), and lists each value it has no attribute for under *Values not sent*. Values go by field name, a prefix group's fields under their full names. **Check SEEK** under *Extended Metadata Types* names, for each level, the FAIR Data Station type the sync fills, with its title and id, and whether it was found by its attributes or by its title (#607). Once a type of the entity's own title is installed, the sync fills that one instead.

#### Profiles for an instance whose templates are already installed

If the SEEK instance already has the ISA Templates and Extended Metadata Types
your model needs (the CropXR instances do), the profile attaches to them by
name instead of provisioning its own: each Sample-role entity declares
`seek: {template: "<installed template title>"}` and tags its fields with the
ISA tags that template uses (`isa_tag: source | sample | other_material |
data_file | input | protocol | parameter_value | …`); the entity's level in the
chain follows from its title tag, its predecessor is named in its `Input`
field. A Study or Assay entity declares `seek: {extended_metadata: "<installed
type title>"}`, with `extended_metadata_groups: {site: location}` for a nested
fragment the profile flattened into `site_*` fields. The `cropxr-phenotyping`
1.4 and `cropxr-sequencing` 1.3 profiles are written this way; the mechanics
are in [ISA-JSON compliance](../architecture/seek-isa-compliance.md).

A title a profile names this way must carry the profile version, as the generated titles do: `seek: {template: "CropXR source (3.0.0)"}`, not `"CropXR source"`. SEEK's API returns neither a Template's group nor its version, so the sync finds a Template by its title alone, and every model version installed on one instance under the same titles makes *Sync* stop on the duplicates. `metaseed spec validate` and the Spec Builder warn for each entity whose template title lacks the profile version.

Two settings reproduce the rest of a template's metadata block. On the profile, `seek: {template_group: CropXR}` names the group SEEK lists its templates under; each template's group is that name followed by the profile version (`CropXR-1.3.0`), so every model version forms its own group. Without it the group is the profile name. On a template-bound assay-level entity, `seek: {measurement_type: genome sequencing, technology_type: nucleotide sequencing}` becomes the template's `isa_measurement_type` and `isa_technology_type`.

If you have the template files that configured the instance, derive the
entities from them instead of tagging fields by hand:
`metaseed seek import-templates profile.yaml templates/*.json --write`. Every
entity naming one of the templates gets its columns exactly — types,
required flags, tags, vocabularies — and its measurement and technology type, and the sync creates Sample Types that
are the template's, column for column.

A CropXR Assay can record its files in one of two forms: material → data file
(an `assay_materials` list with a `data_files` list), or the condensed
`assays_with_data_file` list for the one-file-per-material case. Use one form
per study; each form is its own assay stream in SEEK, and using both records
half the lineage twice. The example datasets use the split form.

For such a profile the page reads differently: the preview lists each entity
with the installed template it is built from, its ISA level and the tag on
every column, and step 1's button is **Set up Controlled Vocabularies →** —
the Sample Types themselves are created from the templates when you sync, so
provisioning makes no profile-named copies of them.

### 2 · Sync the dataset to SEEK

With a dataset loaded, click **Sync to SEEK →**. It pushes the dataset's
entities in as Investigations, Studies, Assays and Samples, matched to the
Sample Types provisioned in step 1. Entities with the `SOP` role are registered
as SOPs by their location and linked to the Assay above them; see
[Authoring a SEEK-ready profile](seek-ready-profiles.md#6-sops-are-registered-by-link). SEEK fetches an SOP's location when it registers it, so the location must resolve from the SEEK server; the `seek-ready-template` 4.0 and 5.0 examples link their SOP to a file in the metaseed repository on GitHub, which any SEEK with internet access can fetch. The push runs in the background — every
entity is a request to SEEK, and a registered data file makes SEEK fetch it —
so the page shows a progress bar (entities placed of the total) and replaces
it with the result when the push finishes. Leaving the page does not stop
the push; coming back shows where it stands, and once it has finished, its
result, until the next push. Pressing **Sync to SEEK** starts the push and
brings you back to the page, so reloading the page does not start a second
push. The result names the dataset it pushed and links to its Investigation
on SEEK. It counts the records the push created and lists them by kind: the
dataset's own, and the ones SEEK needs to hold them, an assay stream for the
Assays of a Study and a Sample Type that lets a new Study pass SEEK's checks,
for example *Created 11 resources in SEEK. 1 investigation, 1 study, 1 assay,
6 samples, 0 data files, 0 SOPs; SEEK also needed 1 assay stream and 1 Sample
Type.*

SEEK's ISA-JSON export refuses a Sample without a Protocol, so a record left
without one is sent one: an AssayMaterial the title of its Assay, a Sample its
own name (*leaf-01*). Fill **Protocol** to send your own, such as *Leaf disc
punch, 4 mm*.

A push that a check refuses before writing (below) reads *Nothing was sent to
SEEK*, with each reason on its own line; nothing of the dataset is on the
instance, so there is no incomplete copy to look for. `metaseed seek sync`
reports such a push with `"refused": true` beside its `errors`.

If this reports *no dataset loaded*, that is why: unlike *Provision*, *Sync*
acts on the dataset you have open. Load or create one first.

A second push finds what an earlier push created by its title and reuses it, so pushing twice makes no copies; a reused record is left as it is on SEEK, not updated. Where a reused Investigation, Study or Assay holds another value than the one the push would send (the description, a Study's experimentalists, an Assay's tags, or an Extended Metadata value), the result lists it under *Values not sent* with both values, for example *Investigation 'Barley trial' already on SEEK (investigation 1) — description: 'Two cultivars.' there, 'Two cultivars, revised.' here*; change it on SEEK if the dataset's value is the one to keep. A value the dataset leaves empty is not compared, and neither is a Registered Data file value, which SEEK holds as the id of a data file record. A record an earlier push did not reach, because it stopped partway, is created by the next push exactly as the first push would have created it: a SEEK Assay missing from a profile Assay's chain gets the record's assay class, assay type and Extended Metadata, and goes in the stream that chain was placed in (`<assay title> - stream` or `<assay title> - <entity> stream` when the first push made one, else the Study's), so SEEK does not splice it into another Assay's line (#799). A Sample is reused only when its values on SEEK equal the row's. Two rows of one Sample Type with the same title but different values, in one push or across two, are not merged: the sync sends the first, reports the second as not uploaded with the values that differ, and leaves it to you to give that row a title of its own or to change the sample in SEEK. Rows that are identical in every value become one Sample. The result counts every SEEK record this push created (Investigations, Studies, Assays, assay streams, Sample Types, Samples, Data Files and SOPs), counted as each is created, apart from those it found already on SEEK; a re-push that creates nothing reports 0 created (#820). The progress bar counts every entity of the dataset once, reused or created, so it reaches the total on a re-push as on a first push.

SEEK can take long to answer a write: the first ISA Assay on a freshly started instance took 33 seconds. The push waits up to 120 seconds for each create or update (a read waits 30). SEEK may still save a record it did not answer for in that time, so the result reports such a record as an error that says so, for example *SEEK did not answer within 120 seconds, so it may have saved the record all the same. Push again: a second push finds it by its title and reuses it.* Push again, as it says: the second push makes no copy of it (#907).

A push given a sharing level (SEEK's default, when none is given, is private to the contributor; ISA-JSON export needs at least `download`) applies it to every record it creates: the Investigation, the Studies, the Assays and the assay streams that hold them. A stream left private would hide its Assays from every other user who can see the Investigation (#799).

A Sample that nothing links into the ISA tree — one whose material chain never
reaches an Assay, in a dataset with no Assay at all — is still created, but
the result lists it under *Unlinked*: SEEK finds a Sample from its Investigation only through
an Assay, so an unlinked record is reachable solely by listing the project's
samples, and a re-import drops it.

A Sample or material whose input names a sample this push did not place, because that sample was not uploaded or has no row, is not created: the installed Templates require the input. The result counts it among the entities not uploaded and lists it under *Not created*, with the input it names. A row not sent because its values differ from a sample on SEEK therefore also keeps the records made from it off SEEK, for example the leaves of a plant and the RNA extracted from them.

The result may also list **Values not sent**: the record reached SEEK, but one
of its values did not. Either the installed Extended Metadata Type has no
attribute for that field, or the attribute holds a reference to a SEEK record
(a *Registered Data file*, a *Registered Sample*) that no plain value can fill.
Add the attribute to the type in SEEK, drop the field from the profile, or
attach the referenced record in SEEK by hand; the sync will not guess.

### Or export a file

**Download SEEK ISA RDF (.ttl) →** gives you the dataset as a Turtle file to
import through SEEK's own tool, instead of the API. Useful when you cannot give
metaseed an API key, or want to review the file first.

To import it, in SEEK:

1. Open a **Project → Import from FAIR Data Station**.
2. Upload the `.ttl` on the **FAIR DS TTL** tab. (It is a tab, easy to miss; the
   JSON tab is selected by default and disables the file field.)
3. SEEK previews what it found. Press **Submit**.
4. The import runs as a background job — the status panel moves from *Queued* to
   *Completed*.

## Notes and limits

- **Provision needs no dataset; Sync does.** They act on different things — a
  profile and a loaded dataset respectively.
- **"Project" is a project on your SEEK instance**, fetched live from it, not a
  metaseed concept.
- **SEEK derives Extended Metadata Types from instances, not from property
  definitions.** Its *FAIR Data Station RDF file* tab under *Extended Metadata
  Types → New* walks the `jerm:Investigation`, `jerm:Study` and `jerm:Assay` nodes
  in the file and builds one type per level from the annotations those nodes
  carry; a file holding only `rdf:Property` definitions yields "no new Extended
  Metadata Types". The **Download Extended Metadata (.ttl)** file therefore
  contains one skeleton instance per ISA level (Investigation → Study → Assay,
  linked by `jerm:hasPart`) carrying every *non-core* field of every entity that
  fills that role, with a placeholder value, plus the property definitions.
  SEEK builds one type per level from the fields of every node of that level in
  the file (`query_all_annotations`), which is why a profile with two Assay
  entities gets one Assay type (#521).
  A level whose entity has only title, identifier and description (MIAPPE's
  Investigation, for example) still appears in the file but produces no type,
  because there is nothing beyond SEEK's core set to add.
- **The Extended Metadata (.ttl) file is at least 8 KB.** SEEK 1.18's *FAIR Data Station RDF file* upload (`create_from_fair_ds_ttl`) writes the upload to a temporary file and reads it back by path without flushing it, so a file smaller than Ruby's 8 KB write buffer is read as empty and SEEK answers "no new Extended Metadata Types" (`ExtendedMetadataTypesController#create_from_fair_ds_ttl`). A smaller file therefore ends with a Turtle comment that pads it to 8 KB; the comment changes nothing in the graph.
- SEEK reads the ISA hierarchy **positionally**. A profile whose entities do not
  sit at the expected Investigation → Study → (ObservationUnit →) Sample → Assay
  depth will import at a shifted level. An entity's **SEEK role** (set on the
  entity in the Spec Builder) re-types the exported node — choosing which JERM
  class it becomes — but does not move it in the tree, which SEEK infers from
  where the entity sits.

## What an entity is exported as

Three things are consulted, in order: the entity's **SEEK role**, then the class
its own `ontology_term` names, then its type name. An entity annotated with the
class it represents therefore exports as that class whatever it is called, which
is what a profile derived from JERM needs.

The class names recognised in an annotation are those the export can place:

| Annotation names | Exported as |
|---|---|
| `Investigation`, `Study`, `Sample` | itself |
| `Assay`, and JERM's `experimental_assay`, `informatics_analysis`, `modelling_analysis` | Assay |
| PPEO's `observation_unit` | ObservationUnit |
| JERM's `SOP` | SOP |

Anything else is left out, and every entity left out is named in a warning when
the export runs. That includes real JERM classes with no position in the chain
SEEK reads — `treatment`, `Data`, `Model` — which are reported rather
than placed as something they are not. JERM identifies its classes by name and
has no numeric accessions, so an annotation such as `JERM:00021` names nothing
in it; give such an entity a SEEK role instead.
