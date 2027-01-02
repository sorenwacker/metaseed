# Changelog

## Unreleased

## v0.97.1 (270102)

### Fixed

- **The Spec Builder's pages link their scripts and stylesheet by content hash** (no issue; found walking the Explorer). They link through `{{ static_url }}/`, which a host points at its own address, and neither `make stylesheet` nor its gate matched that form, so the links kept hand-kept numbers: the Spec Builder still loaded `style.css?v=108`, and a browser that had it cached kept an old stylesheet after an update.
- **A report of one unknown profile or version is a 400** (no issue; listed in the codebase review of 2026-12-15). The Explorer's report route documents a single profile through the spec provider, whose missing-spec error it did not catch, so `/explore/report/markdown/miappe/9.9` answered 500 where a comparison of the same version answered 400.
- **The dataset graph's Hierarchical layout fits a wide tree into its panel** (no issue; found walking the dataset graph). Every record a parent held stood side by side, so the MIAPPE example's study made a row of 28 records and the fitted tree was drawn at a tenth of its size. The records that hold nothing now stand in one stack beside the subtrees, type by type, five to a column, and the example is drawn about three times larger.
- **The free layout's controls rest while the tree is shown** (no issue; found walking the dataset graph). **Start Physics** and the Spacing, Repulsion and Gravity sliders stayed active in **Hierarchical**, and starting the simulation pulled the records out of the tree.
- **A pressed List or Graph toggle keeps its label under the pointer** (no issue; found walking the dataset graph). The secondary buttons' hover rule gave the pressed toggle a light background behind its light label, so the button went blank while the pointer rested on it.
- **A word typed in an ontology field is what the search dialog looks for** (no issue; found walking the ontology lookup). An ontology field suggests nothing as you type, yet it read *Search ontology terms...*, and Tab or its search button showed the typed word as a chosen term beside an empty search box. The field now reads *Type a word, then Tab to search*, and the dialog opens searching for that word; a term identifier in the field is still shown as the chosen term. The ontology lookup guide no longer promises suggestions as you type, which were taken out of ontology fields on purpose, nor *label (ID)* outside a table cell.
- **The Explorer tells two versions of one profile apart and hides only what is unchanged** (no issue; found walking the Explorer). Comparing MIAPPE 1.1 with 1.2, the *Show/Hide* switches and the entity panel's field tags read *MIAPPE* twice, and a profile explored alone was headed `miappe/1.1`; every name now carries the display name and version, from `nameProfiles` in `explore-panel.js`. The third switch read *Common* and hid every entity both profiles hold, the changed ones with them, so hiding the unchanged entities of MIAPPE 1.1 against 1.2 emptied the canvas; the switches now read *Only in MIAPPE 1.1*, *Only in MIAPPE 1.2* and *Unchanged*, and filter by the state the legend names (`nodeIsVisible`, beside `edgeIsVisible` in `explore-graph.js`). The legend says *Unchanged* as the server's legend and the reports do.
- **The HTML comparison report colours each state as the canvas does** (no issue; found walking the Explorer). It kept colours of its own: an added entity's row was green, the canvas's colour for an unchanged one.
- **Layout after Tree spreads the entities out again** (no issue; found walking the Explorer). vis-network restores its own physics settings when its tree layout is switched off, in the same call that asked for others, so the default solver ran and MIAPPE's 14 entities came to lie on top of each other (40 overlapping pairs). It affected the Explorer and the Spec Builder's diagram.
- **The tutorials name each control as the page shows it** (no issue; found walking the tutorials). *Pull a study from a public repository* named one **DCAT record** export where the toolbar has two, *Build your own standard* named the rule type **Conditional** where the dialog offers *Conditional (A OR B, A AND B)*, and *Publish a pot trial to FAIRDOM-SEEK* called the toolbar's **FAIRDOM-SEEK →** link **FAIRDOM-SEEK**. The walks found most controls by their test ids, so a control that read otherwise than its tutorial passed. Each walk now finds a control by the name its tutorial gives it and checks what the page says it shows, such as the study's records and fields after a pull, the PRIDE and BrAPI buttons, and a repository's button going when its plugin is turned off; `tests/test_docs/test_tutorials_run.py` fails on a name a tutorial sets in bold that its walk does not spell (`tests/test_ui/tutorial_reader.py`).

## v0.97.0 (270101)

### Added

- **`metaseed ui --reload`** restarts the web interface when a file under the installed package changes, for development, and watches only the package. `make dev` now runs it instead of uvicorn on the application, which skipped the logging set-up of `metaseed ui`, so a developer's server logged through the MCP SDK's handler, as the browser tests' servers did before #910 (`tests/test_ui/test_make_dev_logs_as_metaseed_ui_does.py`). The contributing and installation pages named `make dev` as the install step; it is `make setup`.

### Fixed

- **The Validate panel lists a term nobody could check once, not once per record** (no issue; found walking the UI). When the ontology service did not answer, *Not checked* had one line per record holding a term: 916 lines for two species on 458 samples. It now has one line per record type, field and message, which names its only record or counts its records and names the first three (`tests/test_ui/test_the_validate_button_is_the_one_validator.py`, `tests/test_ui/test_the_validate_panel_says_what_was_not_checked_selenium.py`).

## v0.96.1 (270101)

### Fixed

- **A record saved with one field changed keeps the line breaks of its other values** (#912). The entity form drew every text value in a one-line text box, whose value the browser strips of line breaks, so changing an Investigation's title and saving it stored its description without its line breaks, and the history named the person who saved as the author of that change. A text value that holds a line break is now drawn in a box of several lines (`partials/text_value.html`, which the hub's form uses too; `tests/test_ui/test_a_saved_record_keeps_its_line_breaks_selenium.py`).
- **A row's own form stores a list of plain values as a list** (no issue; found fixing #912). The row form read its values through a copy of its own, which stored the box of one value per line as one string, and the model refused the row with *Input should be a valid list*. The entity form, the row forms and the hub now read a submitted value through one function, `metaseed.forms.form_value`; `metaseed.forms.cell_value` reads a table cell the same way except that a list of plain values is split at its commas (`metaseed.cell_text`). Both are declared for hosts in `metaseed.integration_surface` (`tests/test_form_value.py`, `tests/test_ui/test_a_row_form_stores_a_list_of_values.py`).

## v0.96.0 (261231)

### Added

- **A dataset upgrades to a newer version of its profile, in place** (no issue; owner's request 261231). A specification whose ISA Templates are on a SEEK changes only under a new version, and the Builder refuses to save a change under a version a saved dataset uses, so a dataset stayed on the old version. While a newer version is installed, the dataset toolbar offers **Upgrade to v<version>**; its dialog lists, per field, the values the upgrade drops because the newer version has no field for them, and counts the records that will not pass the newer version's checks, which keep their values. Records of a type, or under a field, the newer version lacks block the upgrade. **Upgrade** saves the dataset under its name and reopens it. `metaseed dataset upgrade <name> [--to <version>]` reports the same and writes only with `--apply`. `metaseed.upgrade` is the one implementation (`tests/test_upgrade.py`, `tests/test_ui/test_a_dataset_is_upgraded_in_place.py`).
- **Tutorial: Pull a study from a public repository** (`docs/tutorials/pull-from-a-repository.md`). It pulls the ENA study PRJEB1234 by its accession from **+ New Dataset**, shows the Samples, Experiments and Runs that came over and the attribute records that keep ENA's other columns, explains why a record's alias holds its accession, validates the study and names its exports, then pulls MetaboLights MTBLS1 the same way and says how PRIDE and BrAPI differ. `tests/test_ui/test_pull_from_a_repository_tutorial_selenium.py` walks it in Chrome against the real repositories and the public Ontology Lookup Service, and skips when one of them does not answer; `make tutorial-screenshots` takes its screenshots.
- **Tutorial: Publish a pot trial to FAIRDOM-SEEK** (`docs/tutorials/publish-to-seek.md`). It clones the SEEK-ready template, adds a field with allowed values that SEEK gets as a Controlled Vocabulary, connects metaseed to a SEEK, has the ISA Templates installed, records two plants, their leaves and the RNA extracted from them, pushes them, and upgrades the dataset to a new version of its specification. `tests/test_ui/test_publish_to_seek_tutorial_selenium.py` walks it in Chrome against a SEEK and removes what it pushed; `make seek-tutorial-screenshots` runs it against a throwaway SEEK and saves its screenshots. The client, cleanup and Templates upload it shares with the SEEK live suite are in `tests/live_seek.py`.
- **Tutorial: Build your own standard, then use it** (`docs/tutorials/your-own-standard.md`). It builds a soil-survey specification in the Builder with one rule of each of the seven rule types, makes a dataset with it, and provokes and fixes each rule. `tests/test_ui/test_the_own_standard_tutorial_selenium.py` walks it in Chrome with clicks and keystrokes only and takes its screenshots (`make tutorial-screenshots`); `tests/test_docs/test_tutorials_run.py` fails when the page shows other screenshots than the walk takes, when one is missing, or when the rule dialog offers a type the tutorial leaves out.

### Fixed

- **An ontology service outage is logged once, not once per term** (#910). When OLS did not answer, every lookup in the outage window still logged three warnings, two of them with a traceback: **Validate** on the ENA study PRJEB1234, 916 samples naming two taxa, wrote 1.9 MB of log, and on the browser tests' servers, where the MCP SDK's log handler highlighted each traceback, it took 55 seconds instead of 2. `OntologyService` now logs the outage as it opens the window, the router and the term check log an outage a source reports at debug level and keep a warning with its traceback for a broken source (#620), and the browser tests start their servers with `metaseed ui` (`tests/test_services/test_an_ols_outage_is_not_asked_again.py`, `tests/test_ui/test_browser_test_servers_run_on_their_own_data.py`).
- **The import controls say what they take, and New Dataset leaves the open dataset behind** (no issue; found walking a pull from ENA). The Datasets page's and the toolbar's buttons both read *Import*: a reader looking for a repository pull opened a file chooser, and the toolbar's, which replaces the open dataset's records, did not say so. Both now read **Import file**, with a title saying where the records go, and the empty Datasets page names **+ New Dataset**'s *From a repository* instead of sending the reader to **Plugins**. **+ New Dataset** was drawn under the open dataset's name and toolbar; the bar now gives way to the empty slot the new dataset's bar fills (`tests/test_ui/test_import_controls_say_what_they_take.py`, `tests/test_ui/test_new_dataset_leaves_the_open_dataset_selenium.py`).
- **An entity's type reads as its profile spells it in the record list** (no issue; found walking a pull from ENA). The list drew types in capitals, so *SampleAttribute* read *SAMPLEATTRIBUTE* (`tests/test_ui/test_entity_types_read_as_spelled_selenium.py`).
- **A profile's name reaches the logs on one line under a host's own formatter** (no issue; CodeQL alerts 48 and 61). Only `OneLineFormatter` removed line breaks, and only where `configure_logging` installs it, so a profile name or hub reference holding a line break could start a forged record in a host's log. The label is now put on one line where it enters the logs (`metaseed.logging.one_line`, shared with the formatter; `tests/test_logging.py::test_a_profile_label_stays_on_one_line_under_a_hosts_logging`).
- **Save names a renamed record by its new name** (no issue; found walking the SEEK tutorial). An Investigation renamed from *Pot trial 2026* to *Pot trial 2026 (1.1)* answered *Saved Investigation: Pot trial 2026*: the answer read the record's label before the new values were stored (`tests/test_ui/test_save_names_the_record_as_saved.py`).
- **A SEEK push names the records it could not create** (no issue; found walking the SEEK tutorial). After a dataset was upgraded and its plants given a new value, the push left the plants off SEEK, since their values differed from the samples already there, and with them the leaves and RNA that name the plants as input. The page said *2 entities were not uploaded* while 6 were missing, and the guide's *unlinked* records were never shown. A record not created because its input was not placed, or because it has no Assay to go in, now counts among those not uploaded and is listed under *Not created*; a Sample created but reached by no Assay is listed under *Unlinked* (`test_the_page_shows_the_last_push.py`).
- **A table cell clicked open stays open** (no issue; found walking the SEEK tutorial). A cell closed 100 ms after its input lost the focus, even when the focus had come back by then, so a cell clicked open just after another control had the focus could close before the first keystroke; it happened in a lookup cell and in a dropdown cell alike. A cell now closes only when the focus has moved elsewhere (`tests/test_ui/test_a_cell_focused_again_stays_open_selenium.py`).
- **A SEEK push lists every record it created** (no issue; found walking the SEEK tutorial). The first push of a Study with one Assay read *Created 11 resources in SEEK* above *1 investigation, 1 study, 1 assay, 6 samples*: the assay stream that holds the Study's Assays and the placeholder Sample Type a new Study needs were counted and not listed. The result now adds *SEEK also needed 1 assay stream and 1 Sample Type*, counted from the same list of created records (`packages/metaseed-seek/tests/test_seek/test_the_page_shows_the_last_push.py`).
- **A record keeps its breadcrumb after Save** (no issue; found walking the SEEK tutorial). An Assay opened under its Study showed *Entities > Investigation > studies > Study > assays > Assay*, and after **Save** only *Entities > Assay*: the form drawn after a Save was built by a second copy of the form's context, which passed no breadcrumb. Both now come from one function (`tests/test_ui/test_a_saved_record_keeps_its_breadcrumb.py`).
- **The suggestions for a lookup in a form's table can be seen** (no issue; found walking the SEEK tutorial). The list of matching records was drawn below the cell inside the table, and the table's scroll box cut it off: in the last row of a table under **Related Entities**, such as an Assay's only AssayMaterial, typing a Sample's name offered nothing that could be seen or clicked. The list is fixed to the window at its input, below it or above it when the window has more room there, and follows the input when the page scrolls (`tests/test_ui/test_suggestions_in_a_table_are_seen_selenium.py`).
- **Suggested and allowed values are both typed one per line in the Builder** (no issue; found walking the SEEK tutorial). **Allowed Values** took one value per line and **Suggested Values** a comma-separated list, so the same list typed in both gave different values, and a suggestion holding a comma, such as *Tanzania, United Republic of*, became two. Both boxes take one value per line, read by one parser that the rule form's allowed values use too (`tests/test_ui/test_builder_values_are_one_per_line.py`).
- **Opening your own specification says Editing** (no issue; found walking the SEEK tutorial). **Edit v1.0** on the Builder's start page opened the user's own specification with the note *Cloned from pot-trial v1.0*, as if **Save** would store a copy. The note reads *Editing pot-trial v1.0* while the specification keeps its name, and *Cloned from …* for a template or a renamed copy (`tests/test_ui/test_editing_your_own_specification_says_so.py`).
- **A version saved again in the Builder reaches the dataset open on it** (no issue; found walking the SEEK tutorial). A field added to a specification and saved under the same version stayed off the forms and tables of a dataset open on that version until the application was restarted: the session kept the specification the dataset was opened with. The Builder's **Save** now reopens the open dataset when it is on the saved version. **Save** also answers with the specification's display name and version, *Saved Pot trial 1.1*, instead of the file's full path, which carried the account name into every screenshot (`tests/test_ui/test_a_saved_specification_reaches_the_open_dataset.py`).
- **Tab after a typed name moves to the next cell** (no issue; found walking the SEEK tutorial). In a cell naming another record, such as a Sample's *Input*, Tab pressed before the suggestions appeared (they wait 300 ms) opened the search dialog, and the keys that followed went into the dialog instead of the row's next cells. With a name typed and no suggestions shown, Tab keeps the name and moves on; in an empty cell it still opens the search, and in an ontology field, which has no suggestions, it still opens the term search (`tests/test_ui/test_tab_in_a_record_lookup_moves_on_selenium.py`).
- **A record's Save answers below its buttons** (no issue; found walking the SEEK tutorial). The answer to **Save**, *Saved* or *Not saved* with the refused rows, was drawn above the form: pressed below a long record's fields, as above a Study's tables, it was out of the window, the Save looked like it did nothing, and a refused row went unseen. The answer is drawn below the buttons, where **Validate** answers, and the page no longer uses the browser's scroll anchoring, which carried the window to the bottom of the page when the form was redrawn (`tests/test_ui/test_a_save_is_answered_beside_its_button_selenium.py`).
- **A list field typed in a table cell is saved** (no issue; found walking the SEEK tutorial). A table stored a cell's text as typed, so a row of a field holding several plain values, such as a SEEK-ready Sample's *Input*, was refused on **Save** with *Input should be a valid list*, whatever was typed; no Sample row typed in a table could be saved. A cell holds a list's values separated by commas, `plant-01, plant-02`, as a workbook cell does, and is stored as the list. `metaseed.cell_text` writes and reads such a cell for the tables and the workbook (`tests/test_ui/test_a_list_typed_in_a_table_cell_is_stored.py`).
- **The SEEK live tests remove what a push did not report** (Part of #903; found when v0.95.0 held metaseed back). A create SEEK completes after the client has stopped waiting is on SEEK and in no push result: on a fresh throwaway SEEK the first ISA Assay took 32.7 s against the client's 30 s, the Assay kept its Study and Investigation from being deleted, and the next test failed on the leftover Investigation, as v0.95.0's seek leg did. The live tests wait 120 s, the cleanup deletes every Study, Assay and Sample SEEK lists under the test's own records, and an Investigation that still cannot be deleted is retitled so no later push reuses it (`test_live.py::test_teardown_removes_what_the_push_did_not_report`). What the push itself should report after a timeout is #907.
- **metaseed-seek's tests find its examples where the plugin is installed** (no issue; found when v0.95.0 held metaseed back). The pairing that proves a held-back plugin's last version runs that version's tests against the plugin from PyPI, and `test_example_documents_can_be_fetched.py` looked for the examples under `packages/metaseed-seek/src` of the checkout, found none of the installed ones, and failed. It reads them through `metaseed.seek` now. The pairing runs the held-back version's own tests, so metaseed-seek 0.94.1 still cannot be paired; a release publishes metaseed only once the seek leg passes its live suite or a version with this fix is the last published. `tests/test_repo/test_plugins_are_published_only_when_proven.py` fails on a plugin test that names its examples or specs by a path into `packages/`.
- **A List Cardinality or Uniqueness rule built in the Builder keeps its field** (no issue; found walking every rule type). The rule dialog had a **Field** box for each of List Cardinality, Uniqueness and Reference Integrity, all named `field`; the browser sends every box, hidden ones too, and the server kept the last, the empty Reference box. Such a rule was saved without its field and never fired. The dialog has one **Field** box for the three, and the settings of the other rule types are disabled, so only what is shown is sent. A rule saved before this fix has no `field`: open it, fill in **Field** and save it again. `tests/test_ui/test_a_rule_form_sends_each_setting_once.py` is the gate.
- **A Reference Integrity rule is checked** (no issue; found walking every rule type). A `type: reference` rule was parsed and never run, so a value naming no record passed. It is now one of the declared references the dataset-level pass checks, reported under the rule's name and message (`tests/test_validators/test_a_reference_rule_is_enforced.py`). This enables a check that was skipped: no shipped profile, fixture or documentation example declares such a rule.
- **A rule opens in the rule dialog** (no issue). **+ Add** drew the new rule's form into the sidebar, a third of the dialog's width; it opens in the dialog now, and a refused **Save Rule** is explained in the dialog instead of closing it. A new rule, which starts as **Auto-detect from fields**, showed no **Condition** box: the form decided which settings to show in its template and, differently, in its script, which ran only on a page load and, from the second rule on, not at all (it declared constants a second load refuses). The script decides alone and runs on every load.
- **The Builder's Name field takes a hyphen** (no issue). Typing `soil-survey` gave `soilsurvey`: the hyphen at the end was removed on every keystroke. It is removed when you leave the field.
- **The Builder's header follows the specification** (no issue). The name typed under **Apply** did not appear, and the unsaved mark (`*`) stayed after **Save**; both were drawn on page load only. Every successful write now redraws them (`tests/test_ui/test_the_builder_header_follows_the_spec.py`).
- **Save is reachable with an entity open in a 1400 px window** (no issue). The entity panel lay over the end of the toolbar, **Save** included; the toolbar's buttons wrap beside the open panel.
- **A field of the entity panel opens from the keyboard** (no issue). Its row opened on a click only; its name is a button now (`tests/test_ui/test_a_field_opens_from_the_keyboard_selenium.py`).
- **A new dataset takes over the page** (no issue). After **Create dataset** the window was still titled *Datasets*, the bar still showed the dataset open before, and the address was the datasets list. The window takes the new dataset's name, the previous bar gives way, the new dataset's bar comes with its first record as before, and the address is the dataset's page (`tests/test_ui/test_the_toolbar_follows_a_new_dataset.py`).
- **The form's Validate heads each field with its label** (no issue). It headed them by name (`end_date`) while the form and the dataset's panel said *End date*; a row's field reads *Sample 2: Depth cm*.
- **A row its field checks refuse is named as not saved** (no issue). The record's **Save** listed it with the record's own gaps, as *Saved draft Survey: North field (incomplete — Sample: Input should be greater than or equal to 0)*: it read as saved and named neither the row nor the field. It now says *Not saved: Sample S1: Depth cm: Input should be greater than or equal to 0*, as the specification requires (`tests/test_ui/test_a_refused_row_is_named_as_not_saved.py`).
- **A conditional rule's own message is shown as written** (no issue; found walking the rules tutorial). A rule with `when` and `require` added the generated text to its custom message: *Depth cm: A core sample needs its depth. (field 'depth_cm' is required when method == 'core')*, repeating the field by its codename and adding the condition in rule syntax. The error is filed under the missing field, so the custom message now replaces the generated text, as on every rule other than a `cardinality` rule with `where`, whose counts stay after the message. ADR 003 records the change; the PRIDE profile's `publication_identified` rule is the shipped rule it affects (`test_conditional_requirement.py::test_a_custom_message_is_what_the_missing_field_shows`).
- **The form marks the fields of the latest Validate** (no issue; found walking the rules tutorial). The form's validation result carried a script declaring `const errorFields`; a second **Validate** threw on the redeclaration, so the form kept marking the field of the first: the date rule's result listed the end date while the form marked the start date. The marking is in `static/js/validation.js` now and reads the fields from the result. `tests/test_ui/test_a_swapped_answer_declares_nothing_twice.py` fails on a top-level `const`, `let` or `class` in the script of any template an htmx request swaps in, the plugins' included; the tutorial walk checks the marked field.
- **A saved rule is confirmed in the notifications** (no issue; found walking the rules tutorial). *Rule updated* was a line above the rules list that stayed until the list was drawn again, after the specification's **Save** too. *Rule saved* is a notification now and fades like every confirmation (`tests/test_ui/test_a_saved_rule_is_confirmed_as_a_notification.py`).
- **The Spec Builder's dialogs are drawn light** (no issue; found walking the rules tutorial). **New Entity** and the rule dialog were dark green while every other dialog is white; in the rule dialog **Save Rule**, dark on dark, and the close button barely showed. They use the page's colours and form controls now (`tests/test_ui/test_dialogs_are_drawn_light.py`). The YAML preview keeps its dark code view.
- **A SEEK write that goes unanswered says SEEK may have saved it** (#907, #687). On a freshly started SEEK the first ISA Assay took 32.7 s; the client waited 30 s, the push reported only `ReadTimeout: timed out`, and SEEK created the Assay, which no push result named. A create, update or delete now waits up to 120 s (`WRITE_TIMEOUT`; a read still waits 30 s), and a create or update still unanswered is reported as *SEEK did not answer within 120 seconds, so it may have saved the record all the same. Push again: a second push finds it by its title and reuses it.* (`SeekWriteUnanswered`, `tests/test_seek/test_a_write_seek_does_not_answer.py`). The record is not looked up at once: SEEK was still creating it when the client stopped waiting.
- **Apply in the Spec Builder says Applied** (no issue; found walking the SEEK tutorial). **Apply** in the **Profile** tab and in the entity panel answered *Saved* while the header's star said the specification had unsaved changes; only **Save** stores it (`tests/test_ui/test_apply_says_applied.py`).
- **The Builder's start page and a cloned specification read as written** (no issue; found walking the SEEK tutorial). The five version buttons of *SEEK-ready template (ISA)* squeezed its card's name into a column one word wide; they now wrap below the name. The note *Cloned from ...* beside the diagram's entity count was ivory on the light toolbar; it is now in the page's muted ink (`tests/test_ui/test_the_builder_start_page_selenium.py`).
- **Every page names a profile by its display name** (no issue; found walking the SEEK tutorial). The dataset cards, the dataset toolbar, the welcome line, the hub's pull list and the FAIRDOM-SEEK page, its profile chooser included, printed the profile's code name, so a profile named *Pot trial* in the Spec Builder read `pot-trial`. `metaseed.web.standards.profile_display_name()` is the one lookup, a global of every template; a profile that is not installed keeps its name (`tests/test_ui/test_pages_name_a_profile_by_its_display_name.py`, `packages/metaseed-seek/tests/test_seek/test_the_seek_page_names_profiles_as_new_dataset_does.py`).
- **Check SEEK names the columns an installed Template lacks** (no issue; found walking the SEEK tutorial). A field added to a profile after its Templates were installed left the installed Template without that column, since SEEK keeps an installed Template when the file is uploaded again, and **Check SEEK** still reported every Template installed, as passed. It now names the missing columns, is not marked as passed, and says to raise the version; `installed_templates()` takes the instance's column lookup (`packages/metaseed-seek/tests/test_seek/test_an_installed_template_lacking_a_column.py`).

## v0.95.0 (261231)

### Fixed

- **Every page names itself in its title** (no issue; found walking the web interface with several tabs open). Every page drawn from `base.html` was titled *Metaseed*; the dataset page is now titled by the dataset's name, the others *Datasets*, *Plugins*, *FAIRDOM-SEEK*, *Graph of <name>*, each followed by *Metaseed*. The Plugins page marked *Datasets* in the navigation; it marks *Plugins*. `tests/test_ui/test_every_page_names_itself.py` and the SEEK plugin's `test_the_page_names_itself.py` are the gates.
- **An error stays until it is closed on the Explorer and in the Spec Builder** (no issue; found walking the Explorer). Both drew notifications with code of their own that removed an error after five seconds, and the Spec Builder's refused **Save** had no close button. One script, `static/js/notifications.js`, now arms every notification that enters the container, on every page and in a host that embeds the Spec Builder's editor. `tests/test_ui/test_notifications_have_one_script.py` fails on a second definition or a page that does not load it; `test_an_error_stays_until_closed_selenium.py` walks both pages.
- **A block pasted into a table says how many cells it saved** (no issue; found with the notification script). The paste triggered an event no code listened to, so it said nothing, and a refused paste left its values in the cells unsaved without a word. The route's answer, *Pasted 2 cells*, is shown; a failure is reported as an error.
- **A field's note opens from the keyboard and a touch screen** (no issue; found walking a form without a mouse). It opened only when the pointer rested on a label or a column heading. Focus that arrives from the keyboard now opens the note of the focused input's label or cell's column, placed below the input, and names it in the input's `aria-describedby`; a tap opens it and it stays until a tap elsewhere (the tap's own mousedown closed it); **Esc** closes it. `tests/test_ui/test_a_field_note_opens_without_a_mouse_selenium.py` is the gate.
- **An export with no dataset open is refused** (no issue; found with a page left open while the web interface restarted). **Export Excel** downloaded an empty workbook of the default standard named after no dataset; both export routes now answer 409 *No dataset is open*. `tests/test_ui/test_an_export_needs_an_open_dataset.py` is the gate.
- **Counts of cells, changes, files and values agree with their noun** (*1 cell*, *1 change*): the count gate knew neither noun, so the paste's *Pasted 1 cells*, the migration total, an external-storage file's name in a SEEK push, an enum constraint's summary and a controlled-term note's count were missed. The gate now knows them.
- **A request the server refuses says why** (no issue; found walking the hub's Publish dialog). htmx discards an answer with an error status, so a refusal with a reason said nothing: **Import** on a page left open on another dataset answered 409 and the page did not change, and so did every hub refusal written as HTML with a 4xx status. `notifications.js` now draws an HTML refusal where the answer would have gone and shows any other refused answer's message as an error notification, once (`tests/test_ui/test_a_refused_request_says_why_selenium.py`).
- **The dataset card's Push to hub and Delete are always shown** (no issue; found walking the push without a mouse). They were transparent until the pointer moved over the card, which a keyboard or a touch screen cannot do. `tests/test_ui/test_no_control_appears_only_on_hover.py` fails on a style rule that reveals a control on hover alone.
- **A push or pull with the hub says what it did after the page reloads** (no issue; found walking the push to a local hub). The outcome was drawn in the hub panel and the page reloaded 1.2 seconds later, removing it; a pull that saved the hub's copy beside a differing dataset, under another name, said so only in that moment. The outcome is now a notification kept across the reload, and the copy saved beside is a warning that stays until closed (`tests/test_ui/test_hub_routes.py`).
- **The hub guide no longer says the pull list shows each dataset's last change**: the hub's dataset list does not carry one, and the list never showed it.

### Changed

- **The standards New Dataset offers come from `metaseed.web.standards.standard_choices()`**, and each card draws its versions with the macro `version_choices` (`components/version_choices.html`), so metaseed-hub can draw its New Dataset cards with the same function and macro. The hub offered one version dropdown marked *(latest)* and showed **With Example** for whichever version was chosen when only the latest had an example. `tests/test_ui/test_new_dataset_offers_each_version_s_example.py` checks that each version is told whether it has an example.

## v0.94.1 (261230)

v0.94.0 published metaseed-ena, -pride, -brapi and -metabolights only: its seek leg failed one live test (#903) and the pairing that should then have proved metaseed-seek 0.93.0 failed too, so metaseed, metaseed-profiles and metaseed-seek were held back. 0.94.1 publishes every distribution with the 0.94.0 changes below and these two fixes to the release.

### Fixed

- **The release proves a held-back plugin's pairing with the other plugins installed** (no issue; found when v0.94.0's seek leg held metaseed back). The pairing step installed only the core and metaseed-profiles beside the held-back plugin's last version, while `metaseed[all]` installs every other plugin too; metaseed-seek's tests read the ena and pride profiles, so its last version failed on any core and metaseed was held back. The step now installs every wheel of the release except the held-back plugin's, which it takes from PyPI at its last version. `tests/test_repo/test_plugins_are_published_only_when_proven.py::test_the_pairing_installs_the_other_plugins_of_this_release` is the gate.
- **A plugin leg run again records its new outcome** (no issue; found with the same run). Each leg uploads its outcome as an artifact for `publish` to read, and upload-artifact v4 refuses a name already uploaded in the run, so a rerun leg would publish its plugin and leave *failed* behind, holding metaseed back for good. The upload now overwrites. `test_a_rerun_leg_records_its_new_outcome` is the gate.

## v0.94.0 (261230)

### Fixed

- **The dataset toolbar links the FAIRDOM-SEEK page** (no issue; found walking the push in a browser). The page where an open dataset is pushed to SEEK was reachable only through the Plugins page. A plugin that declares a page (`AdapterInfo.action_path`) and is enabled and configured now has a link in the toolbar (`adapter_pages`), as its exports have buttons. `tests/test_ui/test_the_toolbar_leads_to_a_plugin_s_page.py` is the gate.
- **The Plugins page names the saved SEEK project** (no issue; found walking the SEEK setup in a browser). After a reload it showed *Project: 2*, the id, since a reload runs no check and only the id was stored. Saving a project now runs the check again, keeps the list on the form, answers *Saved.*, and stores the project's name with its id (`<field>_title`); a project id set another way, such as `metaseed plugins config seek --set project_id=5`, drops the stored name instead of keeping the previous project's. `tests/test_ui/test_settings_routes.py` and `tests/test_a_changed_choice_drops_its_stored_name.py` are the gates.
- **Pushing a `seek-ready-template` example registers its SOP** (no issue; found pushing the 5.0 example to a throwaway SEEK). The 4.0 and 5.0 examples linked their SOP to `https://protocols.example.org/...`, a host that does not exist, so SEEK answered *bad upload* and every push of an example ended with an error. They now link `examples/seek-ready-template/leaf-nitrogen-by-dumas-combustion.md` in this repository by its raw GitHub URL. `packages/metaseed-seek/tests/test_seek/test_example_documents_can_be_fetched.py` fails when a shipped SEEK example registers a location that is not a file in the repository.
- **An import names each reference to a record the dataset does not hold** (no issue; found filling in an exported workbook by hand). A row whose reference named no record, such as a sample whose `Input` names a source no row has, imported with *Imported N entities*, and only **Validate** reported it. The web interface's **Import** (into the open dataset or as a new one, a dataset file or a workbook) and `metaseed dataset import` now list each such reference with the record and the field, for example *ObservationUnit OU-1, Biological material id: Reference not found: BiologicalMaterial.unique_id 'BM-404'*, through `MetaseedClient.unresolved_references`, the reference pass **Validate** runs. The records are still saved; the web interface answers with a warning, and warnings, like errors, now stay until closed. `tests/test_ui/test_an_import_names_references_to_no_record.py` and the browser test in `tests/test_ui/test_an_import_is_saved_selenium.py` are the gates.
- **Notifications are drawn above the validation panel**: both had `z-index: 1000`, and the panel, later in the page, covered an import's error in the corner they share. `tests/test_ui/test_an_import_is_saved_selenium.py` checks that the error is the topmost element where it is drawn.
- **A list field's example in a heading note reads as it is typed in a cell** (*SRC-001, SRC-002*), not as Python's text for the list (*['SRC-001', 'SRC-002']*). `tests/test_ui/test_heading_notes.py` is the gate.
- **A re-push lists the values a reused record holds otherwise on SEEK** (no issue; found pushing an edited dataset to a throwaway SEEK). A second push reuses the Investigation, Study and Assay an earlier push made and does not change them, so a description or Extended Metadata value edited since then stayed behind on SEEK without a word. Each such value now appears under *Values not sent* with both values, for example *Investigation 'Barley trial' already on SEEK (investigation 1) — description: 'Two cultivars.' there, 'Two cultivars, revised.' here*; values no Extended Metadata attribute takes are reported on a re-push as on the first. Working out the Extended Metadata values no longer registers Registered Data files (`plan_extended_metadata`), so the comparison writes nothing to SEEK. `packages/metaseed-seek/tests/test_seek/test_a_re_push_lists_the_values_seek_keeps.py` is the gate, and the live re-push test checks that an unchanged dataset reads back from SEEK with no difference.
- **The SEEK page shows the latest push, also one that finished at once** (no issue; found pushing to a fresh SEEK in a browser). A push that a check refused before writing finished before its page was drawn, so the page showed neither result nor error; a push that finished while the page was closed was not shown on return either. The page now shows the latest push, running or finished, until the next one. **Sync to SEEK** goes back to the page, so reloading it no longer starts a second push, and the result names the dataset and links to its Investigation on SEEK. `packages/metaseed-seek/tests/test_seek/test_the_page_shows_the_last_push.py` is the gate.
- **A push stopped before writing says that nothing was sent**, with each reason on its own line; it read *3 entities were not uploaded … Your SEEK copy is incomplete*. A missing Template's message names *Add default Templates* under SEEK's server administration, where SEEK 1.18 installs Templates; its *Templates* menu has no upload. `metaseed seek sync` reports such a push with `"refused": true`. `packages/metaseed-seek/tests/test_seek/test_missing_template_preflight.py` is the gate.
- **Check SEEK beside the ISA Templates download names each Template installed or not**, found as the push finds them (`installed_templates`); it reported only vocabulary terms, so a push could still stop on a missing Template. Step 1 answers *Nothing to set up* for a profile that needs nothing created, instead of *Created 0, reused 0*, and the Extended Metadata heading counts fields: *(none)* for `seek-ready-template` 5.0, which it showed as *(3)*. `packages/metaseed-seek/tests/test_seek/test_the_seek_page_reports_what_it_found.py` is the gate.
- **Counts are written out instead of bracketed** (*2 rules*, not *2 rule(s)*) in the validation panel, the SEEK push result and eight messages of the command line, the profile comparison and the validator. `tests/test_ui/test_counts_agree_with_their_noun.py` now also fails on a bracketed plural and scans the plugins' templates and messages; `metaseed.wording.count_of` is declared for plugins.

## v0.93.0 (261230)

### Fixed

- **A row added to one of several fields holding the same type is saved** (no issue; found while moving tests onto the path the interface takes). A Person added to a SEEK Study's *Experimentalists* table was refused on Save with *Study holds Person in several fields*, because the save stored new rows without their table's field; it now passes it (ADR 006). `POST /entity` no longer takes `_parent_id` or `_parent_field`: since the add-child buttons went, no page sent them, and the tests that built trees through them now use the library or the table. `tests/test_ui/test_create_child_in_named_field.py::test_a_row_added_to_one_field_is_saved_into_that_field` is the gate.
- **Child tables are headed by their field's label** (no issue; found in a browser walkthrough). The form labels a field *Biological materials*; its table was headed *Biological Materials*, and the full-page table's breadcrumb showed `biological_materials`. One method, `EntitySchema.field_label`, now names a field for the tables and the validation panel. `tests/test_ui/test_tables_are_headed_by_their_field_label.py` is the gate.
- **A record form adds to each child field once, and its tables leave out the column naming the record** (no issue; owner's decision 2026-12-29 after a browser walkthrough). The **Add child entity** buttons below the tables, and the `GET /form/child/...` form only they opened, are removed: across the 21 shipped profile versions all 317 child fields have an inline table whose **+ Add** adds to that field. The inline tables, the nested-list table and its bulk-edit menu leave out the columns naming the parent, which repeated the open record down every row; rows keep the value and the routes still refuse to write it. The bulk-edit menu names fields by their labels. ADR 006 and ADR 013 are amended. `tests/test_ui/test_create_child_in_named_field.py` and `tests/test_ui/test_the_editor_s_tables_leave_out_the_parent_column.py` are the gates.
- **New Dataset's version buttons say they start a dataset** (no issue; same walkthrough). **Start v1.2** replaces *v1.2 (latest)*, which looked like a tag; a standard's earlier versions are under **Older versions**, so the SEEK-ready template's five no longer outgrow every other card. `tests/test_ui/test_the_version_buttons_say_they_start.py` is the gate.
- **The validation panel leads to the record and names fields as the form does** (no issue; found validating in a browser). Each failing record's name opens its form, with the panel left open; each message is headed by the field's label (*Contacts*), which `GET /api/validate` now gives as `field_label`. A cardinality failure reads *must have at least 1 item, but has 0* instead of *1 item(s)*. `tests/test_ui/test_the_validation_panel_leads_to_the_record.py` and a browser test are the gates.
- **Messages count in words that agree** (*Imported 1 entity*, *Updated 1 row*, *Validation failed with 2 errors*), in the web interface, the command line and the API, by `metaseed.wording.count_of`; `tests/test_ui/test_counts_agree_with_their_noun.py` now also scans the core's Python messages.
- **What Import says is shown** (no issue; found importing a workbook in a browser). The toolbar's Import answered with its message and reloaded the page in the same response, so the message, with the parent links the import had replaced, was gone before it could be read; Import on the dataset list redirected without drawing it. A response that leaves the page now keeps its messages for the page that follows. A failure message stays until it is closed with its ×; other messages still go after five seconds, where a refused import, with every row it could not place, faded as fast.
- **The Datasets page's dataset bar reads as the dataset page's.** With a dataset open it showed *- 0 root entities*, without the standard, the version or the profile's exports, because that page passed the bar the name alone; it now takes the facts from `dataset_bar_context` like every other page. `tests/test_ui/test_the_datasets_page_bar_matches_the_dataset_page.py` is the gate.
- **A row deleted from a table no longer leaves the next delete pointing at its neighbour** (no issue; found walking through a record form). The server renumbered the rows after a delete while the page kept their old numbers, so the next delete or cell edit on a later row reached the row after it or nothing, and a row the person had deleted stayed in the dataset. A delete now answers with the table's rows rendered again; `tests/test_ui/test_a_deleted_row_renumbers_the_rows_after_it.py` is the gate.
- **Validate in the dataset bar fills its panel from a record's form.** The form's own result had the panel's id, so the dataset's result went below the form's buttons and the panel stayed empty. `tests/test_ui/test_page_ids_are_not_repeated.py` fails when a partial reuses an id of the page.
- **Counts agree with their noun** (*1 item*, *1 root entity*, not *1 items*), by the `count` macro and `countOf`; `tests/test_ui/test_counts_agree_with_their_noun.py`. A row added with **+ Add** is counted at once and the "No items yet" line goes.
- **Twelve stylesheet variables that were never defined now name defined ones**, so their rules take effect: the validation panel had no background and the page showed through it. `tests/test_ui/test_stylesheet_variables_are_defined.py` fails on a `var()` without a fallback that names no defined property.
- **Every button showing only "×" has an accessible name**, such as *Delete INV-001 and the records under it*; `tests/test_ui/test_close_and_delete_buttons_are_named.py`.

### Changed

- **Starting a dataset in the web interface reads as it should** (no issue; found walking through New Dataset in a browser). The Datasets page and the name step sat below an empty band as tall as the free space: the empty dataset-bar slot took the grid row that fills the screen, so on a 1000-pixel window **+ New Dataset** was below the fold. A name written as text, such as *Wheat drought 2024*, was refused by a script of the page's own in a message that disagreed with the hint and with the server's; it is now saved as `wheat-drought-2024`, by the rule imports already follow, and a valid name is kept as typed. A record's form labels each field with its profile's label, else its name in words (`unique_id` as *Unique id*), and the entity tables head their columns the same way, from `FieldInfo.display_label`; the form printed the machine name and the tables title-cased it. A required field turns red once left empty, not when the form opens. `tests/test_ui/test_starting_a_dataset_reads_as_it_should_selenium.py` and `tests/test_ui/test_fields_are_labelled_for_people.py` are the gates.
- **Static links are named by content hash** (no issue). Pages linked the stylesheet and scripts with hand-kept numbers (`style.css?v=108`), so a change that left a number alone stayed in a browser's cache: a layout fix was invisible until a forced reload. `make stylesheet` and its pre-commit hook now write each file's hash into its links, and `tests/test_ui/test_one_stylesheet_version.py` fails while one is stale. The hash is written into the template rather than computed while rendering, so a host's or a plugin test's own Jinja2 environment renders the pages unchanged.

## v0.92.1 (261229)

### Fixed

- **A SEEK delete refused while SEEK's authorization lags is sent again** (#889). SEEK decides a delete from the authorization lookup its workers update after each write, so a delete sent seconds after a push could be refused with a 403 even to the record's contributor. In the v0.91.2 release this kept a live test's Sample, and with it its Assay, Study and Investigation; the next test reused that Study, which had lost its Sample Types, and its Sample was reported as unlinked and not created. `SeekClient.delete` now tries again on the schedule a refused create and read already follow (2, 4 and 8 seconds), through one helper the three share. A SEEK live test whose first push reuses an Investigation now fails and names it, since such a record was left by an earlier test or run. `packages/metaseed-seek/tests/test_seek/test_creates_wait_for_seek_authorization.py` covers the client.

### Security

- **The development lock holds docutils 0.23.2 on every Python** (no issue). On Python 3.11 and 3.12 the lock held docutils 0.22.4, with an XSS in its HTML writer (GHSA-v94f-35v7-v735) and a TeX injection in its LaTeX writer (GHSA-c3cf-rq9c-2hg9); every Sphinx for those Pythons, which linkml brings into the `dev` extra, caps docutils below 0.23. An override in `[tool.uv]` lifts the cap; nothing here imports Sphinx or docutils, and no released distribution depends on either. `tests/test_dependencies_are_declared_and_bounded.py` fails while the lock holds an older docutils.
- **Commits and the history are scanned for secrets** (no issue). A gitleaks pre-commit hook refuses a commit whose staged changes hold a key, token or password, and the pull request's CI scans every commit with the same gitleaks version. The 11 findings in the existing history (checksums and accessions in fields named `accession`, the vendored vis-network bundle) were checked by hand and are listed in `.gitleaksignore`. `tests/test_repo/test_secrets_are_scanned.py` is the gate.

## v0.92.0 (261229)

### Changed

- **A plugin requires metaseed by a range** (#888). Each plugin distribution required `metaseed` and `metaseed-profiles` at exactly its own version, so a plugin held back by its service's outage made `metaseed[all]` at the new release unresolvable: metaseed 0.91.1 without `metaseed-brapi`, and the hub could not lock to it. A plugin now requires them from its own version up to the next major (`metaseed>=0.92.0,<1` for 0.92.0). The release proves the pairing this allows: the leg of a held-back plugin installs the release's wheels with the plugin's last published version and runs that version's tests from its tag (without live and browser tests), and `metaseed` and `metaseed-profiles` are published only once every leg published its plugin or proved that pairing. Plugins published up to 0.91.2 still pin exactly, so until each has been published once with the range, a held-back plugin holds metaseed back. A user who upgrades `metaseed` alone keeps older plugins without a warning; `pip install -U "metaseed[all]"` upgrades them together. ADR 007 is amended; `tests/test_distributions.py` and `tests/test_repo/test_plugins_are_published_only_when_proven.py` are the gates.

## v0.91.2 (261229)

### Changed

- **A release tests the BrAPI plugin against a throwaway BrAPI test server** (no issue). The BrAPI leg tested against the public `test-server.brapi.org`, whose certificate expired on 2026-12-25, so `metaseed-brapi` 0.91.1 was held back, and while it is, `metaseed[all]` 0.91.1 does not resolve. `packages/metaseed-brapi/tests/brapi_instance/run.sh` now starts the BrAPI project's reference test server (pinned by digest) with its seed data, and the live tests run against `BRAPI_URL`; `make brapi-live` runs the same locally. `.github/workflows/seek-live.yml` became `plugin-live.yml`, which proves both instances in a pull request that changes either. The contributing guide no longer says a held-back plugin leaves `metaseed[all]` installable at the new release: each plugin requires its own metaseed version exactly.

## v0.91.1 (261228)

v0.91.0 was tagged and not published; 0.91.1 carries its changes, listed under v0.91.0.

### Changed

- **A release tests the hub branch named after its tag, when there is one** (part of #484). The release's `hub-suite` job ran metaseed-hub's `main` against the new wheels, so a release that removes a name hub `main` uses could not pass, and the hub could not adopt the replacement before it was published. v0.91.0 stopped there and was not published. The job now tests the hub branch `metaseed-<tag>`, such as `metaseed-v0.91.1`, when it exists, and `main` otherwise; the contract check reads the commit tested. `tests/test_repo/test_the_release_runs_the_hub_suite.py` fails when the job tests only `main`.

## v0.91.0 (261228)

### Added

- **`metaseed.api` exports `LinkReport`** (part of #484, ADR 008). It is what `MetaseedClient.link_report()` returns, and a host named it only from `metaseed.engine.link_report`. `tests/test_the_client_returns_no_engine_object.py` fails when a public client member is annotated to return an engine type `metaseed.api` does not export.
- **The client answers what the hosts asked the engine** (part of #484, ADR 008 step 3). `MetaseedClient.check_data(entity_type, data)` checks values without storing them; `parent_links`, `root_entity`, `name_in_parent(entity_id)` (names a child in its parent's field, as the MCP `create_entity` tool does), `parent_named_by(entity_type, data)` (the parent a record's references name), `identifier_of`, `label_of` and `find_entity_schema` (None for a type the profile does not define). `EntitySchema` gains `field(name)` and `external_reference_fields`; `get_tree(with_data=True)` gives each `EntityNode` its `data` and `parent_id`. `ParentLinkReplaced` and `RelinkSink` are exported from `metaseed.api`.

### Changed

- **The web interface, the editing session, the MCP server, the CLI, the repositories, the workbook and the SEEK plugin reach records through `MetaseedClient`** (part of #484, ADR 008 step 3). None of them imports the engine, asks for an `EntityHelper` or uses `ProfileFacade` any more; `tests/test_hosts_reach_the_engine_through_the_client.py` fails on a module that does. For an integrator this changes these signatures:
    - `AppState.client` (a `MetaseedClient`) and `get_or_create_client()` replace `AppState.facade` and `get_or_create_facade()`; `open_dataset(..., client=...)` takes the client. `AppState.entity_tree` and `nodes_by_id` are a snapshot of the client's tree, rebuilt after each write: read them again after one. `add_node` and `update_node` take the values as a mapping.
    - `TreeNode.data`, a read-only mapping of the record's values, replaces `TreeNode.instance`.
    - `metaseed.workbook.export.build_workbook_from_client(client)` replaces `build_workbook_from_facade(facade)`; `workbook_bytes(client)` and `metaseed.workbook.reader.workbook_to_payload(..., client=...)` take a client.
    - `metaseed.web.tables` functions take a client where they took a facade, and `field_notes`, `table_columns` and `inline_table` take the profile a caller has read as `spec=`; `metaseed.forms` functions (`get_field_data`, `collect_form_values`, `missing_required_fields`, `FormContext.schema`) take an `EntitySchema` where they took an `EntityHelper`, and `format_validation_errors` and `field_errors_from_validation` the client's `ValidationError`.
    - `ProfileFactory.create` returns a `MetaseedClient`.
- **`ProfileFacade` is built on a `MetaseedClient`** (part of #484, ADR 008 step 4). A record stored by calling `m.Investigation(...)` is in the facade's client, `m.client`, where every host stores records; `ProfileFacade(client)` puts a facade on a client that already holds a dataset, and `ProfileFacade(profile, spec=...)` on a profile given as a spec. Listing, validating, saving and loading go through `m.client` (`get_tree()`, `validate()`, `serialize()`, `load()`): the engine's members the facade inherited (`add_entity`, `get_roots`, `to_dict`, `load_from_dict`, `load_nested`, `get_helper`, `profile_spec`, ...) are no longer on it, nor is the `loader=` argument. `m.Investigation` is a `metaseed.facade.EntityType`, with the members `EntityHelper` had for interactive use; `create()` and calling the type raise `metaseed.api.ValidationError` where they raised pydantic's, a missing profile raises `ProfileNotFoundError` where it raised `SpecLoadError`, and `create()` no longer takes `skip_validation`. `metaseed.facade` no longer re-exports `EntityHelper`, `EntityNode`, `EntityStore` or `IDENTIFIER_FIELDS`; `validate_ontology_term` keeps its path.
- **MIAPPE declares the references three parent fields lacked** (#878). MIAPPE 1.1 `Study.investigation_id` and MIAPPE 1.1 and 1.2 `FactorValue.factor_id` named the record that holds them without declaring a `reference`, and everything that follows a parent link reads the reference, never the name: they were typed, never set from the parent, and never checked. They now reference `Investigation.unique_id` and `Factor.unique_id`. Under a Factor, a FactorValue's `factor_id` is its parent link, and a 1.1 Study's `investigation_id` is too, as in 1.2: shown *(auto)* and set from the parent (#879). Under an ObservationUnit, a FactorValue's `factor_id` names the Factor the value is a level of: still typed, and now checked. **Validation can report what it did not before:** a FactorValue under an ObservationUnit whose `factor_id` names no Factor in the dataset. A Study or a FactorValue whose stored link names another record than its holder has the link replaced on load, and the load reports it. The shipped examples have neither. The version numbers stay 1.1 and 1.2, MIAPPE's own; the 1.1 → 1.2 comparison lists five breaking changes instead of six. A shipped profile's field named after the type its entity is nested under must now declare the reference, unless it is the record's identifier; `tests/test_specs/test_a_field_named_after_its_holder_declares_it.py` is the gate.

### Fixed

- **The workbook greys a parent link only in the rows it links** (#878). A field can be the parent link under one holder and an ordinary value under another: a MIAPPE Person's `investigation_id` as a contact under the Investigation, its `study_id` as staff under a Study. The export greyed every such column down every row, so a cell to type in read *set from Belongs to*. Each row now greys the links of the record that holds it, and a column that is a link under some holders only says under which.

### Removed

- **`MetaseedClient.facade` and `MetaseedClient.from_facade`** (part of #484, ADR 008 step 4), deprecated since 0.78.0: a host uses the client's own methods, and `ProfileFacade(client)` puts a facade on a client.
- **`metaseed.repositories.helpers.update_parent_reference` and `remove_parent_reference`** (part of #484). Naming a child in its parent had two homes, the memory repository and the store's unlink; the store owns it now (`MetaseedClient.name_in_parent`, ADR 005).

## v0.90.0 (261223)

### Changed

- **A record's parent link follows the record it sits under** (#879). A single-valued reference to the type a record is nested under, such as a MIAPPE 1.2 Study's `investigation_id`, is its parent link. The Study form and its row form showed it as a text box and saved what was typed, so a Study could name one Investigation while it sat under another. The engine now sets the link from the parent when a record is added or saved, whatever the caller sent, and updates the children's links when the parent's identifier changes. A load or import sets it from the tree and reports each value it replaced: `MetaseedClient.load(..., on_relink=...)`, and the web and CLI imports list them in their result. An Excel import takes the parent from **Belongs to**; the workbook greys the link's column, with a note in its heading. Every form and table shows the link read-only, marked *(auto)*. One resolver decides which fields are links, `EntityHelper.parent_links`, used by the engine, the forms, the tables and the workbook. A list reference is never a link, so MIAPPE's `Event.observation_unit_ids` can be edited in the Event table again. `metaseed.web.tables.get_parent_id_fields` now takes the facade and the two entity types.

### Removed

- **`parent_ref`** (#877). A second name for `reference` that nothing read: documented as filled from the parent and hidden, it was neither. The Spec Builder's *Parent Ref* input and the MCP tools' `parent_ref` parameter are gone. A profile or draft that still has it loads with it read as `reference`, and is saved without it.

## v0.89.0 (261223)

### Fixed

- **A health-ri-core dataset's DCAT export is its catalogue** (#575). The export was a card built from the root's `dcat` annotations: one blank `dcat:Dataset` with a title, a description, a date and a licence, which broke the Health-RI core shapes on nine properties. A profile whose root entity is a `dcat:Catalog` now exports the dataset as its own graph: each record a node of its entity's class, each field with an ontology term a property, nested records linked by their parent field's property (`metaseed.dcat.profile_graph`). Values are typed by the field and, where the field type cannot say it, by the vocabulary. Plain email addresses are written as `mailto:` IRIs and stay plain in the dataset. IRI values are typed with their DCAT-AP 3 range. The shipped example conforms to the Health-RI core 2.0 shapes. Against DCAT-AP 3 it leaves ten ranges unmet that would need titles or labels metaseed has not read; `tests/test_dcat/test_dcat_ap_3_conformance.py` pins them. The `/dcat` page still shows the card.

## v0.88.0 (261223)

### Fixed

- **A field's note lists the profile's rules in the editor for a profile loaded by name** (hub #397). The notes of the form's labels and the tables' headings read `facade.profile_spec`, which is `None` for a profile loaded by name, so they left out every validation rule the exported workbook's notes list: 61 fields of MIAPPE's form. They now read the profile however it was given (`facade.resolve_profile_spec()`).
- **A profile passed in memory enforces a rule's enum, pattern and range** (#876). The loader copies those four constraints from a validation rule onto the field it names, because the engine leaves them to the field's model; `MetaseedClient.from_spec` and `ProfileFacade(name, spec=...)` skipped the copying, so such a rule was enforced nowhere: a value outside the rule's enum validated clean, and the editor offered a text box instead of the rule's values. metaseed-hub builds every dataset on a stored profile this way. A record already stored with such a value still loads, and Validate now reports it; a new record with one is refused. The copying is applied to a copy of the profile, so a Spec Builder draft does not gain constraints it does not declare. Measured: no shipped profile is affected, and the CropXR profiles of the 2026-12-10 hub backup and their current versions have no rule constraint their field lacks.
- **An export is named by its root record's identifier field** (hub #397). `MetaseedClient.export_filename` took a field called `unique_id` whatever the profile, so a Darwin Core download (keyed on `occurrenceID`) or an ISA one (`identifier`) was always named `YYMMDD-<profile>-<version>-export`. It now reads the field the profile makes the root entity's identifier.

### Added

- **`MetaseedClient.link_report()` and `EntityGraph.root_entity()`** (part of #484). The client reports a dataset's unplaced entities and link warnings, the report the CLI's `datasets links` and the MCP tool `validate_relationships` print; the CLI read `client._graph` to build it. `root_entity()`, formerly `_root_entity()`, is the profile's root entity from the supplied spec or the loader; the editing session read `_spec` and `_loader` to find it, a second copy of that rule.
- **`metaseed.web.tables`, the inline tables as a reusable element** (hub #397, ADR 013). `build_inline_tables(facade, entity_type, rows_by_field)` builds the tables under Related Entities from rows the host passes, with `inline_table`, `values_table` (a list of plain values), `table_columns`, `table_rows`, `stored_rows` (a record's stored children, with their node ids), `parent_reference_values` and `field_notes`. metaseed's editor passes the rows in its session, and metaseed-hub can pass its stored records instead of building the tables with a copy of its own. The functions replace `get_table_columns`, `get_table_column_info`, `format_table_rows` and `build_inline_tables` of `metaseed.ui.helpers` and `metaseed.ui.services.heading_note`.
- **`metaseed.ui_assets.stylesheet_text()` and `stamp_stylesheet()`** (#632). The first returns a split stylesheet's rules as a browser applies them, its parts joined in import order; the second writes each part's content hash into its import. Both take the entry stylesheet, metaseed's `style.css` by default, and are declared integration surface, for a host that tests its rules against metaseed's or splits its own stylesheet the same way.
- **A release runs metaseed-hub's suite against itself** (#699). The `hub-suite` job of the release workflow installs the wheels the tag built into the hub's locked environment and runs the hub's tests (without the browser tests), then checks `tests/hub_contract.py` against the hub's imports with `scripts/regenerate_hub_contract.py --check`. Publishing to PyPI waits for it. The contract resolved names only: when `check_entity_terms` made `source` required it passed while the hub's entity form raised `TypeError`, and it had fallen more than 30 names behind.
- **`metaseed.workbook.export.workbook_bytes` is declared for integrators** (hub #397), so metaseed-hub writes a workbook file with metaseed's function rather than a copy of it.

### Changed

- **No module outside the engine, the client and the facade reads their private members** (part of #484, ADR 008). The editing session, the MCP `create_dataset` and entity tools and the CLI read nine private members (`_instances`, `_spec`, `_loader`, `_root_entity`, `_graph`); they use the public ones. `tests/test_no_private_engine_reads.py` fails on a new such read. ADR 008 records how far the move behind the client has come.
- **The column naming the parent is shown in a table, read-only** (hub #397). A form's tables under Related Entities and the nested-list table left out the columns whose reference names the parent's type, such as a Study's `investigation_id`; they are now shown greyed out with the value filled from the parent, as metaseed-hub shows them. Such a cell is not editable, and the cell, bulk-edit and paste routes refuse to write the column, so a paste over it cannot move a row to another parent.
- **`style.css` is split into nine parts under the 1000-line limit** (#632). `style.css` holds only `@import` rules that load the parts in their former order, each by its content hash, so a browser that cached a part fetches it again when it changes; `make stylesheet` and a pre-commit hook write the hashes, and `tests/test_ui/test_stylesheet.py` fails while one is stale. The size gate has no exception left. The selector-once check now reads all parts together.
- **A Renovate run fails when it cannot push a branch or write its dashboard** (metaseed-hub#386). Its token was refused on every run since 2026-12-12 and each run still passed; the workflow now reads Renovate's log and fails on those errors.
- **The development requirement on linkml starts at 1.11** (was 1.9). A docutils update made the lockfile give Python 3.11 and 3.12 linkml 1.9.1, which fails to import against the current linkml-runtime, so every LinkML check failed there (#870). `tests/test_dependencies_are_declared_and_bounded.py` now fails when the lockfile holds two versions of a package a `pyproject.toml` here names. The lockfile takes docutils 0.23.2 on Python 3.13 and later.

## v0.87.0 (261222)

### Added

- **The Spec Builder's page frame is a template a host fills** (hub #426, ADR 012). `spec_builder/frame.html` holds `editor_frame`, the sidebar tabs and panels, the diagram and its toolbar, the entity panel, the preview and the add-entity and rule dialogs, which takes the host's parts as `sidebar_top`, `tabs`, `panels` and `actions`, and `editor_scripts`, the data the scripts read and the scripts. A page renders it with `metaseed.web.spec_editor.page_context(request, prefix, state, *, static_url)`, declared for metaseed-hub, which kept its own copy of the frame; that copy's script left out the editor functions the entity panel calls (hub #429). Every address in the frame comes from `editor_url` and `static_url`: metaseed's page loaded its panels from `/spec-builder/...` whatever its mount. `tests/test_web/test_spec_editor_frame.py` renders the frame under another root path and fails on an address outside it, on an inline handler that calls a function no script of the frame defines, and on a builder template that names `/spec-builder` or `/static` itself.

### Changed

- **The builder's toolbar wraps onto a second row** (hub #426) instead of running past the canvas, which clipped it: on a 1024-pixel window Fit and Show All could not be clicked, and with a host's actions added the hub lost Show All at 1280. No button breaks its label over two lines. `TestToolbar` in `tests/test_ui/test_spec_builder_selenium.py` fails on a toolbar control outside the window.
- **The builder's New Entity box opens the add-entity dialog when clicked** (hub #426), not only when dragged onto the canvas; the entity panel has **Hide**, and the toolbar offers **Docs CSV**, which the hub's copy of the frame had.
- **The editor core takes one markup and one form body** (hub #426). Its sidebar panels are matched by `id="tab-<name>"` alone, and the entity form is always posted whole; the `data-tab` panel variant and `updateEntityBody`, kept for the hub's copy, are gone. The `diagram_entities` template filter is gone too: `page_context` supplies the diagram data.

## v0.86.0 (261221)

### Changed

- **The Spec Builder MCP tools edit drafts addressed by name, in a store the host supplies** (hub #423, ADR 011). metaseed-hub defined its own copy of the 20 tools, which had drifted: metaseed's `spec_create` set a display name and an ontology and the hub's did not, the hub's server had no `spec_compare`, and the two took and returned different arguments. `metaseed.agent.mcp.tools.spec_builder.register_spec_builder_tools(mcp, open_store, *, local_files=False)` registers the one set against a `metaseed.agent.mcp.spec_drafts.SpecDraftStore`, both declared for the hub. **For metaseed's MCP clients this is a breaking change**: every tool that reads or edits a draft takes `draft`, the name `spec_create`, `spec_clone` or `spec_import_yaml` replied with; the entity tools take `entity` and `spec_add_field` takes `field` where they took `name`; an edit replies with the draft's address, its summary and its `issues`. The session keeps several drafts by name (`AppState.spec_drafts` replaces `spec_draft`), a new draft under a name in use is refused, `spec_set_metadata` with a new name moves the draft, and `list_spec_drafts` and `spec_delete_draft` are new. `spec_export` and `spec_save` write files only on a server registered with `local_files`, as `metaseed mcp` is.
- **`SpecBuilder.from_yaml` reads a LinkML schema** (hub #423). It validated the document as metaseed's own format only, so `spec_import_yaml` and `metaseed spec import` refused a LinkML schema the hub's import read; it now reads through `profile_from_document`, the one reader for a profile handed in. A document that is not a mapping is refused with what it is, not a validation dump.
- **No integration import is pending** (hub #395). metaseed-hub mounts metaseed's Spec Builder editor and no longer imports `validate_entity_name` and `validate_field_name` from `metaseed.specs.builder`, so their `PENDING` entry is gone; `tests/hub_contract.py` records the hub's `main` at d4b9a226. A consumer imports them from `metaseed.specs.naming`.

## v0.85.1 (261221)

### Added

- **A host can implement the declared ports** (hub #395). `DraftStore.open` returns a `SpecBuilderState` and `TermSource.capabilities` a `SourceCapabilities`, but neither class was declared, so a host implementing either port, as metaseed-hub does for `DraftStore`, could not import what it has to return. Both are declared now, and `tests/test_integration_surface.py` fails when a declared `Protocol` returns an undeclared metaseed type.

### Changed

- **The hub contract is read from the hub's `main` at a named commit** (hub #395). `scripts/regenerate_hub_contract.py` read the files checked out, so run from an unmerged hub branch it dropped names the deployed hub still imports, among them `validate_entity_name` and `validate_field_name` from `metaseed.specs.builder`, which this release moves to `metaseed.specs.naming`. It now reads `origin/main` from git and records `HUB_COMMIT`; the two names are pending on `metaseed.specs.builder` until the hub mounts metaseed's editor. `metaseed.integration_surface.allows` is the one rule metaseed's gate and the hub's coupling gate apply; the gate had refused a pending name in a module that also holds declared names.
- **A host's page asks the editor's address from `metaseed.web.spec_editor.editor_url`** (hub #395). The editor's templates took it from the mount's root path and the prefix, and metaseed's own Spec Builder page built it from `base_url`, so a page served under a configured `base_url` without a root path would have posted the partials elsewhere. Both use `editor_url(request, prefix)` now, declared for the hub, and a test fails on a template context that builds `editor_url` itself.
- **The name rules live in `metaseed.specs.naming`** (hub #395). `validate_entity_name`, `validate_field_name` and the new `validate_profile_name` with `PROFILE_NAME_PATTERN` moved out of `metaseed.specs.builder`, which passed the 1000-line limit; the two declared ones are declared there now. `metaseed.specs.builder` still imports the first two for its own checks, so an existing import runs, but a type checker reports it as not exported.
- **The entity editor refuses a SEEK role it does not know** (hub #395). The route turned a role outside `SEEK_ROLES` into none, which cleared the entity's SEEK mapping and saved the rest of the form; it now passes the role to `SpecBuilder.update_entity`, which refuses it, and the entity is left as it was. The refusal names the roles there are, as `SEEK settings not saved: role: role must be one of (...)`, instead of Pydantic's error text. metaseed-hub refused it on its own copy of the route, which it drops for this editor.
- **The metadata form refuses a profile name outside lowercase-hyphen form** (hub #395). Only the browser held a name to lowercase letters, digits and single hyphens, so a script could store `My Profile`. The route now checks the name with `metaseed.specs.naming.validate_profile_name`, which reads `PROFILE_NAME_PATTERN`, and the input's `pattern` is that same expression. An empty name still passes; saving asks for one. metaseed-hub converted the name on its own copy of the route, which it drops for this editor.

### Fixed

- **A download's name cannot add parameters to its header** (#863). Each download route wrote `Content-Disposition` itself, and the documentation download and the Excel and adapter exports put the profile name or the root record's `unique_id` in unchanged: a profile named `x"; filename*=UTF-8''evil.html` made the Markdown documentation download save as `evil.html-1.0.md`. Every download in metaseed and its SEEK plugin now names its file through `metaseed.web.downloads.attachment_headers`, declared for the hub, which keeps ASCII letters, digits, `.`, `_` and `-` and turns every other run, with the hyphens beside it, into one `-`; the two private `_safe_filename` copies are gone. `tests/test_web/test_downloads.py` fails on a `Content-Disposition` header written anywhere else.
- **The Spec Builder's Notes tab draws no card inside the panel** (#861). `style.css` defined 11 selectors twice at the top level, and the cascade merged each pair: a `.notes-container` rule left from a removed notes page added a background, padding and a shadow to the sidebar's notes. Each selector has one rule now, holding the values that applied before, except that the notes page's 15 unused classes and its `.notes-container` rule are gone. `tests/test_ui/test_stylesheet.py` fails on a selector defined twice.

## v0.85.0 (261220)

### Added

- **`term_finding` and `Kind` are declared integration surface** (hub #393). `metaseed.validators.term_finding.term_finding` is the one rule from a term verdict to a finding, which metaseed's validators already use. Declaring it lets the hub's form validation ask it instead of reading `is_problem` itself; `Kind` tells a not-checked finding apart from an error.

- **The Spec Builder editor is a reusable element a host mounts** (#857, ADR 010). `metaseed.web.spec_editor.create_spec_editor_router(templates, store, *, prefix)` returns the editing routes (entities, fields, validation rules, profile metadata and notes, the diagram data, the YAML preview and its *Apply*, the downloads). It needs the `ui` extra, as the web interface does. Through `DraftStore`, the host supplies the draft a request edits (`open`, which may refuse a viewer) and stores each edit (`commit`). The partials post to the `editor_url` the router gives them, instead of naming `/spec-builder` themselves. metaseed's web interface mounts it with `SessionDraftStore`, which keeps edits in memory until **Save** as before. metaseed-hub can now mount the same editor on its draft table and drop its copy, which had drifted (hub #395). Both are declared integration surface, as is `metaseed.specs.field_form.FieldForm`.
- **The entity editor sets an entity's SEEK template and Extended Metadata type** (#857). `SpecBuilder.update_entity` takes `seek_template` and `seek_extended_metadata` beside `seek_role`; only metaseed-hub's copy of the editor had these inputs.

### Changed

- **The field editor refuses a number it cannot read** (#857). `FieldForm` dropped an unreadable minimum, maximum or length to nothing, which cleared the constraint without a word; it now raises `ValueError` naming the input (`Minimum must be a number`), and the editor shows it with the field unchanged. The rule editor reads its numbers through the same `parse_number` and `parse_whole_number`, so it names a typo the same way.
- **An edit the Spec Builder refuses changes nothing** (#857). Each editing route edits a copy of the specification and keeps it only when every step succeeds: a refused rename in the entity editor no longer leaves the description it applied first.
- **The metadata form refuses a profile version the loader refuses** (#857). It stored `v1.0` or `1.2-draft`, and the draft then failed to load. The route checks the version with `check_profile_version`; `SpecBuilder.set_metadata` still accepts one and `validate()` reports it, so an agent's draft stays editable.
- **No pending integration imports are left** (hub #413). The hub reads the packaged directories from `metaseed.ui_assets` and imports nothing from `metaseed.ui`, so that entry leaves `metaseed.integration_surface.PENDING`, which is now empty. `tests/hub_contract.py` is regenerated from the hub, and `tests/test_integration_surface.py` fails if the hub imports `metaseed.ui` again.

## v0.84.0 (261219)

### Added

- **`metaseed.ui_assets` names the web interface's packaged template and static directories** (#849). `STATIC_DIR` and `TEMPLATES_DIR` are declared integration surface: the web interface mounts them, and a host that serves metaseed's pages and scripts beside its own reads them without importing the web package (`tests/test_modularity.py` holds that). `ui/app.py` and `metaseed.ui.get_templates_dir()` each built these paths themselves; the app now reads the module, and `get_templates_dir`, which nothing called, is removed. The hub's import of `metaseed.ui` stays pending until it reads the module (hub #413).

### Removed

- **`metaseed.ui.get_templates_dir()`** (#849). Nothing called it; `metaseed.ui_assets.TEMPLATES_DIR` names the same directory.

### Fixed

- **A permissive write stores a valid value as its field's type** (#851). `skip_validation=True`, which every import and form save uses, built the instance with `model_construct` and kept every value as given: a valid date stayed the text `"2024-01-02"`, `"3"` in an integer field stayed text, and every dump warned that a `date` was a `str` (the PRIDE import printed this for each project). `EntityHelper.create` now converts a value in a date, datetime, integer, float or boolean field through the model's own field type when the field accepts it, and keeps the value as typed otherwise, for validation to report. For all 18 shipped examples the serialized data and the validation findings are unchanged; the suite's warnings fell from 332 to 137.

## v0.83.1 (261218)

### Fixed

- **An imported PARTIAL PRIDE project is complete but for the reason PRIDE does not publish** (#825). Since 0.83.0 runs PRIDE's submission rules in a dataset's validation, every public project deposited as PARTIAL reported `reason_for_partial`, which a submission requires and PRIDE's archive API does not serve. The finding now says so, so the person adds the reason before submitting again; the live test expects exactly this one finding for three public PARTIAL projects. `metaseed-pride` and `metaseed-metabolights` 0.83.0 were not published (the PRIDE live suite failed on this, MetaboLights' web service was down), so `metaseed[all]==0.83.0` cannot be installed; 0.83.1 publishes all plugins.

## v0.83.0 (261218)

### Added

- **`SpecBuilder.summary()`** (#793). The summary every spec-authoring MCP tool returns (name, version, display name, root entity, each entity's field names, rule names) is a method of the builder instead of a private helper of the MCP tools, so a host with its own MCP server (metaseed-hub) reuses it without importing the MCP application. `current_request` and `SPEC_BUILDING_INSTRUCTIONS` are declared for such a host.
- **A declared integration surface** (#792). `metaseed.integration_surface.DECLARED` names the modules and names metaseed-hub and the plugins may import beyond `metaseed.__all__`; the change policy applies to them, and the API contract lists them under *Integration surface*. `PENDING` lists the imports that exist today but are to go, each with its issue (#793, #794, #795, hub #402). `tests/test_integration_surface.py` fails when a plugin or the hub imports anything else, when a listed name does not resolve, and when the contract page differs from the lists. A second gate, `tests/test_application_packages_hold_no_library_code.py`, fails when a module under `metaseed.ui`, `metaseed.cli` or `metaseed.agent` that uses no application framework is imported by another application, a plugin or the hub (#791). Also declared, for the hub release that takes this one: `installed_templates`, `validate_entity_name`, `validate_field_name`, `list_available_templates`, `documentation_file` with `DOCUMENTATION_FORMATS`, `heading_note` (`metaseed.specs.heading_note`), `comparison_report` (`metaseed.specs.merge`), `bump_satisfies`, and the workbook writer and reader (`metaseed.workbook.export`, `metaseed.workbook.reader`). The one pending import left is the hub's of `metaseed.ui`, for the packaged templates and static files (#849).
- **The CLI reference is generated from the commands** (#512). `docs/api/cli-reference.md` lists all 98 commands with their arguments and options, from the same help text `--help` prints (`make cli-reference`). The hand-kept table it replaces named 37 of them and had drifted. Every command, argument and option now has help text: 51 options had none, among them `--profile` and `--version`, now defined once (`metaseed.cli.options`) and saying what an omitted value means. A wrong *Global Options* table, which listed a `--version` that does not exist, is gone.
- **`metaseed.seek.templates.installed_templates` reports each Template of a profile's download as the push finds it on an instance**: installed, with the id the push uses, including a Template installed from a download made before titles carried the version; ambiguous, with the ids of the Templates sharing the title; or missing. For metaseed-hub's SEEK page, which compared titles exactly (sorenwacker/metaseed-hub#350). The push's ambiguity check now uses it.
- **`spec_export` (MCP) and `metaseed spec export` (CLI) export a specification as Markdown or an Excel workbook** (#565). They write the documentation the web spec builder and profile explorer download, for a draft or a built-in or saved profile, to a new file or as the result. The exporter moved from `metaseed.ui.services.spec_documentation` to `metaseed.specs.documentation`, and the column heading note to `metaseed.specs.heading_note`, so the web interface and the MCP use one exporter.
- **The SEEK page offers SEEK's FAIR Data Station route for Extended Metadata Types and says it builds a flat model** (#529). Beside the JSON files, the page offers the model .ttl for SEEK's *FAIR Data Station RDF file* tab (it named the tab *FAIR DS TTL*) and says what it produces: one upload, after which SEEK builds `FDS Study - <profile> <version>` and `FDS Assay - <profile> <version>`, one Assay type for every assay entity, every attribute a String, with no Controlled Vocabularies and no nested types. It says the tab appears only once an administrator enables *FAIR Data Station*. **Check SEEK** lists such types of the selected profile and version with their ids, and says the sync fills them for an entity while no type of its own title is installed. Not yet verified against a live SEEK.

### Changed

- **No function but a registrar exceeds the complexity limit** (#629). `to_graph`, the FAIR Data Station export, the reference picker's option collector and the nested row form's open and save handlers were over ruff's `C901` limit of 15 (41, 22, 20, 17, 16) and are split; their output for every shipped example is unchanged. The two row-form handlers built the same form context in full and now share one builder. `tests/test_lint_exceptions_state_a_reason.py` fails when a `C901` exception sits on anything but a `register_*` function, and `docs/development/contributing.md` states the lint-exception rules.
- **The comparison report says what breaks a dataset** (#768). `metaseed compare` and the web interface's MD, CSV and HTML downloads report two profiles from `compare_specs`, the comparison the save check and the MCP `spec_compare` tool use: the required version bump and whether the declared one is enough, the breaking changes, the compatible changes by entity, and metadata changes as counts per attribute. For MIAPPE 1.1 to 1.2 that is six breaking changes ahead of the codename changes, where the old report had about 150 rows with nothing marked as breaking. The CSV has one row per change. Three or more profiles keep the matrix, now with a status legend, a *Fields not in every profile* count, and the profiles that hold a field named where only some do. The CLI writes only the report to standard output. `metaseed.specs.merge.comparison_report` and `ChangeReport` are the Python entries; `metaseed.specs.versioning.bump_satisfies` replaces the MCP tool's private bump ranking. The Compare request of the web interface no longer returns report text the page never used.
- **The SEEK import is documented as a library call only** (#837, review R079). `metaseed.seek.import_from_seek` brings an Investigation back on a profile derived from the instance, not on the profile it was pushed with, so no page, command or tool offers it; `docs/architecture/seek-export.md` says so, and a test holds the statement and the code together.
- **The profile comparison reads the profile's and an entity's attributes from their models** (#836, review R094). The profile attributes it compared were a hand-kept list without `seek`: two profiles differing in their SEEK template group compared as identical, with bump `none`. Every attribute without a rule of its own is now compared as metadata (compatible, MINOR), so one added to the format cannot change unseen.
- **The Spec Builder opens a spec and its notes through its persistence** (#836, review R098). It listed specs through the `SpecPersistence` it was given but opened them, and read their `notes.md`, from the filesystem. The port gains `load_notes`, `create_app(spec_persistence=...)` passes an implementation through, and `clone_spec` is removed: `SpecPersistence.load_template` does its job.
- **One answer to what the caller holds on the hub** (#834, review R088). `metaseed hub profiles`, the profile panel and `unpublish` each chose the caller's entry, with three defaults for an entry the hub does not mark `mine`; the page treated it as the caller's. `metaseed.hub.profiles.caller_entries` decides it once (an unmarked entry is not the caller's), and `ProfilePushOutcome.message` words a push for the command line and the page alike.
- **An entity's identifier is read from `identifying_field` everywhere** (#834, review R085). `profile relationships`, the MCP profile tools and dataset validation read only the declared `is_identifier` marker, while node keys also infer one: a reference naming only an entity whose identifier is inferred was reported as not found. Stored datasets (12, 8 issues) and the shipped examples (18, 0 issues) report the same before and after.
- **One builder of the MCP context** (#834, review R084). `metaseed.agent.mcp.context.session_context` builds it for the MCP server and the web interface; the interface had a second copy of the wiring.
- **The editing session is the core package `metaseed.session`** (#795, ADR 009). `AppState` and `TreeNode` (`metaseed.session.state`), `SpecBuilderState` (`.spec_builder`), the dataset helpers (`.datasets`), `DatasetManager` and its factory (`.dataset_manager`), `EntityService` (`.entities`) and the nested-row helpers (`.nested_items`) moved out of `metaseed.ui`; none imports a web framework or an application. The MCP server imports them from the core, and `metaseed.agent.mcp.ui_session` is removed. A manager announces an auto-save through an injected `notifier` instead of importing the web interface's websocket; the web interface sets it on the factory it is composed with. `resolve_dataset_manager`, which reads the FastAPI application, is `metaseed.ui.dataset_access.resolve_dataset_manager`. `AppState` and `TreeNode` are declared integration surface. The old paths, `metaseed.ui.state` included, are gone.
- **A plugin's host interface** (#794). A plugin's commands import the core CLI's option types, output helpers, exit codes and workspace readers from `metaseed.cli.plugin_host`, the one module of `metaseed.cli` declared for plugins; its pages read the session only through the injected `get_state()`. The open dataset's name is the public field `AppState.dataset_name`; `metaseed.ui.datasets.get_current_dataset_name` and `set_current_dataset_name`, which wrapped a private `_current_dataset`, are removed. `tests/test_integration_surface.py` fails when a plugin imports `metaseed.cli`, `metaseed.ui` or `metaseed.agent` at run time otherwise, and the GET-only gate now counts an assignment to `dataset_name` as a state change.
- **`metaseed._http` is `metaseed.http_retry`** (#792). The retrying GET helpers the import plugins use (`request_json`, `request_text`) now have a public, declared name. The plugins are released with the same metaseed version, so none imports the old path.
- **The extraction library is `metaseed.extraction`** (#791). `parse_file`, `ExtractionContext`, the column mapping (`suggest_mapping`, `create_mapping`, ...) and the file parsers moved from `metaseed.agent.core`, `metaseed.agent.mapping` and `metaseed.agent.parsers` to `metaseed.extraction.core`, `.mapping` and `.parsers`; `from metaseed.extraction import parse_file` replaces `from metaseed.agent import parse_file`. `metaseed.agent` now holds only the MCP server. Neither path is part of the public API (`metaseed.__all__`), and no plugin or the hub imports them.
- **The SEEK CLI and page pick the target project in one function** (#805). `metaseed.seek.target_project_id(client, requested=, configured=)` takes the project given for the action, else the one saved in the plugin settings, else the instance's first project; `seek provision`, `seek sync` and the SEEK page's Provision and Push each wrote this rule out themselves. Each caller passes the project its own settings hold. The CLI's JSON output now gives `project` as a string.
- **One function decides a specification's documentation files** (#791). `metaseed.specs.documentation.documentation_file(spec, format)` returns a format's content, media type and file name; the web interface's downloads, `metaseed spec export` and the `spec_export` MCP tool all serve it. Before, each chose them itself: the web offered a fields CSV the other two refused, and the MCP tool named a workbook without replacing `/`. `csv` is now a format of all three, `profile_documentation` is replaced by `documentation_file`, and `metaseed spec export` prints a text format exactly, without an extra blank line.
- **`MetaseedClient.to_graph()` lists the profile's entity types, and `MetaseedClient.export_filename(extension)` names a download** (#791, review R097). Both were rules of the web interface's session services, `build_graph(state)` and `generate_filename(state)`, which took an `AppState`, so metaseed-hub, which holds a facade, kept a copy of each. The two session functions are removed and the web interface reads the client; the hub can drop its copies once it takes this release.
- The Excel import's reader, `workbook_to_payload`, moved from `metaseed.ui.services.import_excel` to `metaseed.workbook.reader`, next to the writer, so the workbook format has one home outside the web interface and imports without FastAPI. A gate fails when a web module imports openpyxl at run time (#791).
- **`metaseed.validate()` runs `EntityChecks` and the walk `metaseed check` uses** (#727). It had a recursion of its own and an inline copy of the per-record checks for `cascade=False`. Its errors are the same on all 17 shipped examples (a test holds it to `check`'s); within one record, constraint errors now come before the rules' errors. The walk is `metaseed.validators.tree.walk_records`.
- **A page that loads metaseed's scripts loads `static/js/escape.js` first** (#722). `escapeHtml`, defined in five scripts in four different ways, is now defined once there, beside `safeUrl`; `lookup.js`, `graph.js`, `dataset.js`, `core.js`, `explore-panel.js` and `ontology-autocomplete.js` call it without defining it. A host that serves these scripts, as metaseed-hub does, must add `<script src=".../static/js/escape.js">` before them, or they stop at a `ReferenceError`.
- **SEEK property IRIs name a field's meaning or its profile, not a bare name** (#609). Every field went to SEEK as `http://schema.org/<field name>`, an IRI schema.org does not define for most names, and SEEK identifies a FAIR Data Station type by these PIDs: two unrelated profiles with a field of one name became one type. A field's IRI is now its `ontology_term` when that is a full IRI or a CURIE with a prefix the profile declares (and no other field shares it), else `urn:metaseed:profile:<profile>:<version>#<field>`. No shipped profile declares namespaces for its terms, so all their fields take the second form. The model `.ttl`, the data `.ttl` and provisioned Sample Types take it from `metaseed.seek.naming.property_iris`, which replaces `property_uri`. On a SEEK with types from an earlier `.ttl` upload, the next upload previews new types beside them; the sync still finds the old ones by title. Sample Types provisioned earlier keep their PIDs.
- **MetaboLights metabolite identifiers may come from HMDB and LIPID MAPS** (#561). `Metabolite.database_identifier` accepted only `CHEBI:<digits>`, while MetaboLights' MAFs also identify compounds in HMDB and LIPID MAPS, several to a cell, mostly with the MAF's `database` column empty. It now accepts ChEBI, HMDB and LIPID MAPS identifiers, recognised by their prefix, separated by `;` or `|` (rule `metabolite_identifier_format`, replacing `chebi_format`). New fields `database` and `database_version` keep the MAF columns of those names through import and export. The OLS4 check looks up only the ChEBI identifiers, one by one. Measured on 2026-12-12 against 40 randomly sampled public studies plus MTBLS1, MTBLS13810 and MTBLS16426: identifiers failing the check fell from 19,631 to 7,942 of 26,605, studies passing rose from 20 to 22 of 33, and none got worse. What still fails names no public database: `HMDB` without a number, laboratory codes, mass and retention-time codes, pathway ids, and KEGG or METLIN numbers whose form does not name their database.
- **A DCAT card takes no title from the dataset name** (#600). A record whose dataset and catalogue metadata give no title went out with the storage name as `dct:title` (`darwin-core-1_0-example`), which a DCAT-AP validator accepted. It now carries no `dct:title`, so the record shows as incomplete until a title is set (`metaseed dcat set --title`, or the panel's catalogue metadata editor). The dataset name stays the identifier. Of the shipped examples, Darwin Core 1.0 and DiSSCo 0.4 are affected; the notice no longer says the name stands in.
- **Each Extended Metadata Type file name starts with its upload round** (#528): `1-nested_location.json`, `2-cropxr_combined_study_3_0_0.json`. A type that links a nested type names it by its id on the connected SEEK, so its file is offered only after the nested types are installed; the SEEK page now says the setup takes two rounds and shows each type's round, and a set of files handed to an administrator sorts in upload order. `metaseed seek extended-metadata` writes the same names.

### Fixed

- **A form with unsaved changes asks before it is left** (#845). In the web interface, typing into a record form or a nested row form and then opening one of its rows, going back, following the breadcrumb or choosing another record replaced the form and lost what was typed, without a word. Such a form now asks *This form has changes that are not saved. Leave it and lose them?* first, and leaving the page asks through the browser's own prompt; saving, a cell of an inline table and **+ Add** do not ask (`static/js/unsaved-form.js`, forms marked `data-unsaved-warning`).
- **A row saved inside a row of a nested form is stored, or the form says it is not** (#844). In the web interface, an ObservationUnit row added in a Study row's form and saved there was listed and confirmed as *Saved*, and never stored: the Study row carried the unit's blank cells to the Study model, which refused the Study, and the save reported only the write of the file. The rows of the open nested forms are now stored as records under the record their row becomes, at every depth (`metaseed.ui.helpers.validation.store_rows_under`), `metaseed.forms.row_values` reads the rows inside a row as it reads the row, and a save that leaves a row unstored answers *Not saved* with the reason. The open record's own Save still stores its rows one level deep: re-saving every record of the four local datasets and the 18 shipped examples writes the same files before and after. A browser test walks a Study and an ObservationUnit inside it to the dataset file.
- **A command names the plugin a missing profile comes from** (#664). The command line's own check said only `Unknown profile 'pride'`; it now ends with `Install metaseed[pride] to use it.`, as the library's `ProfileNotFoundError` does, through one helper, `metaseed.specs.loader.not_found_message`. A profile that is there but fails the current rules was already reported with its problem rather than as not found (#759).
- **One bad identifier is one error** (#835, review R099). A declared pattern on a `string` identifier was checked by the model and again by the engine, so `bad id!` came back twice in every profile that declares one (MIAPPE, SEEK). The engine now leaves a pattern the model checks to the model.
- **An OLS outage during a term lookup is a `TermSourceUnavailableError`** (#835, review R092). `OntologyServiceError` was a plain `Exception`, while every other OLS request raised the outage type; it is now a subclass, so one `except` catches every outage.
- **`metaseed check` on a stored dataset whose profile cannot load names the profile** (#835, review R087), with exit code 3, through `metaseed.cli.workspace.client_for`, the helper every command opening a saved dataset uses. It ended in a traceback.
- **The dataset-level checks see every child of a parent** (#834, review R086). They embedded children through a second copy of `data_with_children` without its list branch, so a parent whose list field was stored as `null` kept only its last child, and a broken reference in an earlier one went unreported. `data_with_children(..., nested=True)` serves both.
- **A value is not changed on the way in** (#833, reviews R082, R089, R090, R091). An integer above 2^53 kept its value when extracted (it went through `float`); `metaseed plugin config --set` stores a value exactly as typed instead of parsing it as JSON; a number the form cannot read is kept as typed and reported by Validate instead of being dropped; building a model for validation leaves the caller's dictionary as it was, where it replaced the nested records in it with model instances.
- **`metaseed check` on a document or a directory ran no plugin checks** (#830). It now runs the profile's plugin checks (PRIDE's submission rules, the CV-term lookups) on the records it read, through `metaseed.api.validation.document_check_findings`, which loads them into one client and calls the function `MetaseedClient.validate()` uses; a disabled plugin's checks do not run. `DatasetValidationResult.records` holds each read file's document and entity type. Measured over the 18 shipped examples read as documents: no new errors; the PRIDE and MetaboLights examples each gain 3 "not checked" warnings when no term service can be reached.
- **Saving a nested form two or more levels down answered 404 "Row not found"** (#828). The save looked for the form's row like opening a row does, by the parent type, and fell back to the open record's rows. It now reads the rows the open form sits in (`form_rows`), at any depth, so Save and Save & Back work for an Observation Unit inside a Study and a Sample inside that. A save that does not name the open form is refused with 404; before, it wrote into whichever row the open record held at that index.
- **The MetaboLights examples opened as invalid datasets** (#829). Both held two study design descriptors where their profile requires three; each now also names liquid chromatography-mass spectrometry. A new gate validates every shipped example against its own profile, plugin checks off; the other 16 already passed.
- **Validate runs the checks a plugin adds for its profile in every host** (#825). PRIDE's ProteomeXchange submission rules and the PRIDE and MetaboLights CV-term lookups ran only in `metaseed validate <file>`; `MetaseedClient.validate()`, and so the web interface's **Validate**, MCP `validate_dataset`, `metaseed dataset validate` and `metaseed check` on a saved dataset file, did not. They now run inside `validate()` (`profile_check_findings`, each through `adapters.run_check`), with the host's adapter switch, so a disabled plugin's checks do not run; a CV term no source could be asked about is a warning. A PRIDE dataset without a lab head among its contacts is now invalid where it passed: the shipped PRIDE 1.0 and 2.0 examples were, and now name their lab head with the role `lab head` instead of `principal investigator`. The MetaboLights examples gain three *not checked* CV terms when the term service is unreachable and no issue.
- **An unchanged dataset stored on the hub as a tree compared as changed** (#824). The hub sync flattened a stored tree with its own reader, which named every parent by record id, while a saved dataset names a parent by its identifier where that is unique; a push plan said "differs" and a pull saved a second copy beside the first. A tree is now read with `MetaseedClient.load` and written as `MetaseedClient.serialize` writes a saved dataset. Measured over the 18 shipped examples, each compared with its own hub tree now plans identical; a child moved to another parent still differs. Reading a tree needs its profile: a pull of a dataset whose profile is not installed is refused, naming the profile, where before it saved a dataset nothing here could open. The web interface and `metaseed hub pull-dataset` pull through one function, `metaseed.hub.sync.pull_dataset`; `HubRecord.as_dataset` is removed.
- **A BrAPI variable observed in several studies is an ObservedVariable in each** (#801). Observations deduplicated their variable by id alone, so every study after the first that measured it had none, and a variable `/variables` defined for one study was never created for another. Variables from `/variables` and from observations now share one set of (study, variable) pairs.
- **A MetaboLights assay no longer receives another assay's metabolites or data files** (#809). When an assay named no MAF or `a_*` file, or one the study does not hold, the study's only file of that kind stood in, so in a two-assay study with one MAF both assays got its metabolites and the export wrote them into both MAFs. The stand-in now applies only to a study's only assay; one function picks both kinds of file.
- **Save & Back from a nested form shows the table as opening it does** (#822). The route built the table's context itself and left out the column metadata and the nested-edit context, so the table it showed had text boxes for allowed-value columns, no term or reference lookup, no required markers, and a Back button to the root form. `table_context` in `ui/helpers/table_helpers.py` is now the one builder, used by opening the table, a bulk edit (which had also left out the reference lookups) and Save & Back; `tests/test_ui/test_one_table_context.py` fails when a route renders `partials/table.html` with a context of its own.
- **The hub routes wait for the hub off the event loop** (#817). Every route of the hub panel was `async def` and called the blocking hub client on the event loop, so a slow or unreachable hub stalled every other request of the web interface, the graph and Validate included, for up to the 30 s timeout. Each hub call now runs through `run_in_threadpool`, as the repository import does (#391); `tests/test_ui/test_hub_routes_wait_off_the_event_loop.py` drives every registered hub route and fails when one calls the hub on the loop.
- **A BrAPI unit sent with a numeric `observationUnitDbId` keeps its treatments** (#797). The mapper stored units under the number and looked them up by its text, so every Factor and FactorValue was dropped without notice. Every `DbId` is now read as text once, when the records enter the mapper; a test builds the same records with numeric and text ids and requires the same dataset.
- **A disabled adapter offers no import, export or check** (#798). `metaseed plugin disable` and the Plugins page toggle hid an adapter's command group and pages, but its export buttons, its importer and its `validate` checks were still offered and their routes still ran: `actions_for_profile`, `import_action_for_profile`, `importable_profiles` and `fetch_record` looked only at whether the extra was installed. They take the host's switch as `enabled`; the web interface, the MCP server (`MCPContext.adapter_enabled`) and the command line pass `Settings.adapter_enabled`, and `tests/test_a_disabled_adapter_offers_nothing.py` fails when code in `metaseed` calls them without it. A host with no switch, such as metaseed-hub, passes nothing and is offered every installed adapter, as before.
- **An ENA run or analysis keeps its own publication date, status and submission** (#804). The record columns ENA publishes on every result (`first_public`, `first_created`, `last_updated`, `status`, `submission_accession`, `submission_tool`, `tag`, `description`) were routed to the Sample by the `result=sample` column list, written from the first row of a sample only and dropped for every further run or analysis of it. They now belong to the row's Run or Analysis. An import of PRJNA273563 moves 5,680 attributes from its samples to its runs and its analysis.
- **Removing an ontology from a field is a breaking change** (#778). The term check accepts a value of an `ontology_term` field only from the ontologies the field names, but the comparator filed `ontologies` with the cosmetic attributes, so narrowing them passed the version check as a minor change. A field's `ontologies` is now compared as an allowed set, like an enum: introducing it or removing an ontology is `ontologies_narrowed` (breaking), adding one or dropping the list is `ontologies_widened` (compatible), and ids are compared without regard to case. Among the shipped profiles, MIAPPE 1.1 to 1.2 narrows one field (`ObservedVariable.trait_accession_number` drops CO_322); no version check runs between those two.
- **Extraction refuses a mapping to a column or field that does not exist** (#807). A mapped column the table did not have was read as an empty cell, so its field was missing from every record while `extract_entities` (MCP) and `metaseed extract run` reported a count and no errors; a mapped field the entity did not have was skipped the same way. `ExtractionContext.extract_entities` now raises `ValueError` before the first row, naming each unknown column with the table's headers and each unknown field with the entity; the MCP tool returns it as `error` and `extract run` exits with an input error.
- **A MetaboLights import no longer drops its ISA-Tab tables on a network failure** (#808). Every failure to fetch the study's download directory or files was read as "not public", so a timeout or a `503` returned a dataset without its Samples, DataFiles and Metabolites, and the files were fetched around the retrying helper. They now go through `metaseed._http.request_text` (the retry loop `request_json` uses); only a `404` on the directory means not public and is logged; any other failure fails the import. `tests/test_http.py` fails when an importer client makes a request around the helper.
- **MCP reference auto-fill fills only a single-valued reference the caller left out** (#814). With exactly one candidate in the dataset, `create_entity` and `batch_create` wrote the candidate's scalar identifier into list-valued references too (MIAPPE 1.1 `Event.observation_unit_ids`), so validation failed on a field the caller never sent, and an explicit `[]` was overwritten the same way. A reference to the entity's own type (Darwin Core `Event.parentEventID`) was linked to the one other record of that type. Auto-fill now skips list-valued references and references to the entity's own type, and leaves every field the caller sent, `[]` and `null` included, as sent.
- **The SEEK page answers a profile version it does not have with *Unknown profile requested.*** (#823). The profile loader raised `SpecLoadError` for an unknown version, which no route handled, so the ISA Templates and model .ttl downloads, the Extended Metadata list and file, and **Check SEEK** answered 500 and their panels stayed empty. The page's one loader now turns a load failure into the error every route reports; a test fails if a route loads a profile another way.
- **A SEEK push counts the records it creates, and a re-push's progress reaches its total** (#820). `SyncResult.created_count` was everything the push touched minus the reuse ledger; a reused Registered Data file value is in the ledger but in no per-kind count, and assay streams were in neither, so a re-push that created an Assay and its stream beside a reused data file reported 0 created. Every create now goes through `CreationLedger`, which records it in the new `SyncResult.created`, and `created_count` is its length: Investigations, Studies, Assays, assay streams, Sample Types, Samples, Data Files and SOPs. `SyncResult.synced_count`, used only for the old derivation, is removed. A reused Investigation returned before the progress counter advanced, so progress on a re-push ended one short per reused Investigation; it now reaches the shared counter.
- **`metaseed seek provision` gives vocabulary terms the ontology IRIs the SEEK page gives them** (#805). The command built its plan without a term source, so it created Controlled Vocabularies with label-only terms, and the page, which reuses a vocabulary by title, never added the IRIs afterwards. Both now call `metaseed.seek.provision_profile`, which builds the plan with the caller's term source (the configured sources, for both) and executes it. A test fails if anything else in the plugin executes a provisioning plan, or builds one outside the label-only preview.
- **A SEEK re-push creates a missing Assay as the first push would have, and every assay stream takes the push's sharing level** (#799). A SEEK Assay of a profile Assay's chain that an earlier push did not reach was created as an experimental assay of the default type, without the record's Extended Metadata, and in the Study's stream, where SEEK spliced it into another Assay's line. A profile Assay is now planned once (`AssayPlan`: class, type, Extended Metadata, enclosing stream) and creation and reuse both follow the plan; the missing member goes in the stream its chain was placed in, found by title. Streams were created without the sharing level, so with `download` the Investigation, Studies and Assays were shared and the streams holding the Assays stayed private; `streams.create_stream` is now the one place a stream is created and passes it. A test fails if a second function calls `create_isa_assay`.
- **A SEEK push missing an instance vocabulary writes nothing** (#789). The check for a column's `seek_controlled_vocab` reported the missing vocabulary and the push went on to create the placeholder Sample Type, the Investigation and the rest. Every check that can refuse a push now runs in one function before the first write, and the push has one exit before it.
- **The merge package describes `FieldDiff.values`, `MIN_PROFILES` and `_attribute_changes` as they work** (#787). `values` maps each differing attribute to each profile's value and is typed so; `MIN_PROFILES` is the minimum for a merge and the CLI's `compare`, while `compare()` takes one profile; `_attribute_changes` takes a `FieldDiff`.
- **An entity whose fields conflict is shown as a conflict** (#785). The comparator called every entity present in more than one profile `modified` when it differed, so the explorer's purple *conflict* state, its thicker border, and the reports' conflict badge and icon never appeared. An entity with a conflicting field is now `conflict`; `modified_entities` still counts both. The graph script draws the border width the server sends instead of deciding it, and the visualizer no longer builds an unused, unescaped tooltip. Measured: across 210 comparisons of installed profiles, 363 entities change from amber to purple; merges are unaffected.
- **The merger takes an injected loader, versions numerically and handles a refused field one way** (#783). `merge` accepts the `loader` that `compare` accepts, and the second module-level `merger.merge` is gone. The merged profile's `spec_version` is the numerically highest of its sources' (`0.10` above `0.9`), through `version_sort_key`, which also replaces the loader's private copy. A field a strategy refuses is listed in `unresolved_conflicts` whatever its difference; an identical or one-sided field was taken from the first profile without a word. Measured: 330 merges of installed profile pairs under every strategy give identical output.
- **A `conditional` rule with a comparison checks a range instead of failing every record** (#781). The engine built a `type: conditional` rule's condition as presence logic even when it was a comparison, so `end_date >= start_date` (the Spec Builder's own placeholder under *Conditional*) read `>=` as a field and flagged every record. A condition now means one thing whatever the rule's type: a comparison is a date or numeric range, anything else presence logic, decided in one engine helper. A range built from an untyped condition now reports the rule's own name, as every other spec-built rule does, instead of `date_range`. Measured: no installed profile declares `conditional` on a comparison, and every shipped example and stored dataset validates with the same issues.
- **`prefer_<profile>` must name a merged profile** (#779). A preferred profile that was not among those merged (`prefer_miappe` without a version, or a typo) matched no field, so the merge ran as `first_wins` while reporting `prefer_miappe` as its strategy. The merge is now refused before any field is resolved, the message lists the merged profiles, and `metaseed merge` exits with code 2.
- **A field's `options` are suggested values; its allowed values are `constraints.enum`** (#776). `FieldSpec.allowed_values()` read `options` before the enum, so the entity form, the tables, the workbook, the heading note, the LinkML export and `compare_specs` treated suggestions as the allowed values, while validation never checked them. Now `allowed_values()` is the enum alone; `FieldSpec.describe()` and the client's `FieldInfo` report `allowed_values` and `options` apart; a field with suggestions is a text box that lists them as you type, and its workbook column a dropdown that accepts any value; the heading note says *Suggested values*; a change to `options` is compatible metadata. A LinkML enum range, a closed list for LinkML's tools, is read as `constraints.enum`, and `options` are written as an annotation. REMBI 1.5's five lists, authored as `options` and written as enum ranges by the LinkML conversion (#477), are suggestions again. The Spec Builder's *Options* is labelled *Suggested Values*. Measured: every field of every installed profile, every shipped example and every stored dataset validate as before. Finding 37 (merge strategies ignoring `options`) is resolved by the same meaning: the strategies merge the enum, and `options` are metadata.
- **An OLS outage is reported at once, not asked again for every term** (#773). `OntologyService` asked OLS again for every lookup after it had stopped answering: Validate on a dataset naming 30 terms sent 30 failing requests per click, past 60 in a minute the rate limiter held every lookup in the process, and against a slow OLS each term waited up to 30 seconds, so the Validate button said *not checked* only after minutes. Every request now goes through one method, `_get`; after a request that got no answer (`metaseed.availability`: a transport error, `429` or `5xx`) lookups raise at once for 60 seconds without a request. The browser tests' server points OLS at a local port nothing listens on; they failed whenever the public OLS4 was slow.
- **Every reader asks `applies_to_entity` which entities a rule covers** (#771). The LinkML export read a single `applies_to: Study` letter by letter and matched a list exact-case, so such a rule wrote no class expression for LinkML's generators; the uniqueness check compared snake-cased names, so `applies_to: [stu-dy]` was never checked; the web interface's rule list ignored case only; the merge view matched lower-case or exact names; deleting or renaming an entity in the spec builder left a rule that spelled it another way pointing at the old name. `rename_in_applies_to` follows a rename or delete; a gate fails when a module reads `applies_to` another way. Measured: the LinkML export of every installed profile and the validation of the 12 stored datasets are unchanged.
- **A workbook's containment column counts the children of its own field** (#769). The counts were keyed by child type and parent identifier, so a record holding one type in several fields showed the total of all of them in each column (a Health-RI Dataset with one publisher and two creators showed 3 under both; an ISA Process with one input and one output showed 2 under both), and two records of different types sharing an identifier counted each other's children. Counts are now keyed by the holder's type, its identifier and the field. Measured on the 12 stored datasets: the ISA example's six Process `inputs`/`outputs` cells change from 2 to 1; no other count changes.
- **A MetaboLights data file keeps the sample it was measured from and its type through ISA-Tab import and export** (#766). The importer dropped each file's `Sample Name`, the profile having no field for it, and the ISA-Tab writer paired the n-th file with the n-th sample of the assay and wrote every file under `Raw Data File`, so an import and export moved files between samples and turned derived files into raw ones. MetaboLights profile 1.1 adds the optional `DataFile.sample`; an import creates a 1.1 dataset and keeps the sample; the writer puts each file in a row of its sample and under a column of its type, and a file without a sample (any 1.0 dataset's) in a row with an empty `Sample Name`. The column-to-type table, `metaseed.isatab.DATA_FILE_TYPES` with `file_type_of_column`, moved from the MetaboLights plugin to the ISA-Tab module, shared by reader and writer. Measured on the live imports of MTBLS1, MTBLS8183 and MTBLS366: the same entities, and all 393 data files gain their sample and round-trip through export.
- **ISA-Tab values with a line break, a tab or a double quote survive export and import** (#764). The ISA-Tab writer joined cells with a tab and rows with a line break without quoting, so a multi-line Study or Protocol Description started a new row of `i_Investigation.txt` and a tab added a cell; the reader split lines before cells, so a quoted multi-line value could not be read back. Every ISA-Tab file (investigation, study, assay, MetaboLights MAF), written or read, now goes through `metaseed.isatab.dialect` (`write_table`, `read_table`: Python's `csv`, tab-delimited, minimal quoting). A test fails when an ISA-Tab or MetaboLights module splits or joins tabs itself. Measured: the MetaboLights fixture exports, and the live imports of MTBLS1, MTBLS8183 and MTBLS366 (2430 entities), are unchanged.
- **`metaseed dataset export -f dcat-*` writes the card the web interface and `dcat show` write** (#762). The CLI called the export with the client alone, so the card was anonymous and lacked the title and publisher stored by `metaseed dcat set`; it now passes the stored catalogue metadata and the dataset name. An export that produces no file (an empty dataset) exits 2 and writes nothing, where it printed "Wrote  to OUT." and exited 0. Every host runs an export through `metaseed.adapters.run_export`, which raises `EmptyExportError` for an empty result; a test fails when a module other than the registry calls an action itself. Measured on the 12 stored datasets: the 11 DCAT cards gain the dataset's identifier; the one empty dataset is refused.
- **Every CLI command checks its profile, version and entity type once, before reading data** (#760). One mistake gave different exit codes from different commands: an unknown entity type exited 1 (`validate`), 2, 3 (`template`, `convert`) or 0 (`extract validate` on an empty records file, reporting it valid); an unknown `--version` was stored by `dataset create` and read as invalid data by `validate`. Now an unknown profile or version is `3` and an unknown entity type `2`, naming the types the profile has, through `cli/workspace.py`'s `resolve_profile_version` and `entity_spec`; entity types are matched as the profile matches them (`investigation` is `Investigation`) in every command. `extract validate` refuses a records file that is not a list of records, and `check` reports a file whose top level is not a mapping as an error of that file instead of crashing. `tests/test_cli/test_every_command_checks_its_arguments_once.py` runs every core command that takes an entity type or a `--version`, and fails for a new one not in its tables.
- **An installed profile that cannot be read is reported as invalid, with the loader's reason** (#758). `MetaseedClient(profile, version)` raised `ProfileNotFoundError` for every load failure; it now raises `InvalidSpecError` when the profile is there but refused (an unknown field type, both formats stored), and `ProfileNotFoundError` only when it is missing (the loader's `ProfileMissingError`). `save_spec` over a stored version that no longer loads raises `StoredVersionUnreadableError`, a `ValueError`, instead of letting `SpecLoadError` crash the MCP `spec_save` tool and the CLI `spec save`. A LinkML profile of the wrong shape (`classes` a list) is a `SpecLoadError` instead of an `AttributeError`. All 60 installed profile versions open as before.
- **The reference picker offers every profile's entities, by the value a reference stores** (#756). The lookup took an entity's identifier from the first of `unique_id`, `identifier`, `name`, `title`: entities keyed otherwise (Darwin Core `occurrenceID`, ISA Assay `filename`, ENA Run and File) were not offered, and ENA Experiments, Samples and Studies were offered by their title, which a picked reference then stored in place of the accession. It now offers each entity by its type's identifier field (the field every shipped reference targets), labelled by the profile's label field or else its first other text. The UI's own reference resolver, which loaded the profile again from disk and found nothing for an open profile stored elsewhere, is replaced by the engine's `EntityHelper.reference_fields` (gated). Measured on 12 local datasets: 20 entity types are now offered that were not, 4 change from a title to their identifier.
- **`metaseed dataset validate-links` and the MCP `validate_relationships` print one link report** (#754). The command claimed to be the tool's check but listed only entities standing at the top of the dataset that the profile places under a parent; the tool listed only links left unset and missed those entities. Both now print `metaseed.engine.link_report`: `linked`, `unplaced` (the command's key was `unlinked`), `total_warnings` and `warnings`. An unplaced entity still fails the command; warnings are advice. Measured on 12 local datasets: exit codes, unplaced entities and warnings unchanged.
- **`metaseed template` and the MCP `get_entity_template` emit one template** (#752). Three placeholder tables (the CLI's, `get_entity_template`'s and `get_example_dataset`'s) disagreed: a required date was `YYYY-MM-DD` in `get_entity_template`, which no date field accepts, a required text `<required>` there and `<field_name>` elsewhere, a required URI `null` in the CLI. The CLI's YAML template wrote each optional field as a key named `# field`, which loads as a key that is no field, and its JSON template left optional fields out. All three now use `metaseed.specs.templates` (gated): every field, a required one with a placeholder valid for its type, an optional one `null`; the YAML template marks optional fields with a real `# optional` comment. Checked over the 198 entities of the shipped profiles: the YAML and JSON templates load to the same data.
- **Every surface describes a field the same way** (#750). Five places built a field's dictionary themselves, and they had drifted: the MCP tools `get_field_spec` and `get_profile_schema` and `client.get_entity_fields()` did not report `ontologies`, the list `validate_ontology_terms` looks a term up in; the MCP entity resource reported four keys. All now report `FieldSpec.describe()` (gated): `name`, `type`, `required`, `description`, and each declared key of `codename`, `items`, `reference`, `ontology_term`, `ontologies`, `within`, `constraints`, `example`, `options`, `unit`, `label`, `tier`. `FieldInfo` gains `codename`, `reference`, `ontologies` and `within`. The Spec Builder's diagram reads one helper on its page and in its refresh route. Measured over the 1858 fields of the shipped profiles: `field_info` only gains keys (`codename` 537, `reference` 88, `within` 2), none removed or changed.
- **A rule's `pattern`, `enum`, `minimum` or `maximum` is enforced however its `applies_to` spells the entity, and on a profile opened with `from_yaml`** (#748). The engine leaves those four constraints to the field; the loader copies them onto it, but matched `applies_to` by its own comparison, which did not ignore hyphens, so `applies_to: [sample-type]` reached `SampleType` for the engine and for no field. `MetaseedClient.from_yaml` built the profile without the loader at all, so no such rule was enforced on that path, and it could not open a `profile.linkml.yaml`, the format of every shipped profile. Entity names are now compared by `comparable_entity_name` alone (gated), and `from_yaml` reads through the loader; it raises `SpecLoadError`, which the client reports as `InvalidSpecError` as before. Measured on 26 profile files: no profile refused that opened before, no plain-YAML profile changed, 17 LinkML profiles now open.
- **A hub profile pull stays in the specs directory and cannot break a local profile** (#746). The hub profile exchange built its own path, `<name>/<version>/profile.yaml`: a name or version with `..` led a pull out of the specs directory, a profile kept as `profile.linkml.yaml` was not listed for push, and pulling one wrote `profile.yaml` beside it, after which the loader refused the directory. Profiles are now found, read and checked through the loader (`profile_dir`, `profile_file_in`, `parse_profile_text`): both formats are listed and pushed (a LinkML profile is sent in metaseed's format, with the same content hash), a pull never writes beside either, the hub's answer is checked as a profile before it is written, and a name leading out is refused, or listed as *name not usable here* without **Pull**. The hub client encodes every name and id it puts into a URL path. Measured on the 9 local profiles: no listing or hash changes.
- **A row added in a nested form two levels down names its parent** (#744). **+ Add** read the row it was added under from the open record's rows, where only a row one level down lives, so a Sample added under an ObservationUnit of a Study of the open Investigation got an empty `observation_unit_id` and lost its link on save. The row a nested form edits is now read by one helper, `nested_row`, which the nested save and the breadcrumbs also use; a test fails when rows are indexed by a form's position elsewhere.
- **Children written inside one field load beside records stored in another** (#742). Loading took an embedded child as an old copy when the parent had a stored child of the same type in any field, so a DCAT catalogue's publisher written inside `publisher` stayed a value there, unseen by validation, link checks and sync, whenever a creator was stored as a record. The decision is now per field; a stored child that records no field still counts for every field of its type. Measured on the 17 shipped examples and 11 local datasets: no entity count changes.
- **A save and reload keeps each child under its own parent when parents share an identifier value** (#740). A child named its parent by the parent's identifier value; where several entities of one type carried that value, a reload gave all their children to one of them. The shipped example `isa/1.0/metabolomics-study.yaml` lost its tree this way: the children of three Samples went to the first. Such a parent is now named by its node id (`_parent_id`), which is saved with every entity. Measured on the 17 shipped examples and 11 local datasets: three have shared identifier values; the metabolomics example now keeps its tree, and in the other two (the SEEK yeast example and a local ISA dataset), 9 and 19 parents are written by node id with the tree unchanged. A dataset pushed to a hub before and saved again therefore shows a difference on its next push.
- **A save and reload keeps the tree when an entity's `unique_id` is not its identifier field** (#738). A save named a parent by its `unique_id` or `alias`, the reader looked it up by the identifier field alone, and every child of such an entity became a root on reload. A save now names the parent by its identifier field (`reference_value`), and a reload resolves the name against every identifier field, so files written before still load with their hierarchy. Measured on the 17 shipped examples and 11 local datasets: no saved reference and no tree changes.
- **An entity created through the MCP tools or the web interface gets the reference value its profile names** (#736). The memory repository filled a child's reference to its parent with the parent's identifier field, where the reference may name another (`reference: Study.alias`); the store, which fills it correctly, fills only an empty field, so the wrong value stood. No shipped profile has such a reference. The repository and the MCP `create_entity` tool also found the parent from references with copies of the store's lookup. The store's lookup is now the only one (`ProfileFacade.parent_from_references`), and the store alone fills the reference. The MCP `create_entity` answer now names a parent found from the data's references as `parent_id`; it named only a parent passed in.
- **`create_entity` refuses a parent that does not exist, and takes `parent_field`** (#734). Under an unknown `parent_id` the store kept a node that was neither a root nor anyone's child: `validate()` called the dataset valid, and the next save dropped the record although the call had succeeded. The store now raises `UnknownParentError` and stores nothing, which `create_entity` reports as `EntityNotFoundError`. `create_entity` gains `parent_field` (ADR 006), so a child of a parent holding its type in several fields, such as an Agent under a DCAT Catalog, can be created through the client; without it, the client raises `ParentFieldError` where it leaked the engine's `ValueError`. The engine's two errors, `UnknownParentError` and `ParentFieldChoiceError` (`metaseed.engine.linking`), are both still `ValueError`s.
- **A hub pull saves under a name the local store holds and no dataset has** (#732). A hub name with a space or a slash was saved as it came, the store refused it, and **Pull** answered with a 500; it is now saved under a name made from it (`Test drought 2026` as `test-drought-2026`), shown in the pull list. A second pull of a dataset changed again on the hub wrote over the first `<name>-hub` copy; it now lands at `<name>-hub-2`, and a pull whose content a local copy already holds writes nothing. `dataset_pull_target(record, store)` takes the store in place of the one local dataset, and `local_counterpart` is gone.
- **Every package the code imports is declared by the distribution that imports it.** The web interface imported `starlette` in ten modules and declared only FastAPI; core imported `anyio` and `pydantic-core` without declaring them; metaseed-seek imported `typer`, `pyyaml` and FastAPI. They are now declared and bounded: `pydantic-core` and `anyio` in core, `starlette` in the `ui` extra, `typer` and `pyyaml` in metaseed-seek, and FastAPI in a new `ui` extra of metaseed-seek. `tests/test_dependencies_are_declared_and_bounded.py` now checks every import of every distribution, where it checked `httpx` alone, and holds the plugins' requirements to the same bound rule.
- **An entity form's validation lists each problem once, as the other validators do** (#727). Its per-field report (`validate_entity_with_report`) ran the Pydantic constraints itself and missed the rule that an empty required list is the required-field rule's to report (#712), so an empty required list such as REMBI's `keywords` was listed twice. The report is now `EntityChecks.report()`, whose failed checks are exactly the record's `findings()`, and the form walks nested records with `walk_records`, so a single nested entity is named `field`, not `field[0]`.
- **`validate()` checks ontology terms, as `metaseed check` does** (finding 57 of the 2026-12-15 review). The Validate button, MCP `validate_dataset`, `metaseed datasets validate` and metaseed-hub's report run `MetaseedClient.validate()`, which left terms out: a value `metaseed check` rejected (`TO:9999999`) passed all of them. The term check now sits in `EntityChecks`, which both run, so the two cannot disagree on a record. A term no source knows is an issue (rule `ontology_term`); a term no source could be asked about is a warning in the new `ValidationResult.warnings`, which does not affect `valid`; the Validate panel lists them under *Not checked*, MCP and `datasets validate` return `not_checked`. `validate()` takes a `term_source`; with none it uses the configured sources, so a first run may need a network. References to records outside the dataset, which `validate()` dropped, are warnings too. Measured over the 17 shipped examples and 12 local datasets: no new issue; 10 new warnings, all `CO_321` terms in one dataset, an ontology OLS does not carry.
- **The web interface serves htmx and vis-network itself** (#724). Every page loaded both from unpkg with no Subresource Integrity, so a changed file there ran as page script with every route the user can call, and no page worked without network access. Both are now in `static/vendor/` (htmx 1.9.12, vis-network 9.1.9, the files metaseed-hub already serves), with versions, licences and checksums in its README. `tests/test_ui/test_templates_need_no_eval.py`, until now an expected failure, fails on a script or stylesheet from another origin.
- **Data reaches the web page as text, never as markup or code** (#722). The *Validate* panel put a record's label and messages into the page as HTML, so a dataset whose identifier held `<img src=x onerror=...>`, imported or pulled from someone else, ran script in the user's session, with every route the user can call. The same held for the dataset list's profile and version, the graph legend's entity types, the notes preview's links (`[x](javascript:...)`), the explorer's notifications, and for templates and scripts that wrote a dataset, spec, entity or rule name into an inline `onclick`, where a quote in the name ended the string. Values are now escaped (quotes included) or set as text, names reach handlers through `data-*` attributes, links pass only `http`, `https` and `mailto`, and values in inline scripts are JSON. `tests/test_ui/test_data_is_text_in_the_page.py` loads payloads into a browser and fails on a second escape helper, a value in an inline handler, or a non-JSON value in an inline script.
- **Library code no longer reads a bug as an ordinary outcome** (#620). 28 handlers caught every exception. A pattern check now passes only a pattern the regex engine cannot compile; asking OLS whether it hosts an ontology reads only a failed request as *could not be asked*; an export drops its dropdowns and notes only when the profile cannot be loaded, and logs why; the MCP `create_entity` tool reports a failure to find the parent instead of creating the entity without it; the SEEK, hub and ENA connection checks and two SEEK data-file registrations catch the service's failures and raise anything else. A term source that fails is still *not checked*, and is now logged with its traceback. The hub's profile panel says why it could not list the collaborations instead of hiding the audience control. ruff's `BLE` rule now fails a blind `except` outside the MCP tools, web routes and CLI commands; each one kept elsewhere states its reason.
- **The DCAT record downloads as one Turtle or one JSON-LD file** (#480). The toolbar's *DCAT record (JSON-LD + Turtle)* downloaded a zip holding the same record in both serializations. The toolbar now offers *DCAT record (Turtle)* and *DCAT record (JSON-LD)*, the export actions `dcat-turtle` and `dcat-jsonld` (`metaseed.dcat.export.to_dcat_turtle`, `to_dcat_jsonld`), which replace the `dcat` action. Any export that writes one file now downloads as that file, named after the dataset and with its media type, instead of a zip of one; PRIDE's submission of a dataset without samples is one.
- **The sync finds a FAIR Data Station type by its attributes, as SEEK does** (#607). SEEK identifies a type built from a model .ttl by its attributes' PIDs: when an installed type of the same level has exactly the file's PIDs, it creates no type and reuses that one under its own title, which may name another profile or version, or one an administrator renamed in the preview. The sync looked for `FDS <Level> - <profile> <version>` by title, found none and pushed the Study or Assay without its metadata. It now fills the enabled type of the level with the profile's PIDs, the one of the profile's title among several, else the newest; a type of the title is still used where no type has those PIDs. **Check SEEK** names the type found for each level, with its title and id, and whether it was found by its attributes or its title. A new version of a profile whose Study fields did not change no longer needs its own FAIR Data Station types.
- **A boolean reaches a SEEK Extended Metadata attribute as `true` or `false`** (#594). The sync sent Extended Metadata values with Python's `str()`, so a boolean arrived as `True` or `False`. SEEK's Boolean attributes read either spelling, but every attribute of a type SEEK builds from the model .ttl (FAIR Data Station) is a String, which stored `True`. Measured on SEEK 1.18.3: integer, float and boolean values are accepted into those String attributes and read back as `12`, `1.5` and now `true`; `test_live_fair_ds_values.py` checks it against a live SEEK.
- **Tab, Enter and paste work in a form's inline tables** (#602). `table-edit.js` looked up the nested-list table by its fixed ids, `#table-body` and `#data-table`, so in an inline table Tab and Enter did not move to the next cell and a block pasted from a spreadsheet filled nothing. It now takes the table and its rows from the active cell.
- **Inline tables no longer overwrite rows or the entity that holds them** (#604). A form's inline tables were rendered inside the entity's `<form>`, where every row's inputs shared names with the form's own fields. Editing a cell stored the last row's values in the edited row, and saving the form stored the last row's values in the entity itself: with an empty row added, an Investigation lost its `unique_id` and `title`. The tables are now rendered after the form, as in metaseed-hub; each cell saves through its own endpoint.
- **Table cells of a field with allowed values are dropdowns** (#539). The entity form offered a field's allowed values as a list; the nested-list table and a form's inline tables still gave a text box. A cell now offers `FieldSpec.allowed_values()` with an empty first choice, keeps a stored or pasted value outside the list as a choice marked *not allowed*, and is worked with the keyboard as a text cell is: the arrow keys change the choice, Tab and Enter move on and send it, Escape restores it.
- **DCAT records say when they lack a title or description** (#577). MIAPPE 1.1, REMBI 1.5, SEEK 1.0 and seek-ready-template 1.0-5.0 now map their root's title and description to `dct:title` and `dct:description`, which DCAT-AP requires; their exports lacked both. A record that still lacks either (Darwin Core and DiSSCo without catalogue metadata) is named as incomplete in the DCAT panel, on the `/dcat` page and on stderr from `metaseed dcat show`, with where to supply the values. `metaseed.dcat.missing_mandatory` returns the list.
- **Each DCAT distribution carries the licence** (#586). The licence was written on the `dcat:Dataset` only; DCAT-AP defines `dct:license` on the Distribution, where a harvester such as data.europa.eu reads it, so the dataset showed as unlicensed. A distribution without a licence of its own now carries the dataset's, typed `dct:LicenseDocument`, and the dataset keeps it too, as DCAT 3 allows. A hub release's distributions carry the release's licence the same way.
- **A specification is saved only if it loads again** (#593). The web interface's Save and the MCP `spec_save` tool wrote a draft whose validation rule named a field its entity lacks, or whose fields had been changed in place into a shape `ProfileSpec` refuses, and the saved profile then failed to load. `save_spec` now reads back the text it is about to write and runs the loader's rule checks (`profile_rule_problems`) first; a failure names each problem and writes nothing.
- **One unreadable local profile no longer breaks the hub profiles listing** (#596). `metaseed hub profiles` and the Push / pull profiles panel failed as a whole when a local profile did not parse; that profile is now listed as unreadable with the reader's message, without a push, and the rest are listed as usual.
- **No page, guide or docstring names a Templates populate entry for the ISA Templates** (#530). The guide still said the file uploads under *Templates -> populate*; it now names *Add default Templates* and its page, `/templates/default_templates`, and a test fails on any spelling of the entry SEEK 1.18 lacks.
- **A condition rule naming a field its entity does not define no longer loads** (#476). A presence condition reads whether its fields hold a value, and a field the entity lacks never does, so the rule was decided before any record was seen. Such a profile now fails to load with an error naming the rule, the entity and the field, as a predicate naming an undeclared field does, and `spec_validate` reports it while a draft is edited; a rule with `applies_to: all` is not checked. Three shipped rules did this and are corrected in place, with unchanged outcomes: ISA 1.0 `person_name_required` loses its `OR name` alternative (`Person` has no `name`, so it always demanded first and last name, and still does), and MIAPPE 1.1 and 1.2 `coordinate_pair` no longer lists `BiologicalMaterial` (which has no `latitude`/`longitude`, so the rule always passed there; `biological_material_coordinate_pair` checks its coordinates). A user's or plugin's profile with such a rule must have the field added or the rule corrected before it loads again.
- **A profile that names a key twice is refused instead of loading with the last value** (#501). PyYAML keeps the last of two equal mapping keys without a message, so a hand edit that left `isa_tag: protocol` above `isa_tag: input` loaded as `input` and produced a SEEK template SEEK refused. Every profile and specification document (`profile.yaml`, `profile.linkml.yaml`, the spec builder's import and YAML editor, `metaseed spec`, the MCP `spec_import_yaml`, `EntityGraph.from_yaml`, `metaseed migrate-specs`, `metaseed seek import-templates`, `metaseed hub profiles`) is now read by one parser, `metaseed.specs.spec_yaml.load_spec_yaml`, whose error names the key and the lines of both occurrences. A file that loaded before and repeats a key now fails to load; none of the shipped profiles does. See [Repeated keys](docs/api/schema-specs.md#repeated-keys).
- **An entity the profile cannot place is no longer dropped quietly** (#513). The flat dataset format dropped an entity with no `_type`, a type the profile lacks or values its model cannot be built from with only a log line. `MetaseedClient.load(on_skip=...)` now reports each one, as it did for the tree format. `metaseed dataset import` and an upload in the web interface refuse such a file, naming each type and why, and store nothing; `metaseed check` counts each as an error. A dataset that loaded partially is not saved: the web interface's save and auto-save and the MCP `save_dataset` tool wrote what loaded over the file, deleting the dropped entities, and now refuse, and the dataset page names them. The skipped count of a load is now the number dropped; it was the file's length minus what loaded, which a child embedded in a stored record hid.
- **Saving an entity in the Spec Builder keeps its SEEK settings** (#523). The form carries the SEEK role, and a save replaced the entity's whole `seek` block with the role alone, dropping its SEEK template, Extended Metadata Type and groups, measurement and technology types: one description edit turned a template-bound profile into an untagged one. A save now changes the role only. Choosing *none* also clears the role now; it changed nothing before, since the empty value read as "not sent".
- **DCAT values DCAT-AP constrains by class carry their type** (#578). A catalogue's homepage, a dataset's access rights, a distribution's licence and a standard conformed to were linked untyped, so DCAT-AP validators, data.europa.eu's among them, reported the hub's public catalogue. They are now typed `foaf:Document`, `dct:RightsStatement`, `dct:LicenseDocument` and `dct:Standard`. A published record and a catalogue page conform to DCAT-AP 3.0.1.
- **The DCAT record names its source as the repository's landing page** (#580). A PRIDE dataset's `dct:source` and `prov:wasDerivedFrom` were the text `"PXD012345"`; DCAT-AP requires an IRI. An accession now becomes its record's page, the repository known from the accession's prefix (PRIDE, MetaboLights, ENA), and one of no known prefix is left out.
- **The DCAT record names related publications as IRIs** (#576). A DOI became the text `"doi:10.1234/x"`, an ENA PubMed ID the text `"38123456"`, and an ISA publication the Python text of the whole record; DCAT-AP requires an IRI. DOIs now become `https://doi.org/...`, PubMed IDs `https://pubmed.ncbi.nlm.nih.gov/.../`, and a value naming neither is left out.
- **`spec_export` and `metaseed spec export` write only a `.md` or `.xlsx` file, matching the format** (#572). The file holds the draft's own text, which an agent sets, so a file of any suffix could be one another program runs, such as a `.pth` file that Python executes at every start.
- **`metaseed.ui.services.spec_documentation` still imports** (#573). The exporter moved to `metaseed.specs.documentation`; the old path re-exports it, since scripts allowing any metaseed below 1 import it.
- **Check SEEK names a profile's own clashing columns** instead of reporting that every column gets its own terms: on a SEEK with no vocabulary of the title, SEEK creates one from the first column's terms and gives it to both.
- **The Extended Metadata (.ttl) file creates its types on SEEK when it is under 8 KB.** SEEK 1.18 reads the uploaded file back from a temporary file it has not flushed, so a small file arrived empty and SEEK answered "no new Extended Metadata Types" (`seek-ready-template` 5.0, 5.5 KB, among them). A smaller file now ends with a comment that pads it to 8 KB. A live test posts the file to SEEK's preview.
- **The model TTL carries the fields of every entity of an ISA level** (#521). SEEK builds one Assay type from every Assay node in the file, and the skeleton held only the first Assay entity's fields, so a second one's (`cropxr-data-analysis`'s `AnalysisStep`) had no attribute to land in.
- **The ISA Templates download refuses two columns of one name with different terms** (#521). SEEK's *Add default Templates* links a column to the vocabulary titled like the column, so CropXR's metabolomics `file_type` column was installed with the sequencing `file_type` terms. The download, `metaseed seek isa-templates` and the SEEK page name both columns and their terms, and `spec validate` warns; the sync is not refused. `cropxr-combined` 2.0.0 and 3.0.0 have this clash; no shipped profile has it. A **Check SEEK** button beside the download lists the columns whose title names a vocabulary on the connected instance with other terms.

### Removed

- **The import paths kept only for metaseed-hub**: `metaseed.ui.state` (use `metaseed.session.state`), `metaseed.ui.services.import_excel` (use `metaseed.workbook.reader`), `build_workbook_from_facade` from `metaseed.ui.services.export` (use `metaseed.workbook.export`), `heading_note` from `metaseed.ui.services.heading_note` (use `metaseed.specs.heading_note`), and `_status` from `metaseed.agent.mcp.tools.spec_builder` (call `SpecBuilder.summary()`). The hub release that takes 0.83.0 imports the new paths (hub #402, #404, #405).
- **`FileEntityRepository`, `AsyncSpecDraftStore`, `MemorySpecDraftStore`, `SpecDraftData`, `SpecDraftInfo`, `find_parent_ref_field` and `get_identifier_from_instance`** are removed from `metaseed.repositories` (#813). No application, plugin or metaseed-hub used them: the web interface and the MCP server keep entities in `MemoryEntityRepository`, datasets are stored by `FilesystemDatasetRepository`, and the spec builder's drafts never went through the draft port its docstring described. A gate now fails when the package exports a name no production code uses.

## v0.82.0 (261211)

### Fixed

- **The ISA Templates file uploads unchanged when every Assay declares a data-file template** (#544). The file always held a generated `<profile> assay - data file` template, used only for an Assay record with nothing under it, so CropXR had to strip it before an administrator could upload the file, and an installed template cannot be deleted. Such a record now takes an empty Sample Type of the data-file template its Assay entity declares, and the generated template is written only for an Assay entity that declares none. Not a material template: SEEK's ISA-JSON export fails on an assay whose material Sample Type is empty. The live SEEK suite pushes an empty Assay of a profile declaring a data-file template and exports the result.

## v0.81.0 (261211)

### Fixed

- **An ENA import no longer fails on a large project** (#563). ENA takes up to 44 s to answer a project's run list, longer than the client's 30 s timeout, so the import failed on every retry. The client now waits up to 180 s.
- **A BrAPI study's contacts are its investigation's contacts** (#560). MIAPPE requires an investigation to name a contact; the import attached them to the study only, so every imported trial failed validation. The BrAPI reference server's germplasm references stay unresolved because the server does not serve germplasm.
- **A public PRIDE project imports into a dataset that passes the pride profile** (#559). 11 of 12 sampled projects failed: the profile's taxonomy rule demanded a number while the field holds an NCBITaxon term, two archive file categories and SHA-1 checksums were refused, the "no modifications" term was imported as a modification, and "Not available" was kept as a protocol. On a fresh sample of 13 projects the one remaining issue is a protocol PRIDE does not hold.
- **A public MetaboLights study imports into a dataset that passes the metabolights profile** (#558). Each of 12 sampled public studies failed validation: contacts and publications were attached to the study, which cannot hold them; an assay lost its samples, and when the web service renamed its file, its data files and metabolites too; capitalisation variants, MetaboLights' own assay types, MAF placeholders, decimal commas and quoted ISA-Tab cells were refused. The import now reads them as documented in the MetaboLights import page, and live tests import three real studies.

## v0.80.0 (261211)

### Fixed

- **An Assay with no materials gets a stream of its own** (#554). It was placed in the Study's stream next to another Assay; SEEK spliced it into that Assay's line and refused every material of the other Assay.
- **The SEEK import brings back every sample of a Study and nests a data file under its material** (#555). It walked only from the Assays, losing collection samples no Assay uses, and read a material -> data file chain as source -> sample -> material.
- **The unit tests' fake SEEK splices streams and refuses an Input of the wrong type, as SEEK does** (#556). The live SEEK tests install their profiles' templates from metaseed's own file, compare the fake with the real SEEK, and cover the import.
- **`metaseed check` checks a stored dataset file against the profile it records** (#548). It read the file as one record of the default profile, reported the file's own keys as unknown fields and never checked its entities.
- **A reused Assay whose input link on SEEK differs from the profile's chain is reported, and its materials are skipped** (#550). The sync resolved their inputs in the type it computed and SEEK refused each one with an Input error that named neither the Assay nor the cause.
- **A second push puts a new Assay in a stream of its own** (#545). It reused the Assays of the first push but put the next new Assay into the Study's stream they already held, so SEEK spliced it into their chain and refused every material of the reused Assay as an invalid Input.
- **Check SEEK and Set up match a vocabulary by its set of terms** (#546). They compared the terms in order, so a vocabulary holding the profile's terms in another order (the CropXR staging and production `country` and `ena_platform`) left the types waiting, and Set up would have made a second one of the title.

## v0.79.0 (261210)

### Compatibility
- **The FAIRDOM-SEEK adapter is a separate distribution, `metaseed-seek`** ([ADR 007](docs/architecture/decisions/007-profiles-and-adapters-are-plugins.md), step 3). Its code, the `metaseed seek` commands, its pages in the web interface and the `seek` and `seek-ready-template` profiles moved out of the `metaseed` wheel; `pip install 'metaseed[seek]'` installs them, and `metaseed[all]` includes them. Upgrading with plain `pip install -U metaseed` leaves them out; asking for one of the profiles then names the extra. The import path stays `metaseed.seek`. The core reaches it only through three extension points any plugin can use: `AdapterInfo.routes_ref` with `Plugin.templates_dir` for web pages, `AdapterInfo.spec_warnings_ref` for Spec Builder advisories, and `commands_ref`, now `metaseed.seek.cli:app`. `SEEK_ROLES` is defined in `metaseed.specs.schema`, which validates the `seek.role` key (it was `metaseed.seek.roles.SEEK_ROLES`).

### Changed
- **SEEK Extended Metadata Types are built for the connected instance** (#521). **Check SEEK** on the SEEK page, or `metaseed seek extended-metadata`, lists each type the profile needs as installed, ready to upload or waiting, and a ready type downloads as a JSON file carrying the instance's vocabulary and type ids, to upload under Server administration. **Set up** creates the types' vocabularies. This replaces the whole-model zip.
- The inline status blocks of the web interface are the core class `status-block`, no longer `seek-status`.
- **A SEEK Study carries its experimentalists, and an Assay its tags and description, on the record** (#525), not inside the Extended Metadata Type, where SEEK's own pages and its ISA-JSON export did not show them.
- **A profile-named ISA Template title should carry the profile version** (#533): `metaseed spec validate` and the Spec Builder warn when it does not. SEEK's API lists a Template's title but not its version, so two installed versions of one title made *Sync* stop on the duplicates. A warning, not a refusal, because stored profiles without the version still sync while one version is installed.
- **Check SEEK counts a Study or Assay type as installed only when its attributes match** (#527), the nested types it links included, as for nested types; a type of the right title with other attributes is named by id beside the ready download. Where SEEK holds several types of one title, the sync fills the one that matches.
- **The SEEK sync result counts what it created apart from what it found already on SEEK** (#536): "Created 2 resources in SEEK, 3 already on SEEK", where it reported every reused record as synced.
- **The ISA Templates file is named with the profile version** (`cropxr-combined-isa-templates_3_0_0.json`), so two versions' downloads no longer overwrite each other, and the SEEK page names the generated assay Template the file holds (#531).
- **The SEEK page and guide name SEEK 1.18's path for uploading ISA Templates**: Server admin, Enable/disable features, Add default Templates (#530). *Templates, Populate Templates* does not exist there.
- **A field with allowed values is a dropdown in the entity form** (#535), with an empty first choice that a required field must replace and a stored value outside the list kept and marked. `FieldSpec.allowed_values()` gives a field's allowed values, its `options` else `constraints.enum`, and every reader that resolved the two itself now uses it; a test fails when code does so again. Table cells follow in #539.

- **Check SEEK reads the instance's types several at a time** (#532): about 0.8 s instead of 2.8 s for 58 types on a local SEEK. SEEK's API lists no nested types, so every id is still read.

### Fixed
- **The Spec Builder no longer stores the pattern `None`** (#541). A field with another constraint and no pattern showed `None` in the pattern box, and saving the field stored it; as a regular expression it refused every value, the field's allowed values included, and on a list without an item type it has made the specification unloadable since 0.69.0 (#540). The box is now empty, and a stored pattern that is exactly `None` is read as no pattern, so fields that refused all values accept them again.
- **The SEEK sync no longer merges two rows of one title with different values into one sample** (#536). It reused any sample of the Sample Type and title, so the second row's values were dropped without a report. A sample is reused only when its values equal the row's; a row that differs is reported as not uploaded with the differing fields named.
- **A plugin's command module can be imported before the core command line** (#538). Importing `metaseed.seek.cli` first failed with a circular import, because building the core app resolved every plugin's commands at import; the plugin groups are now added when the command line first looks up a command.

## v0.78.0 (261205)

### Compatibility
- **The standard profiles are a separate distribution.** MIAPPE, ISA, Darwin Core, DiSSCo, REMBI and Health-RI core, with their examples, moved from the `metaseed` wheel into `metaseed-profiles`, installed by `pip install 'metaseed[profiles]'` and included in `metaseed[all]` ([ADR 007](docs/architecture/decisions/007-profiles-and-adapters-are-plugins.md), #482). Upgrading with plain `pip install -U metaseed` leaves them out; asking for one then raises `ProfileNotFoundError` naming the extra. The SEEK profiles stay in `metaseed` until the SEEK adapter moves. `metaseed-profiles` requires `metaseed` at exactly its own version. `metaseed.paths.get_builtin_specs_dir` is gone; `metaseed.adapters.specs_dirs()` lists every installed distribution's specs.

- **The ENA, PRIDE, MetaboLights and BrAPI adapters are separate distributions** (`metaseed-ena`, `metaseed-pride`, `metaseed-metabolights`, `metaseed-brapi`), installed by the extras of the same names, which before installed only their network dependencies. Each carries its archive's profile and example; `metaseed-brapi` installs `metaseed-profiles`, since it fills MIAPPE. Import paths are unchanged (`metaseed.ena`, ...). Without the extra, the adapter is listed as unavailable with the extra to install, as before.

### Changed
- **Excel export: `Belongs to` holds the bare identifier** (#487). The holding record's type moved to its own column, `Belongs to type`, so a sheet joins its parent sheet on `Belongs to` without stripping a `Type: ` prefix. The type may be left empty where only one holder type is possible. Workbooks with the single `Type: identifier` column, and older ones with `_parent`, still import.
- A profile version may carry a PATCH component, `MAJOR.MINOR.PATCH` such as `1.2.1`, for a change to descriptions, display names, labels or examples only (#502). `1.2` and `1.2.0` are the same version: either spelling finds the spec, and saving the other spelling beside a saved one is refused. The comparator's `required_bump` and the `spec_compare` tool report `patch` for editorial changes. `metaseed migrate-specs` keeps a third component and truncates only a fourth. The spec builder's Version field names the format and marks a wrong value as it is typed. `parse_profile_version` now returns `(major, minor, patch)`.
- A facade for a missing profile (`metaseed.miappe()`, `ProfileFacade("…")`) raises `ProfileNotFoundError`, which is also a `ValueError`, where it raised a bare `ValueError`.
- `metaseed example` lists and exports the examples of every installed plugin, not only those inside the `metaseed` package.
- **Saving a breaking edit to a profile version a saved dataset uses is refused.** A user profile could be changed in place under the same version, and the datasets made with it quietly stopped matching the profile they name. The refusal names the breaking changes, the datasets and the next MAJOR version to save as instead; versions no saved dataset uses stay freely editable, and compatible changes still save in place (`docs/api/schema-specs.md`, *Where the rules are enforced*). `metaseed spec save` reports a refused save instead of a traceback.

### Fixed
- **Security: the web interface refuses requests from other sites.** It has no sign-in and acts with the hub token and SEEK key in your settings, and it accepted requests from any origin, so a web page open while `metaseed ui` ran could change the hub URL in Settings and have the connection check send the stored token to its own server. A request must now name the interface as its host (a loopback name, the `--host` address, or one listed in `METASEED_UI_ALLOWED_HOSTS`), and a request that changes something, or opens the live-update connection, is refused when it comes from another site's page (`docs/api/cli.md`, *ui*). Changing an adapter's URL now also deletes its stored secret, so a token is only sent to the address it was entered for. If you configured a hub token and browsed while the interface ran, consider replacing the token.
- **A stored value under a field the profile does not define is kept.** Loading a saved dataset dropped it, so the next save from the web interface, the MCP server or the CLI lost it; a local CropXR dataset lost 540 `CombinedSample.factor_values` that way. It is now kept beside the entity and written back (`Entity.undeclared`, `MetaseedClient.remove_undeclared`), and validation reports it as "… is not a field of <type> in this profile version", so a dataset carrying one is reported invalid where the value used to vanish silently. The entity form lists such values under **Not in this profile** with a Remove control, and `metaseed entity remove-undeclared` removes one from the command line.
- **Opening a dataset says when it holds values outside its profile.** Such values arrive with whole datasets (a file written by a script, an import, a hub pull, or a profile edited after the data was saved), so the dataset page now names each field and how many values it holds, and the MCP `load_dataset` result carries the same counts as `undeclared`.
- **A new dataset shows its toolbar once its first record is saved** (#505). **New Dataset** opens the first form without a page load, so Validate, Graph and **Export Excel** appeared only after a reload.

## v0.77.1 (261201)

### Added
- **Specifications as LinkML, out and in.** The spec builder's **LinkML** button downloads the specification as a LinkML schema (`<name>.linkml.yaml`), and **Import YAML** reads either metaseed's YAML or a LinkML schema metaseed wrote. `metaseed.specs.linkml.to_linkml_yaml` writes the schema text and `profile_from_document` reads a parsed document in either format, for every place that takes a profile; a test reads every shipped profile both ways through it. A LinkML schema written elsewhere, such as MIxS, cannot be read yet (#471).

### Fixed
- **A lookup shows the answer to what is typed now.** Typing `3702` into an NCBI Taxonomy search could list "rumen bacterium 37H-28A", the answer to `37`: every keystroke sent a search, and a slower answer to an earlier one replaced the answer to the latest. The ontology search, the entity search and the inline suggestions now drop an answer once a newer request has been sent.

## v0.77.0 (261201)

### Compatibility
- The shipped profiles are files named `profile.linkml.yaml`, no longer `profile.yaml`. Loading them through metaseed gives exactly the same profiles and content hashes; code that opened a shipped `profile.yaml` by path, or that parses the file `SpecLoader.find_profile_file()` returns as a YAML profile, has to load through `SpecLoader` instead. LinkML schemas written by this version use plain annotations, which `from_linkml` in 0.76.0 cannot read; this version reads 0.76.0's.

### Changed
- **Taxa are chosen by name.** ENA `Sample.taxon_id`, PRIDE `Sample.ncbi_taxonomy_id` and `Species.ncbi_taxonomy_id`, REMBI `Biosample.ncbi_taxon` and SEEK `Organism.ncbi_id` are [taxon fields](docs/api/schema-specs.md#taxon-fields): an ontology term from NCBI Taxonomy, picked by organism name and stored as `NCBITaxon:3702`, where they were a number box or free text. Exports still write the bare number ENA and SEEK expect. Existing data stays valid: a stored `3702`, `"3702"`, `NCBITaxon_3702` or OBO IRI is read as `NCBITaxon:3702`, and the ENA, PRIDE and Excel imports store the term. A value that names no taxon, such as an organism name in PRIDE's former free-text field, is now reported by validation. ENA's `taxon_id_positive` rule and REMBI's `ncbi_taxon` pattern are gone; the taxon check covers both.

### Fixed
- The REMBI and Health-RI core documentation pages were never checked against their profiles; every shipped profile now needs a checked page in the navigation, and *Adding a built-in profile* lists what a new profile needs and the test that enforces each part.
- A profile name or version containing `../` could make the loader read a profile file outside the specs directories; names that leave them now load nothing, as saving already refused them.

### Added
- **Profiles stored as LinkML.** A profile version directory may hold `profile.linkml.yaml`, a LinkML schema as `to_linkml` writes it, instead of `profile.yaml`; the loader reads it into the same `ProfileSpec`, which a test checks for every shipped profile, and saving keeps the format. A directory holding both is refused with an error naming them. Step 3 of #471; see *Reading a LinkML profile* in the LinkML architecture page.
- **Presence rules as native LinkML.** A `condition` rule built only from field presence (`doi OR pubmed_id OR title`) is also written onto its classes as a LinkML class expression (`slot_conditions` with `required` or `value_presence: ABSENT`, `all_of`, `any_of`, `none_of`), so LinkML's JSON Schema enforces it; a test checks every combination of each rule's fields against metaseed's own rule engine. Comparisons stay metaseed's only.
- **The shipped profiles are LinkML.** Every built-in profile is now `profile.linkml.yaml`; each loads into exactly the profile its former `profile.yaml` did, and every shipped example validates the same. Comments moved with the files. Profiles you create, plugins' profiles and the hub keep YAML. See *Editing a shipped profile* in the LinkML architecture page. Step 4 of #471.
- **Readable LinkML annotations.** `to_linkml` writes annotation values as plain YAML (scalars as they are, lists and mappings under `value:`) instead of JSON text, and marks the schema `metaseed_annotations: plain`; schemas written by 0.76.0 still read.

## v0.76.0 (261130)

### Fixed
- `dct:accessRights` given as an IRI is written as a reference, not a string, so catalogues can match it against the EU access-right vocabulary.

### Added
- **Paged DCAT catalogues.** `DcatCatalog.page` takes a `DcatCatalogPage` (`view`, `total_items`, `first`, `next`), written as a `hydra:PartialCollectionView` with `hydra:totalItems`, `hydra:first` and `hydra:next`, so a publisher can serve a large catalogue in pages that DCAT harvesters walk. See *Paged catalogues* in the DCAT architecture page.
- **Access rights and contact point at publication.** `PublicationContext` takes `access_rights` (`dct:accessRights`) and `contact_point` (`dcat:contactPoint`); both replace what the card was resolved with, so a contact recorded in the data never becomes the record's contact.
- **Profiles as LinkML schemas.** `metaseed.specs.linkml.to_linkml` writes a profile as a LinkML schema and `from_linkml` reads it back; `metaseed profile linkml` writes it from the command line, for LinkML's generators such as `gen-shacl` and `gen-json-schema`. Entities become classes and fields attributes with LinkML's own slots (range, required, multivalued, patterns, bounds, cardinality, enums, identifiers, URIs); what LinkML cannot hold is kept as `metaseed_` annotations, so every shipped profile converts back unchanged, which a test checks along with LinkML's own loader and generators. Steps 1 and 2 of #471; see the LinkML architecture page.

## v0.75.0 (261129)

### Added
- **Imports record where they came from and under which terms.** The ENA, PRIDE, MetaboLights and BrAPI importers set `client.origin`, an `ImportOrigin` naming the repository, the identifier, a link to the record, the license, the record's creators and when it was retrieved. The creators are whom the record credits: ENA's submitting centre, PRIDE's submitters and lab heads, MetaboLights' study people, BrAPI's study contacts. The license is the one the record names, else the repository's terms (the INSDC policy for ENA, the EMBL-EBI terms of use for PRIDE and MetaboLights), else none; a BrAPI import carries a license only when every imported study names the same one. `metaseed.provenance.normalize_license` turns what a record states into an SPDX identifier or terms URL.
- **DCAT records of released datasets.** `PublicationContext` and `DcatDataset` take `creators` (`dct:creator`), `contributors` (`dct:contributor`), `previous_version` (`dcat:previousVersion`) and `status` (`adms:status`, one of `ADMS_STATUS`), so a host that publishes versions of a dataset can describe each release and a withdrawn one.

### Fixed
- **A published DCAT record conforms to DCAT-AP.** The landing page was not typed `foaf:Document`, which the DCAT-AP shapes require, so every record built with a landing page violated them.

## v0.74.0 (261127)

### Fixed
- **The spec builder's ERD follows field edits.** Adding, changing, moving or removing a field updated the editor panel but not the diagram until a reload. The entity's box and its relationship lines are now redrawn in place, and the other entities keep their positions.

## v0.73.0 (261126)

### Added
- **Tutorials for MetaseedClient and ProfileFacade** under *Tutorials* in the documentation. They replace the unlinked demo notebooks, and a test runs every code block of each page in order.

### Changed
- **The web interface is the `ui` extra.** `pip install metaseed` installs the library, the command line and the MCP server; FastAPI, Jinja2 and python-multipart arrive only with `metaseed[ui]` (or `metaseed[all]`). Without the extra, `metaseed ui` exits with code 3 and prints `uv tool install 'metaseed[ui]'`. To keep the web interface on upgrade, install `metaseed[ui]`.

### Fixed
- **`ena()`, `pride()` and `metabolights()` work after their adapter is imported.** Importing `metaseed.ena`, `metaseed.pride` or `metaseed.metabolights` rebound the shortcut name to the package, so `from metaseed import ena; ena()` failed with "'module' object is not callable". These packages are now callable and return the profile facade.
- **A lookup that finds nothing says so.** The inline suggestions and the search dialog of a field that references another entity showed nothing when nothing matched, and a failed request only reached the browser console. They now say `No Study matches "tomato"` or that the lookup failed. The ontology dialog names the scope it searched: `No terms found for "tomato" in NCBITaxon`.

## v0.72.0 (261123)

### Added
- **seek-ready-template 5.0.** Every column SEEK requires is a declared field whose description says "Required by SEEK": title and description of Investigation, Study and Assay, an Assay's `assay_class` and `assay_type`, an SOP's `url`, each sample type's name column with its ISA title tag, and `Input` and `Protocol` on Sample and AssayMaterial. The sync no longer adds `Title`, `Input` and `Protocol` columns the profile does not show. Source, Sample and Assay sit under the Study and AssayMaterial under its Assay, linked by `Input`, so one material can come from several samples. 4.0 is unchanged. The template page lists what SEEK requires and what a clone may change.

### Fixed
- **Every input of a sample reaches SEEK.** A list `Input` was joined into one text value before it was resolved, and only the first resolved input was linked. Every named sample is now linked, and a name that resolves to nothing is reported.

## v0.71.1 (261105)

### Fixed
- **The graph poll no longer loses or undoes an edit in progress.** Every two seconds the open dataset is reloaded from disk to show an agent's changes. The reload forgot the record open in the form and emptied its nested tables, so the Edit button on a row answered "Row not found". The record now stays open, and its rows are reconciled with the file: a row whose record an agent deleted is dropped instead of being recreated at the next save, a row whose record an agent edited takes the new values, a record an agent added gains a row, and rows added or typed in the browser are kept. Opening a dataset from the list also goes by the dataset the state names as open, so a dataset loaded through the MCP is not mistaken for one already shown.
- **The actions column of an inline table is no wider than its buttons.** The readable minimum for data cells applied to it too, leaving a strip of blank paper beside two small buttons, and a later rule stacked the delete icon under the Edit button.

## v0.71.0 (261029)

### Changed
- **The hierarchical graph layout is the containment tree.** Each record sits one row below the record that holds it, and a subtree keeps its own columns; reference edges are drawn over the tree instead of deciding where a node goes, which pulled referenced records out of their branch.

### Fixed
- **A dataset whose profile version is not installed says so.** Opening one answered with a server error, after clearing the dataset already open, and the graph poll failed from then on. The datasets page now names the profile and version the dataset needs and the installed versions, and the open dataset stays open.
- **The graph no longer redraws part of a dataset every two seconds.** Records stored with the same id, as a record copied into a second parent is, were given a new random id on every load, and the graph reloads on every poll, so it removed and redrew them each time. The repeat now takes a counted suffix (`<id>-2`), the same on every load.

## v0.70.0 (261027)

### Fixed
- **An Excel import reads a typed field as its declared type.** Every cell came back as text, so `taxon_id` held `'4577'` instead of `4577`, and a date field held a string. Integer, float, boolean, date and datetime cells are now converted; a value that does not convert, such as `n/a`, keeps the text written and validation reports it.

## v0.69.0 (261026)

### Added
- **seek-ready-template 4.0** (breaking against 3.0). Investigation, Study and Assay carry SEEK's own record fields: no `identifier` (the title identifies the record), and an Assay has `description`, `assay_class` and `assay_type`, which the sync sends. Fields SEEK has no attribute for are marked `seek_isa_only` and reach SEEK only inside the ISA-JSON export; a test fails when the latest version of a shipped profile has an unmarked one.
- **SOP role** for the SEEK export: an SOP is registered by its document's location, linked to the Assay above it, and reused by title on a second push. A location SEEK cannot reach is reported with the link named.
- The BrAPI import keeps a study's contacts (Persons), units' treatments (a Factor with FactorValues), each variable's trait, method and scale (from `/variables`), and germplasm shared by several studies in each of them.
- A dataset load reports `skipped_count` and a status (`loaded`, `partially_loaded`, `not_loaded`) in the MCP tool and the API, and the dataset page warns when entities could not be loaded.

### Changed
- MIAPPE `DataFile.link` accepts a path relative to the submission besides an `http`, `https`, `s3` or `ftp` URL; an absolute local path is still refused.
- Unticking a type in the graph legend hides its nodes and takes them out of the layout instead of redrawing the graph; the rest stay where they are.

### Fixed
- Saving a row's own form answered "Saved" without writing the dataset, so a record added that way was gone at the next session.
- A row added with **+ Add** lacked the ontology lookup and the Edit button; table rows now come from one template.
- Graph nodes and their legend entries could show different symbols.
- The explorer's field list scrolled in a 400 px box of its own and left the panel below it blank.
- A pattern on a list of strings crashed the first entity created; it now applies to each item, and on a list of other items it is refused when the profile is read.
- A FAIDARE unit with a one-level `levelOrder` (`PLANT`) took its number as its type.

## v0.68.0 (261023)

### Added
- **Taxon fields.** A field of type `ontology_term` scoped to `ontologies: [ncbitaxon]` stores the NCBI Taxonomy term chosen by name (`NCBITaxon:3702`). The ENA export writes the NCBI number to `TAXON_ID`, and the SEEK export (FAIR Data Station file and API route) writes the number to an attribute provisioned as `Integer`.
- Form labels, required and optional, and the headings of the tables under Related Entities show the field's note on hover: description, requirement, type, example, pattern, allowed values and rules. The hover box is `static/js/field-notes.js`, which metaseed-hub loads as well.
- The open dataset's toolbar (Validate, List, Graph, exports, Import) is a bar under the page header, so the graph can be switched on while a record is open. The form's first crumb, Entities, returns to the dataset.
- Every row of a table under Related Entities has an Edit button that opens its record.
- Cells of those tables offer the ontology lookup (Tab or the search button).
- Typing an identifier in the ontology search (`3702`, `NCBITaxon:3702`, `NCBITaxon_3702` or the OBO IRI) lists that term first.
- Selecting a heading in an exported workbook shows its note, besides hovering over it. A user guide describes editing a dataset in Excel.

### Fixed
- A table under Related Entities showed a parent's embedded copy of its children over the stored records, so a renamed record kept its old name there.
- Long breadcrumbs wrapped onto two lines and broke the record's name.

## v0.67.0 (261022)

### Changed
- A workbook places each row with one **Belongs to** column, `Type: identifier` (for example `Study: STU-1`), instead of `_parent` with the identifier alone. Its dropdown lists every record that may hold the row, including records added in the same edit; a type holding the row in two fields is written `Type.field: identifier`. Workbooks with the old `_parent` column still import.
- The import refuses a workbook whose **Belongs to** names no record or a type that does not hold the row, listing every such row, and imports nothing.

### Added
- The workbook opens with a **How to add data** sheet: adding a row below a table, choosing Belongs to, the heading notes, and importing.

### Fixed
- A dataset carrying an old copy of its children embedded in a parent, next to the stored records, exported every child twice and imported the copies as extra records.
- An investigation's contact and a study's person sharing a parent identifier could be placed under the wrong one; the loader now takes the record whose type holds the row in the stated field.

## v0.66.2 (261022)

### Changed
- The explorer's controls and exports share the canvas toolbar, as in the hub: zoom, Fit, Layout, Tree, then PNG, MD, CSV, HTML and XLSX. Layout, Tree and Fit left the page header and the exports left the sidebar.

## v0.66.1 (261022)

### Fixed
- With one profile open, the explorer's CSV export returned the Markdown documentation; it is now the fields table as CSV, and the HTML button, a comparison format only, is hidden.
- The Markdown documentation downloads as a `.md` file instead of opening as text in a tab.

## v0.66.0 (261021)

### Added
- Specification documentation export: a profile's model as Markdown or an Excel workbook (Entities, Fields, Rules sheets), entities in containment order, every field with its type, requirement, description, constraints and example. The explorer's MD export with one profile open is this documentation instead of a comparison of the profile with itself, and an XLSX button offers the workbook; the spec builder has Docs MD and Docs XLSX next to Export. `metaseed.ui.services.spec_documentation`.

## v0.65.0 (261021)

### Added
- The explorer's PNG export draws the legend shown under the canvas as a band below the graph, so the image explains its colours and edge styles on its own.

## v0.64.0 (261019)

### Added
- **The explorer exports its graph as a PNG** (#411): every shown entity, whatever part is in view, at two pixels per graph unit (at most 8192 px a side), on white.

### Changed
- **A SEEK push refuses a record without a title** (#412). An untitled Study or Assay was sent as `New Study` / `New Assay`, and every such dataset landed on the same SEEK record. Titles come from the profile's label field, else its identifier field; with any record untitled, nothing is sent and each one is reported. ISA 1.0 marks the Assay `filename` as its label.

### Fixed
- **The Tree layout no longer overlaps entities** (#409). Levels were a fixed 120 px apart, so tall entity boxes covered each other and the root could appear inside its child; levels and neighbours are now spaced by their box sizes.
- **Command line**: `seek` commands report a profile that fails to load instead of a traceback (#404); `extract` reports a missing source, an absent `--table` index or a non-JSON mapping or records file (#402); `batch-create` refuses a `_parent` index that names no earlier item (#401); `validate` reports a non-mapping document or an unknown entity type (#400); `dataset import --profile` no longer saves an unopenable empty version (#399); `push-dataset` drops an unused provenance import (#405).
- **Explorer and reports**: profiles whose rules differ show each profile's version (#408); the Markdown comparison lists removed fields as CSV and HTML do (#407); a column heading shows only rules that constrain that column (#394).
- **Builder and MCP**: a refused entity rename, a failing `spec_update_field` and a batch with a non-object element leave the draft unchanged (#398, #395, #396); loading an example keeps the open session until the example loads and validates (#397); the agent reports instead of truncating a non-integer value in an integer field (#392); the profile picker under `/form` keeps the mount prefix and import controls (#393).
- **Adapters**: the repository import no longer blocks the event loop (#391); SEEK places samples under an unmapped Study child correctly (#390); ISA-Tab declares every ontology source it writes (#389); ENA assigns only unassigned run files to a Run without an alias (#388); PRIDE keeps a grandchild under its Sample (#387); ISA-JSON import stores a file name, not a download URL, as a DataFile filename (#386); a push detects changes in entities without an identifier (#385).
- `make test` and the pre-push hook use CI's marker expression, gated by a test (#406).

## v0.63.0 (261015)

Fixes from the codebase review (docs/REVIEW.md).

### Changed
- **A term search no source could answer is reported as not searched** (#367). An OLS outage showed "No terms found", which reads as nothing matching. The term picker, the MCP search tools and `metaseed ontology search` now say the search did not run; the CLI exits with code 4 (`UNAVAILABLE`). SEEK provisioning falls back to terms without IRIs instead of failing.
- **`metaseed ontology validate` checks the profile's ontology fields and fails on a wrong term** (#368). It chose fields by name, so it checked none of MIAPPE's six `ontology_term` fields, and it always exited 0.
- **Spec merge compares and resolves a field only some profiles have** (#375). With three or more profiles, a structural disagreement among the profiles that have a field is a conflict whether or not the others have it; the strategy now also chooses added and removed fields, and a manual resolution overrides only the attribute it names on top of the strategy's result. `first_wins` merges are unchanged.
- **A DCAT card is never named after the profile** (#382). A dataset with no identifier got `urn:metaseed:<profile>`, shared by every such dataset. `metaseed dcat show` passes the dataset name; a library call without one gets a blank node.
- **A SEEK re-push reuses the study's data file** (#383), titled `Data files of study <id>`. A project pushed before this release gets one more data file on its next push.
- The docs index and README open with one shared summary of what metaseed is for (#377, #378).

### Fixed
- **Saving a dataset** writes atomically, so a failed save no longer truncates the file and loses the previous version (#361). A failed auto-save is reported in the UI, the MCP tools and the DCAT page instead of passing as saved (#362). MCP `create_dataset` refuses an existing or invalid name instead of replacing the dataset with an empty one (#360). A JSON import keeps the file's creation time and catalog card (#363). A refused entity update leaves the entity reachable by its identifier (#364).
- **Tree serialization records `parent_field`**, so a SEEK tree export reloads (#365); the memory repository reports it from every read (#366).
- **Validation**: a reused validator no longer repeats earlier runs' "not checked" warnings (#369); a root record of a multi-word type such as ObservationUnit has its references checked (#370); `validate(cascade=False)` returns the unknown-entity error instead of raising (#371); MCP `validate_entity` validates a node with its children (#372); a snake-case `applies_to` in a when/require rule is checked at load (#373); an IRI or an underscored label is no longer read as an ontology prefix (#374).
- **Merging profiles that mark different label or identifier fields** succeeds; the first marked field keeps the marker (#376).
- **BrAPI import**: an observation with a numeric id is kept once (#379); germplasm without `studyDbIds` belongs to the study it was fetched for (#380).
- **DCAT**: a catalog publisher identified only by URI or email is kept (#381).

## v0.62.0 (261014)

### Changed
- **Plugins inject their command groups.** The core command line imported and registered `seek`, `hub` and `dcat` itself, so `metaseed --help` listed them on an install without their extras, and `dcat` then failed on the missing rdflib. An adapter declares its group with `commands_ref`; the core registers what the installed plugins declare, lists a group only while its plugin is installed and enabled, and a group run without its plugin names the install or enable command. A test fails if the core imports a plugin's command module.
- **`seek-import-templates` is `seek import-templates` only.** The flat alias lived in the core command line, which no longer names a plugin.

### Fixed
- **The Explorer's comparison says what changed on a modified field.** A field changed only in an attribute without a column, such as its example or description, showed a bare `~` on the canvas and identical `- string` / `+ string` lines in the panel; cropxr-sequencing 1.3 against 1.2 marked every SequencingSample field this way because 1.3 added examples. The canvas names the changed attributes after the line (`~ age: string (example)`), the panel shows each with its old and new value, and the type lines appear only when type, required or target changed.

## v0.61.0 (261011)

### Changed
- **Help markers stay inside a declared root.** The builder's script turned every `title` on the page into a "?" marker, so a consumer that wraps the builder in a header and footer of its own saw markers on its status chip and version string. An element carrying `data-help-root` confines the markers to the builder, and a partial swapped in outside it is left alone; without one, the whole page is the root as before.

## v0.60.2 (261009)

### Fixed
- **A reload keeps an entity whose values validation refuses** (#353). The store dropped such an entity with a log line nobody saw, and every route that reloads from disk, and the hub's dataset page, then showed its children as orphans: the documented BrAPI example reloaded as five disconnected entities, its Study, ObservationUnits and DataFile gone. The entity is kept and **Validate** reports what is wrong with it; only a record that cannot be built at all is skipped.
- **The BrAPI import writes MIAPPE's vocabularies** (#353). An entry type arrives in the server's spelling (`TEST`) and a growth facility as a CO_715 description (`field environment condition, greenhouse`); the mapper writes `test` and `field`, the first MIAPPE term the description names, and keeps as sent what it cannot place.
- **MIAPPE identifiers admit a server's own keys** (#353). The `miappe` 1.1 and 1.2 profiles required `[A-Za-z0-9_-]` in every `unique_id`, which refused FAIDARE's base64 `DbId`s (ending in `=`) and a file name with a dot; the rule is now anything without whitespace, up to 100 characters, which is all MIAPPE asks of an identifier. A loosened rule fails no record that passed before.

### Changed
- The BrAPI import documentation records what the reference server, FAIDARE and Breedbase actually send, and what the importer does with each.

## v0.60.1 (261009)

### Changed
- **The ENA example accession is PRJDA51199.** The New Dataset screens and the MCP tool offered PRJEB1234, a study of 29 runs; PRJDA51199 is a four-run study (Arabidopsis thaliana transcriptome) that imports in seconds, so the example is also the quickest first try.

## v0.60.0 (261008)

### Changed
- **The datasets overview searches on the server and pages at 24.** The box above the list narrows the datasets by name or standard as you type, the address carries the search and the page, and a pager follows the list. The client-side filter, which hid cards on the page and could not find a dataset beyond it, is gone.
- **New Dataset asks for the name last.** The standard and its version are chosen first; the name is asked on a screen of its own that names the choice and offers a way back. The name field used to sit above the cards, where it read as a search box.

### Added
- **A repository import on the New Dataset screen shows how far it has got.** Each identifier is its own request: a progress bar counts the identifiers that are done, each row shows its outcome as it arrives, and each imported dataset is announced in a toast.

### Fixed
- **A repository import no longer stalls the application.** The importer ran on the request loop, so while one import fetched from a repository no other page answered. It runs on a worker thread.
- **A BrAPI address below the server's base URL no longer imports the whole server.** Given a trial's address (`.../brapi/v2/trials/<id>`), the importer appended `/studies` to it; a server that ignored the trial answered with every study it holds (2763 on FAIDARE) and the import fetched them all. A trial's address now imports that trial's studies, a study's address that one study, with the germplasm of those studies rather than of the server; any other resource below the base URL is refused before a request is made, naming the three forms the import takes. Lists are asked for a thousand records at a time rather than the server's default ten, and a study's observations in one request where the server honours the filter, with the request per observation unit kept for servers that do not, or that fail part way (FAIDARE refuses any page past the 20,000th observation of a study).
- **An observation unit's levels are read as FAIDARE sends them.** It lists a unit's level relationships as strings (`REPLICATE>BLOCK:5,REPLICATE:2`) where BrAPI specifies objects, and puts the level's number where BrAPI puts its name; the import crashed on the string. Both forms now give the level, its code, the block and the replicate.
- **A BrAPI request is tried three times on a dropped connection.** A trial is thousands of requests over half an hour, and one name that did not resolve threw them all away.
- **The New Dataset screen's repository buttons sit beside what they take.** Each button's hint was pushed to the far edge of the card, and the note above the name field ran into its label.

## v0.59.0 (261008)

### Added
- **A Tree layout in the Builder and the Explorer.** A **Tree** button beside **Layout** arranges a specification as its containment tree, root at the top; **Layout** or a second press returns to the free arrangement. The toggle is `ERD.toggleHierarchicalLayout` in the shared `erd-common.js`, so the hub's Builder and Explorer, which load that script, can offer the same button without a script of their own.
- **Repository records import from the New Dataset screen.** The screen has a *From a repository* section with one button per importer in the adapter registry, so a plugin that declares an import action gets its button there. Up to 20 identifiers, one per line, are fetched in turn; each becomes a saved dataset named by the title its record carries, and the result lists every identifier as imported, nothing to import, already imported, failed, or not checked when the repository did not answer.

### Fixed
- **The Explorer's dropdowns no longer list their own prompt.** "Profile" and "Version" appeared at the top of the lists as though they were choices; they are now prompts shown only in the closed control.

## v0.58.0 (261007)

### Removed
- **The `miappe-htp` profile is no longer shipped**: the specification, its example dataset, its documentation page and the `metaseed.miappe_htp()` constructor are gone. A dataset saved against `miappe-htp` 1.0 no longer opens unless the profile is installed in the user specs directory; the last release carrying the profile is 0.57.0, and its `profile.yaml` can be copied from there.

### Fixed
- **The repository import is offered only on an empty dataset.** The web application showed the field (*Import BrAPI server*, *Import ENA accession* and the others) above the entities of a dataset that already had them, where using it replaced the whole dataset. It now appears only while the dataset has no entities, and the route answers 409 otherwise.
- **The Excel export and import use the specification the facade holds.** Both looked the specification up by name in a fresh `SpecLoader`, which finds nothing for a facade built from a supplied specification: the export wrote a bare grid without heading notes or dropdowns, the import raised `Profile not found`, and the SEEK routes of the web application failed the same way. Every specification stored by the hub is of that kind. MIAPPE 1.1 held in memory exported 14 heading notes (the `_parent` ones) where the built-in profile exports 164; both now export 164.

## v0.57.0 (261006)

### Added
- **REMBI 1.5 ships as a built-in profile** (`rembi`): Recommended Metadata for Biological Images as the BioImage Archive implements it, 13 entities with a Study root, matched field by field to the BioImage Archive model reference, with an example dataset (#338, #340).
- **Health-RI core 2.0 ships as a built-in profile** (`health-ri-core`): the Health-RI core metadata schema, 13 entities with a Catalog root, held to the recorded SHACL shapes by a test and described property by property on its profile page (#339, #341, #342).

### Fixed
- **A parent is validated with its children wherever a dataset is validated.** The MCP `validate_dataset` tool and the web application's validation judged each record without its child records, so a list-cardinality rule on a nested field always failed: every Run of an imported ENA study was reported as having no files. A child linked to its parent by a reference alone, the shape importers produce, was skipped by `client.validate()` as well. All three now share `metaseed.facade.children.data_with_children`. Across the 16 shipped examples the MCP path reported 28 records invalid and now reports one, a finding `client.validate()` already made (#343).

## v0.56.0 (261001)

### Added
- **Adapters from outside metaseed.** A package declares a `metaseed.adapters.Plugin` under the entry point group `metaseed.plugins`, carrying its adapters (the same `AdapterInfo` and `Action` declarations, lazily resolved) and optionally a specs directory and an examples directory laid out as metaseed's own. The built-in plugin and every entry point go through one list (`plugins()`, `all_adapters()`), the spec loader and the example lookup read plugin directories, and a plugin that cannot be loaded is named with its reason on the Plugins page and by `metaseed plugin list` rather than silently absent (#285).
- **Every shipped profile version ships an example dataset**: metabolights 1.0, miappe-htp 1.0, seek 1.0 and seek-ready-template 1.0, 2.0 and 3.0 join the six that had one. A test fails for a profile version without one, and every example is loaded through the web interface's Load Example route (#287).
- **ENA import asks the Portal for the study record and the analyses**, not only the runs: one request per Portal result (`study`, `read_run`, `analysis`), never one per record. The `ena` profile gains a `StudyAttribute` entity, which the exporter writes as `STUDY_ATTRIBUTES`; the study record fills the Study's description and centre and its other columns become study attributes, recorded once; analyses become `Analysis` entities with their references, files and attributes, so an assembly-only study imports and an imported study round-trips through `analysis.xml`. The study and analysis results take only a study accession, so a run or sample accession is resolved to its study through the runs first. The three Sample fields the Portal never publishes (`common_name`, `geographic_location_region`, `lab_host`) are documented as such (#284).
- **The ENA profile page describes how ENA structures a submission**: the generic objects and the sample checklists (48 published by ENA; tier, allowed values, pattern and units per attribute), and how the two map onto the profile.
- **The hub plugin names the SRAM application token** as the hosted hub's credential beside the hub's own token, and the connection check reports what the hub said: a refusal with the hub's reason, and a token the hub could not check because SRAM was unreachable as *not checked*, never as a hub failure.
- **The fresh-install smoke test runs before release day**: weekly, and on every pull request that changes `pyproject.toml` or `uv.lock`, through one reusable workflow the release also runs (#286).

### Changed
- **A push runs the core tests, CI runs the suite.** The pre-push hook runs `scripts/pre_push_tests.py`: the specification language, validators, models, facade, API and services in a few seconds; the full suite on a tag push or with `METASEED_PUSH_FULL=1` (#277).
- **Parsed profiles are shared across loaders**, so validating a dataset parses its profile once rather than per record; a loaded `ProfileSpec` is now a shared instance, so copy it before editing it (#311).
- `uv.lock` moves past audited vulnerabilities in pyjwt, urllib3, tornado, virtualenv, jupyter-server and jupyterlab; soupsieve 2.9.

### Fixed
- **A `uri` field's `pattern` is enforced** by the validation engine; Pydantic cannot apply a regex to `AnyUrl`, so a declared pattern on a URI field was never checked (#312).
- **Every Excel cell is written as text** by construction: the one cell formatter returns a string for every value, so a stray non-text value cannot reach a sheet (#276).
- The Selenium suite expects the browser's date control the form has rendered since 260915, and waits for a cell's class instead of sleeping.

## v0.55.2 (260930)

### Fixed
- **A reference naming only an entity is drawn and offered like any other.** `EntityHelper.reference_fields` kept only `Entity.field` references, so a field declared `reference: Source` -- every `Input` list of the CropXR profiles -- was invisible to the dataset graph (no edge from an observation unit to its source, from an assay material to its unit, from a data file to its material) and to the editor's reference pickers. It now resolves to the target's identifier field.
- **A hub dataset stored as a tree is read with its entities.** The hub client read only the flat `entities` form, so every dataset saved in the hub's web interface -- stored as a tree -- was listed by `metaseed hub list` with 0 entities and pulled down empty; a push plan against it saw an empty remote. The tree is flattened into the entities metaseed works with (`_type`, `_node_id`, `_parent_id`, `_parent_field`), the form its own loader reads.

## v0.55.1 (260930)

### Fixed
- **A reference that names only an entity resolves against that entity's identifier.** `reference: Source` -- the form template-bound profiles such as CropXR use for their `Input` lists, whose values are predecessors' titles -- was checked against `unique_id` values only, so every such value was reported as `Reference not found`: 88 false reports on the CropXR phenotyping example. The dataset validator now registers each entity's `is_identifier` field as well; `Entity.field` targets are unchanged.

## v0.55.0 (260930)

### Fixed
- **`validate()` reports a reference to a record that does not exist.** `MetaseedClient.validate()` ran only the per-entity checks, so an observation unit naming a study absent from the dataset, or two records sharing an identifier the profile declares unique, went unreported -- through the CLI's `dataset validate`, the hub's web panel and its MCP `validate_dataset` alike -- while `metaseed check` on the same data reported both. `validate()` now runs the same dataset-level passes as `check` (reference integrity, declared uniqueness, reference cycles) over the same nested records, also for a client built from a supplied specification, and a test holds the two to the same issues. Every issue carries `entity_id`. A dataset that validated clean before may now report issues it always had.

## v0.54.0 (260924)

### Added
- **A profile can be published to one collaboration** rather than to every user of the hub. `metaseed hub push-profile <name> <version> --publish --to <collaboration>` names the audience, `metaseed hub collaborations` lists what may be named, and the **Profiles on the hub** panel offers the same choice beside **Publish**. A collaboration's groups are not offered and are refused if named: a release belongs to the collaboration. Naming an audience without publishing is refused too: a draft is private and is shared rather than published. Against a hub that does not support it no choice is offered and a publish reaches everyone, as before.

## v0.53.0 (260918)

### Added
- **An exported Excel column heading says what a valid value is.** A person filling in a sheet learned a column's pattern, range and rules only from the validation report after import. Hovering over a heading now shows a note built from the field's specification: the description, required or optional, the type in words, unit and example, then pattern, length, range, number of values, allowed values, ontologies, the field a value must match, uniqueness, and every profile-level rule that names the field. A constraint declared both on the field and in a rule is shown once. The note is a comment rather than a row, because the import reads every row below the heading as data.

## v0.52.0 (260915)

### Added
- **`metaseed[all]` installs every integration.** The extra did not exist, so `uv tool install 'metaseed[all]'` resolved to the bare package and the Plugins page listed adapters that could never load. A test fails if an adapter is added without joining the extra.
- **A reader whose standard is not listed is told where to ask.** The picker showed only what ships, with nothing to say about the rest. The note sits above the list: below it, it stood 1500px down and a reader who stopped scrolling never saw it.
- **A nested entity's edit form shows its ancestors.** The way up from a child was back to the entity list and down again; the breadcrumb now names each parent, and one builder serves both places so the two cannot word the same trail differently.
- **A stored secret shows stars in its empty field.** An API key that is saved is never sent back to the page, so a configured integration looked exactly like an unconfigured one.

### Fixed
- **A child records the field it belongs to (ADR 006 step 2).** The parent field was inferred from the child's type, so a parent holding one type in two fields — `publisher` and `creator`, both Agent — filed every child under whichever field the type matched first. Relationships are recorded edges now: the child stores `parent_field`, and linking writes the child's reference into that field.
- **An identifier resolves within its own entity type (ADR 006).** Records were keyed by IRI across types, so a record sharing another's IRI took that record's place, and its children with it, on reload.
- **An entity field is rendered once, as its table (ADR 006 step 3).** A required containment field appeared twice — an unlabelled button among the fields and its table far below.
- **Lists of IRIs, dates and other values are edited as values.** The form treated every list that was not of strings as child entities, so a list of URIs offered a child-entity table instead of a text field.
- **Entities are labelled by uri, date and list values.** A validated `PeriodOfTime` or `QualityCertificate` displayed as `New <Entity>` because only string labels were rendered.
- **The graph rests while it cannot be seen.** An open panel polled the server every 2 seconds and kept simulating from a background tab.
- **A changed field in the explorer diff shows what it changed from.** The visualizer read each field's type, required marker and nested target from whichever profile answered first and stopped there, so both sides of a change collapsed to one and a removed field kept its old values only because the base profile happened to come first. Every profile's version now travels, a change renders as `~ protocol: string, optional → required`, and removed and added fields keep their `-` and `+` lines showing the version the profile that has them holds.

### Changed
- **The form and its tables use the width they are given.** Fields flowed at their own width and a nineteen-column table crushed every value to an ellipsis. Fields grow into a grid, cells hold a readable range, dates and datetimes get the browser's own pickers in both the form and the table cell, and a long table keeps its actions column visible instead of cutting it off first.
- **A table row can be read at a glance.** One long value made every cell in the row seven lines tall.
- **The builder's actions sit beside the spec they act on**, in the secondary header with the entity count.
- Documentation records that relationships are stored edges, not inferred from types (ADR 006).
- Gates hold the explore control order and the explorer script versions, both of which shipped once without one: the control order was lost in the hub's copy, and a script edit stayed invisible in a browser that had the page cached.

## v0.51.2 (260911)

### Fixed
- **The explorer canvas now shows the colours the server decides.** 0.51.1 changed the visualizer, but the page kept its own table of colours per diff state and painted nodes from that, so common entities stayed white while the edges between them turned green, and the filter checkboxes, which matched edges by hex colour, hid the wrong edges once green meant common. Every node now arrives with its complete vis.js styling and font colour, every edge with a `diff_type`, and one shared script, `explore-graph.js`, draws and filters what it is sent. Tests hold the template free of colour tables and the script free of colour literals.

## v0.51.1 (260910)

### Fixed
- **The comparison canvas uses the colours the legend explains.** 0.51.0 restyled the legend and the entity panel so that green means the two profiles agree, but the graph's nodes and edges kept the old scheme: grey for common, green for added, a second red for conflict. Common is green on the canvas now, added is blue, conflict is purple, and a test holds the legend dots and the node colours equal so the two cannot drift again.
- The explorer and the builder asked for older stylesheet versions than the rest of the application, so a browser that had cached them kept the old badge colours. A test now holds every template to one version.

## v0.51.0 (260908)

### Fixed
- **A `pattern` attribute with a literal hyphen in a character class broke the page around it.** Browsers compile `pattern` with the RegExp `v` flag, where `-` must be escaped; `[a-z_][a-z0-9_-]*` is valid in Python and rejected there. Reading `scrollHeight` forces the browser to compute validity, so `autoResizeTextarea` raised and every statement after it in that handler was skipped — a malformed form field taking unrelated behaviour down with it.
- The specification panel scrolls instead of running past the foot of the panel. An entity with 43 fields and 14 validation rules was cut off: the content area is a flex item with `overflow-y: auto` but no `min-height: 0`, so it could not shrink below its content and the overflow never engaged.
- Tests no longer write into the user's own specifications. `~/.local/share/metaseed/specs` had no override, so a test that saved or published one left its fixture there, listed by `metaseed profiles` beside the profiles a person depends on. Datasets gained this protection after a test run deleted someone's work; specifications never did.
- `test_marker_roundtrip` enumerates the profiles this package ships rather than every profile the developer happens to have installed. Parametrisation runs before any fixture, so the case list differed between a laptop and CI and the two were not testing the same thing.

### Changed
- **The header and its navigation are defined once.** Four templates each carried a copy and all four had drifted: Plugins appeared only on the dataset list, Docs was missing from the builder's start page, the logo was an `<h1>` on three pages and a link on the fourth, and "Builder" pointed at two different routes. A page adds a breadcrumb or a toolbar by calling the macro; tests fail if one writes its own again.
- **Green means the two specifications agree.** The comparison painted green on *added* and grey on *unchanged*, so a reader looking for "these match" found the opposite of what the legend promised. Added is blue now, conflict is purple rather than a second red indistinguishable from removed, and every state carries a glyph — `=` `+` `−` `~` `!` — so the distinction survives for the roughly one man in twelve who cannot separate green from red.
- The explorer's compare controls stay above the profile description and the rules list, both of which run long and pushed them off the screen.
- The empty dataset list says what a dataset is recorded against, and offers the Explorer and the Builder rather than a sentence and nothing else.
- The documentation uses the application's palette and typefaces, served from the site rather than fetched from Google — which disclosed every reader's address to a third party on each page load.

## v0.50.2 (260908)

### Fixed
- **Every htmx request failed wherever a strict Content-Security-Policy applies, so no form did anything.** `hx-headers` sat on `<body>` in four templates, and htmx evaluates that value with `new Function`, which `script-src` without `'unsafe-eval'` forbids — the request raised `EvalError` and was abandoned before it was sent. The hub serves these templates under exactly such a policy, where users could not create entities. The header set was `X-Requested-With`, which nothing here reads, so it is removed rather than reimplemented.
- A button in the profile picker carried `hx-vals="js:..."`, evaluated the same way and failing the same way. The dataset name is read with `hx-include` from the input itself now.
- The stylesheet imported DM Sans and Fraunces from Google Fonts, which `style-src 'self'` blocks, so the typography fell back silently and every visitor's address was disclosed to a third party on each page load. Both faces are served from this package now, under the SIL Open Font License.
- `tests/test_ui/test_templates_need_no_eval.py` fails on a template attribute htmx evaluates, on a stylesheet importing a webfont from another origin, and — recorded as a known gap — on a script loaded from another origin.

## v0.50.1 (260907)

### Fixed
- **The `mcp` bound admits only 1.x again, so a fresh install runs.** The bound had been widened to `<3`, which resolves to mcp 2.x on a clean environment; 2.x renamed `FastMCP` to `MCPServer` and removed `mcp.server.fastmcp`, so `metaseed.agent.mcp.server` raised `ModuleNotFoundError` on import and took `metaseed ui` down with it. Every test stayed green because the lockfile pinned 1.x — the resolver drift a lockfile cannot show. v0.50.0 was never published: the release's clean-environment smoke test caught this and skipped the publish step. Raising the bound again means migrating to the 2.x API first.

## v0.50.0 (260907)

### Fixed
- **A dataset loaded from a nested document keeps the types its profile declares.** `DocumentLoader` stored every entity with validation skipped, so a value arrived as whatever its serialization could express and stayed that way: YAML quotes a date and the Excel export writes every cell as text on purpose, so `run_date` sat in a date field as the string `'2024-04-01'` and `taxon_id` as `'3702'`. That is the format of every shipped example and of every YAML the exporter writes. Nothing failed, because pydantic serializes the string anyway and only warns, which is why it survived; it surfaced at export, where a string in a date field is rejected by the receiving schema. The loader now validates first and falls back to the unvalidated path only when pydantic refuses, so an incomplete draft and a value that is not the declared type are still stored exactly as written, and `validate()` still reports both.

### Added
- **ENA Webin credentials can be stored and checked.** The `ena` adapter declares a `webin_username` and a secret `webin_password`, so the Plugins page offers them like any other adapter's settings, and a connection check answers whether they authenticate before a submission is attempted. The check runs against ENA's **test** service — the account is the same one production uses, so a token from the test service proves the credentials while confirming a password never touches the live archive. An outage is reported as an outage rather than as a rejected password.

### Fixed
- **A run date reaches the ENA `Run` as a date, not as ENA's raw text.** The Portal reports every column as a string and the mapper coerced the other six non-string fields (`taxon_id`, `insert_size`, `insert_size_stddev`, both `lat_lon` components, `environmental_sample`) but not `run_date`, which the profile types as a date — so a string was written into a date field, surviving the mapper and `validate()` and only failing at export, where the SRA schema types the element. Both forms ENA writes are read (`YYYY-MM-DD` and `2010-02-01T00:00:00`, whose time is dropped), and an unreadable value is left unset rather than written in the wrong type. The shipped `arabidopsis-drought-rnaseq` example quoted its six run dates, so it carried the same defect. A test derives the typed fields from the profile, so a new one cannot be added without a coercer.
- **The ISA-Tab investigation file carries every label its sections define.** ISA-Tab states each section "MUST contain the following labels" and the specification's own reference file writes them all, many empty; the writer emitted a subset. Every ontology term now travels as its triplet (the term, `Term Accession Number`, `Term Source REF` — in that order for the investigation file, and source-then-accession for a table file), and the study, protocol, assay, factor, publication and contact sections gained the labels they were missing, including `Study Submission Date`, `Study Public Release Date`, `Study Protocol URI` and the person's mid initials, phone, fax and address.
- A protocol's parameters reached no output. `ProtocolParameter` entities are now written to `Study Protocol Parameters Name` against the protocol that owns them, semicolon-separated, so the record of what a protocol was run with survives the export.
- A study table links its Source to its Sample again: a `Protocol REF` column sits between them naming the study's `sample collection` protocol, which ISA-Tab requires to connect the two materials. The cell is left empty when the study declares no protocol of that type, rather than referencing one of the wrong type.
- The `Term Source REF` column of a study table was always written blank, even beside an accession, leaving a reader with an identifier it could not resolve. The ontology is now read back from the accession (`PATO:0000461`, or an OBO PURL), and `ONTOLOGY SOURCE REFERENCE` declares the sources the export actually uses instead of being emitted empty.
- **The ENA export no longer drops most of the dataset.** It handled five of the profile's eleven entity types, so exporting the shipped example silently lost 55 of its 89 entities: every `SampleAttribute`, `ExperimentAttribute`, `RunAttribute` and `AnalysisAttribute`, both `ProjectLink`s, and the `Analysis`. Sample attributes are where an ENA checklist's mandatory fields live, so the `SAMPLE_SET` could not have been submitted. Attributes now become `TAG`/`VALUE`/`UNITS` under the object that owns them (read from the entity tree, since a flat grouping by type cannot say which sample an attribute belongs to), `ProjectLink`s become `STUDY_LINKS`, and an `Analysis` becomes `analysis.xml`.
- The ENA export writes `submission.xml`, the `SUBMISSION` naming an `ADD` action per document. Webin acts on it; the content documents alone do nothing. No `HOLD` is written — the profile models no release date, and a default would either publish early or embargo silently.
- An ENA experiment with no `design_description` produced XML that ENA's `SRA.experiment` schema rejects: `DESIGN_DESCRIPTION` is mandatory and must be `DESIGN`'s first child, but it was omitted when empty, leaving `SAMPLE_DESCRIPTOR` in first position. Five of the six experiments in the shipped example were affected. Every emitted document also carries an XML declaration, and all six now validate against ENA's official SRA schemas.
- **A PRIDE `submission.px` is no longer malformed by a multi-line value.** The file is line-based with no continuation syntax, but nothing collapsed newlines inside a value, so a two-line description — an ordinary abstract — emitted its second line as a bare record the px-submission-tool cannot read. Whitespace inside a value is now collapsed to single spaces, which also stops a tab from inventing a column.
- A PRIDE dataset's publication reached no output: its PubMed ID and DOI were held on the Dataset and never written, so a published submission lost its own citation. Both are emitted as `MTD` lines.
- The PRIDE SDRF table carries every column SDRF-Proteomics marks REQUIRED, in the order the specification lays them out. Five were missing (`comment[proteomics data acquisition method]`, `comment[label]`, `comment[cleavage agent details]`, `comment[fraction identifier]`, `comment[technical replicate]`) along with `characteristics[biological replicate]`. Where the profile models no field the cell reads `not available`, which the specification names as the value for a mandatory column with unknown content — dropping the column instead fails validation. Fraction and replicate columns default to `1`, the specification's value for one unfractionated, unreplicated measurement.

## v0.49.0 (260903)

### Fixed
- The Excel export shows a parent's real child count in its nested-field column (a Study's `sources`, `observation_units`, `assays`), not `0`. Children are their own rows linked by `_parent`, so the parent's embedded list is empty in the flat serialization; the cell now counts the rows that name each parent.
- Entity types are presented in containment order — every container before the types it contains — so the Excel export's sheets and the graph legend read root-first rather than in the profile's authoring order. A spec saved with its root last is corrected, `to_yaml` saves the order, and the loader warns when a source spec is out of order.

### Fixed
- The SEEK sync places a grouped field flat when the Extended Metadata Type has no nested type for its group. SEEK's FAIR-DS TTL import builds only flat types, so an EMT set up that way carries `site_latitude`/`site_country` directly rather than in a nested `location`; the sync now sends them flat instead of reporting "no attribute for site_*".

### Fixed
- The SEEK sync now finds an Extended Metadata Type created by uploading the model TTL. SEEK titles such a type `FDS <Level> - <profile> <version>`, but the sync looked it up only by the profile's declared name, so a push reported "no Extended Metadata Type titled ..." and the Study/Assay metadata did not attach. Both sides derive the title from one shared function now, gated by a test so they cannot drift.

### Fixed
- The SEEK Extended Metadata TTL names each ISA level with the model's name and version (`fair:packageName`), so SEEK titles the Extended Metadata Types `FDS Study - <name> <version>` rather than `FDS Study - <random uuid>`, stable across re-uploads.
- The SEEK Extended Metadata model TTL now chains all five FAIR-DS levels (Investigation → Study → ObservationUnit → Sample → Assay). SEEK's FAIR-DS reader reaches an Assay only through `observation_units → samples → assays`; the model skeleton linked Study straight to Assay, so uploading the TTL created no Extended Metadata Types (SEEK reported "no new EMTs"). SEEK's own reader now finds the Study and Assay candidates.

### Fixed
- The dataset graph redraws when an inline table cell changes, not only on a content swap. A cell edit posts with `hx-swap="none"` and fires no `htmx:afterSwap`, so a change to the field a node is labelled by only reached the graph on the next swap or a reload; graph.js now also refreshes on the `entityChanged` trigger.

## v0.48.0 (260829)

### Fixed
- The explorer's rule cards stack name, description and parameters again. Their class names collided with the hub's spec-builder rule list, whose one-line row layout squeezed each card into columns a few words wide; the panel's classes are its own now (`explore-rule-*`).

## v0.47.0 (260828)

### Added
- **Cross-entity rules are drawn on the explorer graph.** A rule that references another entity (`reference: Study.identifier`) is a dashed amber edge from the entity it applies to toward the one it references, labelled with the rule's name; the legend lists it as *Rule*.

### Changed
- Profile push and pull moved from the explorer's sidebar to **Settings > Plugins**, next to the hub configuration. The explorer reads profiles; it doesn't move them.
- The explorer's profile block reads as a title, a subtitle and a paragraph; the key/value grid had squeezed the description into a column a few words wide.

## v0.46.0 (260828)

### Changed
- **The explorer shows what the builder shows.** A nested field names the entity it holds, an entity shows its SEEK mapping, and the sidebar shows the profile's own metadata. The panel is one script metaseed serves (`explore-panel.js`), so the hub renders the same panel.
- Renovate runs from `.github/workflows/renovate.yml`, weekly and on demand, instead of relying on the hosted app, which never ran on this repository. It needs a `RENOVATE_TOKEN` secret; see *Where Renovate runs* in the contributing guide.
- **The README says what the package does and ships, and a test holds it to
  that.** The profile table carries each profile's `--profile` key, versions
  and counts, checked against the loader; the integrations table names every
  adapter; the Python example runs against the real client (it had used
  `result.is_valid`, an attribute the API does not have); relative links must
  resolve. Package metadata on PyPI gains keywords, classifiers, and the
  documentation and changelog URLs.

## v0.45.0 (260827)

### Fixed
- **A refused explorer request answers as text, not HTML.** The 400 quoting a
  profile name the caller sent was rendered as markup, a reflected script in a
  local page; it is plain text now. A failed graph build answers with a fixed
  message and the cause in the log rather than the exception's text; the
  profile picker encodes the profile into its URL; the explorer builds its
  label without interpolating markup. CodeQL scanning is on for the
  repository, with the extended query suite.
- **A logged value cannot forge a second log record.** `OneLineFormatter`
  keeps every record on one line, so a request value carrying a line break
  (a dataset name, a field value) no longer starts a line that reads as an
  entry of its own; `configure_logging` uses it. CodeQL's log-injection
  findings are addressed here, in the one place every record passes.
- **Every GitHub Action the workflows use is pinned to a commit**, as
  `config:best-practices` asks; a moving tag can be re-pointed by whoever
  controls it.

## v0.44.0 (260827)

### Added
- **The explorer shows everything a profile says.** Clicking an entity now
  lists its description and ontology term, every attribute each field has set
  (description, constraints, unit, example, identifier/label markers, tier,
  ISA and SEEK markers) and the validation rules that apply to it; the sidebar
  lists every rule of the base profile. A field shows only what it has set.

### Fixed
- **A profile pushed to the hub is a private draft, not a publication.** The
  hub's *published* means visible to every user, and the first release of the
  push published straight away — putting an author's profile in front of
  everyone without them choosing it. A push now lands as your draft (a revised
  push updates it); *Publish* asks explicitly and confirms; *Unpublish*
  withdraws one you published. Needs metaseed-hub 0.42 or later.
- **`settings.json` is written readable only by its owner.** It holds a SEEK
  API key and now a hub access token in plain text, and the default mode let
  every account on the machine read them. Existing files are tightened on the
  next write; tighten one now with `chmod 600`.
- **A hub too old for the exchange is told apart from a wrong URL.** The
  deployed hub answers 404 for `/api/me` while being a perfectly real hub, and
  the check said "not a metaseed-hub. Give the hub's base URL" — sending the
  reader after a URL that was right. It now reads `/api/health`, which every
  hub answers, and names the version that needs updating.
- **`metaseed hub profiles` says draft or published for each entry** instead of
  calling everything on the hub published.

## v0.43.0 (260826)

### Added
- **The CLI reaches everything the MCP server and the web interface reach** (#263).
  Ten new command groups — `dataset`, `entity`, `profile`, `ontology`, `extract`,
  `spec`, `seek`, `hub`, `plugin`, `dcat` — each delegating to the same library
  functions the routes and the tools call. A dataset command names the dataset it
  acts on, loads it, changes it and writes it back, since a terminal has no
  editing session; a specification draft is a file for the same reason. Output is
  JSON, so a script reads what a person reads. The 15 existing flat commands are
  unchanged. *Capability parity* in the documentation records which command,
  tool and route serve each capability, and `tests/test_capability_parity.py`
  fails when an MCP tool or a state-changing route arrives without a command, or
  when the table names one that does not exist.
- **Datasets and profiles push to a metaseed-hub and pull back** (#262). *Settings → Plugins → Metaseed Hub* takes the hub URL and a personal access token; the check names the account and tenant. On the datasets overview every dataset has *Push to hub* — a plan first (create, identical, or what differs), sent only when confirmed, a differing hub dataset replaced only when chosen — and *Pull from hub* lists your hub datasets; a pulled one that differs from a local dataset of the same name lands beside it as `<name>-hub`. The explorer's *Push / pull profiles* publishes a user-local profile on the hub under its version-bump gate and pulls published specifications into the user specs directory, never over a differing local one. Each dataset records where it last went or came from. See *Pushing and pulling with metaseed-hub*.
- **The entity list and the graph are two views a dataset switches on and off independently.** The dataset toolbar has a *List* and a *Graph* toggle (at least one stays on); whatever is on shares the full width, so on a wide screen the table and the graph sit side by side. The graph panel has *Fullscreen* (the graph on the whole screen, Esc leaves), *New window* (`/graph`) and *Close*. The choice is remembered per browser.
- **The profile explorer shows controlled vocabularies.** A field with an enumerated vocabulary is marked `[N terms]` on the node and lists its terms in the entity panel; *Show/Hide* use the profile's display name.
- **A profile can describe the ISA chain against templates already installed
  on the SEEK instance** (#256, #257, #258). An entity that names its
  installed ISA Template (`seek.template`) and tags its fields (`isa_tag`,
  which now includes `input`) is *template-bound*: its own fields are the
  Sample Type's columns, its title-tagged field the title attribute, and its
  ISA level follows from that tag — `source`, `sample`, `other_material`
  (`assay - material`, new) or `data_file`. The sync then places samples by
  level rather than by tree position, creates one SEEK Assay per assay-level
  entity under a profile Assay (SEEK gives an Assay one Sample Type, so a
  material and a data file are two chained Assays in the stream), resolves a
  predecessor named through an `Input` field by title, and writes the input
  link under SEEK's real key, `Input (<predecessor's title attribute>)`.
  *Download ISA Templates* renders such entities faithfully, so the same
  profile can provision a fresh instance. The untagged, nested shape
  (`seek-ready-template`) is unchanged and remains the live regression gate.
  See *Two ways a profile can describe the chain* in the ISA-JSON compliance
  page.
- **Study and Assay field values are pushed as Extended Metadata** (#259).
  An entity names its installed Extended Metadata Type
  (`seek.extended_metadata`); a prefix group
  (`seek.extended_metadata_groups: {site: location}`) fills a nested type
  from the flattened `site_*` fields. Fields the type lacks are reported, a
  type the instance lacks is an error. Verified live: a CropXR phenotyping
  Study reads back with its nested `location`, `experimental_design` and
  `growth_facility`.
- The SEEK page reflects a template-bound profile: the preview lists each
  entity's installed template, ISA level and per-column tag (from the plan the
  sync builds the types from), and step 1 becomes **Set up Controlled
  Vocabularies** — provisioning no longer creates profile-named Sample Types
  the sync never uses beside the templates.
- An Extended Metadata attribute that holds a reference to a SEEK record
  (`Registered Data file`, `Registered Sample`, ...) is reported and not sent:
  a plain value there made SEEK refuse the whole Study or Assay with an HTML
  422 naming nothing. The SEEK Assays a profile Assay becomes are named after
  the template each is built from (`<assay> (CropXR phenotyping data file)`)
  rather than after metaseed's entity names.
- An `Input` field may declare which entity it references (`reference:
  ObservationUnit`); the Sample Type then links to that entity's type instead
  of the level before it, and assay-level entities are grouped into the linear
  chains SEEK can hold — every chain beyond the first becomes its own assay
  stream, because SEEK splices an assay whose input another assay in the
  stream already takes in front of it. This is how an "assay with data file"
  (input: the study sample) coexists with a material → data file chain under
  one profile Assay.
- A value left out of a Study or Assay that did reach SEEK (a field the
  Extended Metadata Type lacks, or a record-reference attribute) is reported
  under *Values not sent* on the SEEK page, in `SyncResult.notes`. It used to
  be listed as a skipped entity, so the page declared the copy incomplete.
- **Synced Sample Types are the installed template, column for column**
  (#261). Fields carry the exact SEEK column where the field type cannot:
  `seek_attribute_type` (`ENA custom date`, `Text`, `Registered Data file`,
  `Registered Sample List`), `seek_controlled_vocab` (the instance vocabulary
  SEEK created when the template was populated, resolved by title at sync
  time — provisioning makes no copy of it, and an absent one is an error
  naming the column) and `seek_cv_free_text`; every attribute carries its
  `template_attribute_id`. `metaseed seek-import-templates profile.yaml
  templates/*.json --write` derives the template-bound entities from the
  template files, keeping what only the profile knows; the gate is that the
  derived entity renders back to the template attribute for attribute.
- A `Registered Data file` column or Extended Metadata attribute is filled by
  registering the file: its URL becomes a remote SEEK DataFile (once per URL)
  and the column receives that record's id, which is what SEEK stores there.
  A value that is not a URL, or one SEEK cannot reach when registering, is
  reported under *Values not sent* rather than failing the record.
- **Load Example** works for profiles installed under the user data dir: the
  loader looks in `<user data dir>/examples/<profile>/<version>/` as well as
  the packaged examples, so a user profile can ship example data beside its
  spec. It looked only in the package before, and the picker offered no
  example for any user profile.
- The SEEK page offers **Download ISA Templates (.json)** for the selected
  profile and version. The sync's missing-Template error has always pointed at
  "the SEEK page"; the page now actually has the button. A SEEK administrator
  uploads the file under *Templates → Populate Templates*, once per profile and
  version.
- `SyncResult.sample_types` records the Study-owned Sample Types a push
  created. SEEK does not delete them with their Study — they stay behind as
  orphans — so a caller cleaning up after itself needs their ids.
- The documentation footer discloses that the docs are AI-generated (EU AI Act
  transparency), gated by `tests/test_docs/test_ai_disclosure.py`.

### Changed
- The profile explorer shows a field's controlled vocabulary: the node lists
  `[N terms]` beside the field, and the entity panel opens the terms. The
  Show/Hide labels in compare mode use the profiles' display names, as the
  selects do.
- The graph panel has its own bar: **Close**, **Beside / In place** (beside
  the list is the default from 1400px wide, remembered per browser) and
  **New window**, which opens the graph alone at `/graph` for a second screen.
  The Graph button lives in the dataset toolbar the graph used to hide when
  it took the list's place, so the panel needed its own way back.
- The dataset toolbar is a row of its own under the dataset title, grouped
  (validate · graph · DCAT | exports | import | back), instead of squeezing
  the title beside a long run of buttons.
- Validate, Graph, DCAT and the adapter exports moved from the global header
  into the open dataset's toolbar. Every one of them acts on the dataset that
  is open, so they sat in the header on pages (Settings, Spec Builder, the
  datasets overview) with nothing to act on.
- Dependency updates come from **Renovate** on `config:best-practices`
  instead of Dependabot. Dependabot cannot update `uv.lock`, so its PRs left
  the lockfile CI installs from untouched; Renovate regenerates it, pins
  Actions to digests, runs weekly lock-file maintenance, and groups Python
  and Actions updates into one PR each, as before. Security alerts are
  unaffected (a repository setting, not the updates config).
- *Sync to SEEK* shows a progress bar. The push runs in a background thread
  and reports every placed node (`on_progress` on `sync_dataset_to_seek`);
  the page polls `/seek/sync/progress` each second and the result replaces
  the bar when the push finishes. A push used to hold the request open for
  minutes with no sign of life.
- Saved datasets are listed newest **created** first, and each card shows its
  creation date beside the modification date. A dataset records when it was
  first saved (`created`) and keeps that on every later save; the list used to
  order by last modification, so editing an old dataset moved it to the top.
  A file saved before this was recorded sorts by its modified time.
- The *Sync to SEEK* button sits beside the project select, not beside its
  label: the sync form now bottom-aligns like the provisioning form.

### Removed
- The in-app HTTP MCP server: the header's MCP button, `/api/mcp/status`,
  `/api/mcp/start`, `/api/mcp/stop` and the subprocess manager
  (`metaseed.agent.mcp.manager`) that spawned a server on port 8001. MCP is
  used over stdio (`metaseed mcp`, configured in the agent); HTTP transport is
  the hub's. `MCPServerManager`, `MCPServerStatus` and `get_mcp_manager` are no
  longer importable from `metaseed.agent.mcp`.

### Fixed
- **A hub dataset whose name the local store cannot hold no longer breaks the
  pull listing.** A name with a space is not one a dataset file can have, and
  asking the repository about one raised instead of answering; the listing now
  asks through `local_counterpart`, which reports no counterpart for a name that
  could never be stored.
- **Tests no longer inherit each other's generated models** (#255). Models are cached
  globally by `profile:version:name` so validation can resolve nested entities;
  two tests building the same profile name from different specs handed each
  other the wrong model, and the second saw "Extra inputs are not permitted" for
  a field its own spec defines. The registry is cleared between tests, and
  `tests/test_models_are_not_shared_between_tests.py` fails if it stops being.
- **Two profile Assays in one Study no longer share an assay stream.** SEEK splices assays in a stream into one line, so LC-MS, GC-MS and NMR assays of the same samples were chained after each other; every profile Assay after the first in a Study is now its own stream, as a second chain under one Assay already was.
- **The test suite no longer touches the user's saved datasets.** Tests that
  saved, listed or deleted datasets through the app used the real
  `~/.local/share/metaseed/datasets`: test datasets appeared in a running UI,
  and a run's cleanup deleted the user's own datasets. Every test now gets a
  private directory (`METASEED_DATASETS_DIR`, set by an autouse fixture that
  also rebinds the dataset factory), gated by
  `tests/test_tests_never_touch_the_user_datasets.py`. Datasets tests
  create are named `test-<what they are>`; the fixture refuses any other
  name on the write.
- The SEEK page's inline status blocks (progress, results, errors) are static
  boxes, not toasts: they carried the toast class, which is fixed-position and
  animated, so the polled progress bar slid in as a new toast every second.
- **Pushing a dataset again updates what the first push created** (#260).
  Every re-push used to create a second Investigation: the `/investigations`
  index carries no project relationship, so the reuse lookup never matched.
  A title match is now confirmed against the item, and a reused Assay is
  recorded the way a created one is (identifier, protocol, Sample Types), so
  the materials of a second push find it, and a data file registered by an
  earlier push is found by title instead of registered again. A second push
  of the live test dataset creates nothing and reports everything as reused.
- **A pushed dataset now exports from SEEK as ISA-JSON.** The last gap was not
  in the structure: `SeekClient._send` attached the API token only on some code
  paths, and SEEK serves an unauthenticated `export_isa` the anonymous view —
  `200 OK` with every assay stream silently dropped whose samples the public
  cannot see. The token now rides on every request the client sends, and the
  live export check (`test_a_pushed_dataset_is_exportable_as_isa_json`) is a
  passing test instead of a strict xfail.
- A Sample nested under an Assay goes in that Assay's own Sample Type, linked
  to it. It used to land in the Study's Source type with no ISA link, where
  nothing walking down from the Investigation could reach it. A declared assay
  reference still wins over tree position.
- A Sample whose material chain never reaches an Assay link is reported in
  `SyncResult.unlinked` instead of being counted as placed and said nothing
  more about. It is still created; the report says why a re-import will not
  find it.
- The importer no longer reads assay streams back as Assays (the stream is
  sync plumbing, and every round trip doubled the assay count), and it follows
  an assay material's input links back through the ISA chain, so a pushed
  dataset returns as nested `Source -> Sample -> AssayMaterial` with its field
  values instead of losing the Study-owned levels entirely.
- The sync's Sample Type lookups retry briefly when SEEK serves a stale read
  right after a create (its authorization tables are maintained by background
  jobs). One stale read used to turn every Source under a new Study into an
  unlinked sample.
- The live-test teardown deletes assay streams and Sample Types too. Streams
  are assays SEEK will not delete a Study over, so every run left its whole
  tree behind (403), and the leftovers poisoned later runs through the sync's
  reuse-by-title.
- The graph embedding guide names the element ids `graph.js` actually reads.
  It listed `graph-spring-length` and `graph-node-distance`, which the script
  never looks up, so a host following the contract got spacing controls that
  silently did nothing. A gate now fails when the guide promises an id the
  script does not read.

## v0.42.0 (260817)

### Removed
- The `isa-miappe-combined` profile no longer ships with the package. It was
  added in 0.38.0 while documenting it (#49): the issue asked for a docs page
  for a profile that existed only in the author's user-specs directory, and
  shipping it was a larger step than the issue called for. It remains a
  user-defined profile — an installed copy under
  `~/.local/share/metaseed/specs/` still loads and is still listed — but
  `list_profiles()` from a fresh install no longer offers it, and neither
  version (0.1, 0.2) is packaged.

  A profile that was both shipped and locally edited also had two homes, and
  that is what hid a defect during the 0.38.0 release: the packaged 0.2
  examples carried a field the profile had deleted, invisible locally because
  the user copy shadowed them.

## v0.41.0 (260817)

### Removed

- The `POST /api/compare` and `POST /api/merge` endpoints. They duplicated
  what `/explore/compare` and the explore merge routes serve, with divergent
  parsing and error contracts, had no UI surface, no tests, and no caller in
  metaseed or metaseed-hub. The explore routes are the supported surface.

**Importable names that no longer exist.** Each had no caller in metaseed or
metaseed-hub (checked), but an outside consumer importing one will fail at
import, so they are listed rather than buried under "Fixed":

- `metaseed.models.ModelNotFoundError` — never raised by anything;
  `get_model` reports an unresolvable entity with `SpecLoadError`, so catching
  it accomplished nothing.
- `metaseed.logging.get_logger` — a no-op wrapper around
  `logging.getLogger(__name__)`, which the module's own docstring names as the
  pattern to use. Replace calls with the stdlib one.
- `metaseed.repositories.file.DEFAULT_DATASETS_DIR` — a duplicate of the
  constant in `repositories.filesystem_dataset`, which is the one that is
  read; import it from there.
- `RateLimiter.acquire` (async) in `metaseed.services.ontology` — no
  production caller; `acquire_sync` is what the adapter uses.
- `metaseed.api.__all__` no longer lists `app`. The name had already been
  removed, so `from metaseed.api import *` was raising AttributeError.

**Moved:** `SEEK_ROLES` now lives in `metaseed.seek.roles`, beside the
exporter that honours it, instead of `metaseed.specs.schema`. It had drifted
from the exporter's own class mapping — declaring `role: Source` was rejected
at load though the exporter maps it, while `DataFile` was accepted and is not
a JERM class. Import it from `metaseed.seek.roles`. The two lists are
deliberately still different sets; reconciling them changes which profiles
load and needs its own measured change.

### Fixed
- A profile comparison reports a value set in one profile and absent in the
  other. Both difference checks filtered `None` out before counting distinct
  values, so an ontology term, description or display name present on one side
  and missing on the other collapsed to one value and read as agreement.
- A merge applies the strategy it was given to MODIFIED fields, not only to
  CONFLICT ones. The comparator reserves CONFLICT for structural disagreement
  (type, required, items, constraints), so a field differing on description,
  example or label always took the first profile whatever the caller chose.
- Resolving a constraint conflict no longer takes the whole merge down. The
  comparator names such a conflict `constraints.<name>`, which was written as
  a top-level key into a model that forbids extra fields.
- A generated back-reference does not duplicate an existing field name. The
  check looked only at `reference`, so a target already carrying a plain field
  of that name got a second one, and nothing rejects duplicate field names.
- `FieldForm.to_field_spec` re-validates what it built. It populated the spec
  by attribute assignment, which pydantic does not validate, so an unknown
  `isa_tag` reached the saved YAML and failed only on load-back.
- The spec-builder routes go through the library's guards: a root entity that
  names no entity is refused (`SpecBuilder.set_root_entity`), and a duplicate
  rule name is reported instead of appended (`SpecBuilder.add_rule`). Both
  guards existed; the routes assigned and appended around them.
- The MCP tools advise what `create_entity` accepts. Three built their answers
  from `nested_fields` while the repository validates a parent-child pair
  against `child_fields`, which honours the spec's `owns:` markers — ISA 1.0
  uses them in 33 places, so the two disagreed for 13 entity types.
  `create_entity` suggested creating a `Comment` under an Investigation,
  `get_profile_relationships` (which the server instructions name as the
  authority on the hierarchy) listed child types that cannot be created, and
  `validate_relationships` warned that impossible links were missing.
- `create_dataset` reports the profile's root entity instead of `null`. It read
  `facade._spec.root_entity`, which is populated only when a caller passes a
  pre-loaded spec, so the documented field was null on every real call — while
  the server instructions tell agents to add entities root-first.
- The profile comparison report escapes the spec content it renders. Every
  value — entity and field names, descriptions, patterns, examples, profile
  ids — was interpolated raw into a page served as `text/html`, and profiles
  are not all first-party: comparing one carrying `<script>` ran it in the
  reader's browser.
- Starting the MCP server no longer kills whatever holds its port. Any
  listener reported by `lsof` was sent SIGTERM and then SIGKILL, from an
  unauthenticated local route, so a click could stop an unrelated dev server
  or tunnel. The existing `_check_mcp_responding` check now decides: an orphan
  of ours is still cleaned up, anything else is reported and left alone.
- A rejected payload no longer destroys the dataset it failed to replace.
  `_load_tree` cleared the store first, so in strict mode a malformed node
  aborted the load after the caller's data was already gone — the very thing
  `load()` guards against for an empty payload. The tree path now snapshots
  and restores.
- A child survives a reload under a parent that has no identifier value,
  routine for the drafts the UI persists. `to_dict` emitted a parent link only
  as `_parent_unique_id`; where the parent had no identifier there was no link
  at all and the children became roots. The node id is written only as a
  fallback, so parent links still resolve by identifier wherever there is one.
- An owned `type: entity` nested field keeps its direction on reload.
  `linking.linked_reference_value` writes a scalar for such a field but reload
  read only lists, so the field was never linked there and the reference pass
  then linked it backwards — isa's `Process.executes_protocol` came back with
  the Protocol as parent and the Process as its child.

### Changed
- ADR 005's second decision — which parent field references a child of a given
  type — is made only in `facade/linking.py`. It had five other homes
  (`agent/mcp/tools/entities.py` twice, `api/validation.py`, `pride/export.py`,
  `ui/helpers/entity_helpers.py`), and one of them inverted the mapping, which
  takes the LAST matching field where linking.py takes the first: a parent
  declaring two nested fields of one child type grouped its children under the
  wrong table. The gate test claimed to catch a second home but scanned for a
  single string covering the other decision only; it now parses each module and
  fails on the selection pattern itself.
- Cross-record uniqueness moved out of `validators/dataset.py` into
  `validators/uniqueness.py`: the rule type, the profile-to-rules resolution,
  the checker and its predicate selection. The tree walk stays with the
  validator and is passed in, so the checker does not carry a second copy of
  it. `dataset.py` was 1018 lines against the project's 1000-line limit.

### Added
- `httpx` is declared as a runtime dependency. It is imported at module level
  by the MCP ontology tools, which the server imports at import time, but
  reached the environment only through `mcp`'s own pin — the transitive
  arrangement the project rule forbids.
- Every shipped requirement carries an upper bound below the next major, and a
  test enforces both rules. Only `mcp` was bounded; a lockfile-based suite
  stays green while a fresh install resolves a new major, which is how
  `mcp` 2.0 removing `mcp.server.fastmcp` broke fresh installs once already.
  No resolved version changed: the bounds sit above what was already locked.
- A test that fails when any file under `src/` exceeds 1000 lines. The limit
  was a rule with no gate, which is how it drifted past unnoticed.

## v0.40.0 (260816)

### Fixed
- `POST /api/dcat/metadata` writes what it says it saved (260816 review). It
  assigned the catalog metadata and answered `{"status": "saved"}` without the
  `auto_save` every other mutating route calls, so the title, publisher and
  licence a user typed — for exactly the profiles that cannot derive them —
  were gone after a reload.
- An entity type resolved case-insensitively is stored as resolved. Both
  repositories kept the caller's spelling after `require_helper` had resolved
  it, and everything downstream compares canonical names with `==`: a
  lowercase child type was accepted by the resolver and then rejected as an
  invalid child, and a mis-cased PARENT silently broke the reference lookups
  so the child was stored mis-linked rather than refused.
- The spec-builder rule editor no longer destroys a nested predicate through
  its error path. A predicate the rows cannot express is kept via a hidden
  `where_keep`, emitted only by the read-only branch; the error path passed
  empty typed rows unconditionally, flipping the form to the editable branch
  and dropping that flag, so the user's next save wrote `where = None` with no
  message. The same for `when`.
- Parent-scope uniqueness is per parent across files. `validate_directory`
  shares one accumulator so a global-scope rule can span files, but the
  parent-scope key was the file-relative path alone, so `studies[0]` in two
  files was one scope: two MIAPPE investigations each carrying their own OU-1
  and OU-2 reported 2 false "not unique within parent scope" errors, and now
  report none. Records reported invalid become valid; nothing that passed
  starts failing. Single-file validation was never affected. Global scope,
  which no shipped profile declares, is pinned by a test.

### Fixed
- A client built from a supplied spec validates against it (260816 review).
  `MetaseedClient.from_spec()` / `from_yaml()` are the documented way to use a
  custom or generated schema, but `validate()` discarded the spec the client
  held and re-resolved one by (profile, version) from disk — which does not
  exist for a supplied spec, so every entity came back "Unknown entity type:
  X - Profile not found" and a genuinely invalid entity was indistinguishable
  from a valid one. Engine construction is now separable from its loading
  (`build_engine_for_entity`), and `validate_entity` accepts the specs the
  caller already has. Clients built by profile name resolve exactly as before.
- The child-create form no longer offers the parent reference as an editable
  field. Which field that is now comes from the profile's `reference:`
  declaration rather than a guess at `f"{parent.lower()}_id"`, which matched
  only single-word parents with an `_id` suffix: MIAPPE's
  `observation_unit_id` and every ENA `_ref` field were shown to the user, and
  filling one linked the entity to whatever was typed instead of to its parent.

### Changed
- The spec builder names a generated back-reference in snake_case
  (`observation_unit_id`), matching every shipped profile, rather than
  `observationunit_id`. The `reference:` declaration carried the meaning
  either way, so existing generated profiles keep working.

### Fixed
- Exports no longer drop records silently (260816 review).
  - The FAIR Data Station export descends past an entity with no JERM class
    instead of dropping its whole subtree. `walk` returned at the top for an
    unmapped node, so the branch that meant to skip it and keep going never
    ran — an Investigation with an unmapped level beneath it exported nothing
    below that level, and the unmapped-entity warning named only the entity,
    never the content lost under it. Surfaced descendants attach to the
    nearest mapped ancestor.
  - ISA-Tab study tables carry characteristics and factor values authored as
    child entities, not only those embedded in the sample. The MetaboLights
    importer creates them as children, so an import-then-export round trip
    emitted `Characteristics[Organism]` and lost every other qualifier.
  - A factor value is named by `factor_name`, which every ISA-shaped profile
    declares, rather than `category`, which none of them declare on
    `FactorValue`; it had been producing anonymous `Factor Value[]` columns.
    The round-trip fixture that authored the forbidden shape (and so agreed
    with the bug) is corrected.
- An ontology service that cannot be reached reports *not checked*, never
  invalid (260816 review). `TermRouter` caught every source failure and
  returned `None` — the same value that means "asked, and the term is not
  there" — so `check_term` concluded the value was wrong. Measured against the
  shipped examples, an outage where the ontology is known but the term
  endpoint fails reported 61 of 61 ontology values as invalid (miappe/1.1 26,
  miappe/1.2 20, isa/1.0 15); all 61 now report as unchecked, and nothing that
  passed before fails now. The router raises `TermSourceUnavailableError`
  instead of returning `None`, a source that could not be reached no longer
  blocks the other sources from being asked, and `has_ontology_sync` raising
  no longer escapes `check_term` as a crash.
- The `get_ontology_term` MCP tool no longer answers "Term not found" when OLS
  is unreachable: `_make_request` raises on a transport failure or a 5xx and
  returns `None` only for a genuine 4xx, and the tool reports
  `{"checked": false}` with the reason. The same for `list_ontologies`. Three
  of the tool's tests had been passing only because the router swallowed a
  blocked network connection.
- A loaded entity is stored once (260816 review). `load_nested` — the path
  behind `load_yaml` and every shipped example — materialised each embedded
  child as its own node but left the whole child object inside the parent's
  containment field, so every entity below the root was held twice and every
  save or export emitted it twice. The loader now separates an entity's own
  data from the children embedded in it; a plain string in the same field
  names a child rather than embedding one, and is kept as the reference it is.
  This also fixes deletion: `delete_entity` removed the node while the
  parent's copy of the record stayed behind and was re-emitted by `to_dict`
  and by every exporter, which no unlink could have repaired while the
  duplicate existed.
- An unreadable dataset file is no longer written over (260816 review). A
  failed read left `FileEntityRepository` empty and indistinguishable from one
  opened on a new file, so the next create/update/delete serialized that
  emptiness over the user's records — a transient permission error or a
  half-written file destroyed the dataset. A failed load is now recorded and
  every save refuses with `DatasetLoadFailedError`, naming the file and the
  original error, until a `reload()` succeeds; a genuinely empty file still
  saves. Saves are also atomic (write beside the target, rename over it), so
  an interrupted save no longer produces the truncated file that made the
  next load fail.

## v0.39.0 (260815)

### Changed
- `graph.js` is reusable by other applications (#254). The drawing — legend,
  per-type counts, click-to-hide filtering — was closed behind its transport:
  the endpoint was `BASE_URL + '/api/graph'` with no way for a host to name
  its own dataset, and nothing drew the graph on an ordinary page load, so an
  embedder got a blank canvas and no error. `renderGraphData(data)` is now the
  public drawing entry point for a host with its own transport; `loadGraph`
  takes a URL and otherwise reads `window.METASEED_GRAPH_URL` at call time;
  and the graph draws itself on DOMContentLoaded where its container is
  present, suppressible with `METASEED_GRAPH_AUTOLOAD = false`. The contract
  is documented under Guides and gated by a scan test.

## v0.38.0 (260814)

### Removed
- The `api/rest.py` FastAPI app. It was a second REST surface — miappe-only,
  unauthenticated, still titled MIAPPE-API — that nothing served: no CLI
  command, no script entry point, and the hub (the deployed REST surface)
  never mounted it. `from metaseed.api import app` is gone with it.

### Added
- The `isa-miappe-combined` profile ships with the package (#49): the ISA
  framework extended with MIAPPE 1.2 phenotyping entities, reconciled in 0.2
  to one identifier key, one Factor/FactorValue model, geolocation on Study
  and material source inline on BiologicalMaterial (27 entities, 55 rules;
  the naive 0.1 combination is retained). Documented under Profiles.
- Supply-chain closure for releases (#65): Dependabot update PRs (pip and
  actions, weekly, grouped) carry fixes through the same gated CI as any
  change; every release attaches a CycloneDX SBOM of the full locked closure
  (base + all extras + dev); and PEP 740 attestations are explicit on the
  Trusted-Publishing upload. The rest of the acceptance already held: PRs
  are blocked on the lint/format/mypy/pytest gate, coverage publishes on
  release, and pip-audit sweeps the locked closure.
- The DCAT export is SHACL-gated (#29): every suite run validates a sample
  export against the vendored DCAT-AP shapes (SEMICeu/dcat-ap_shacl, pinned
  by vendoring) through pySHACL, offline — with the class declarations the
  shapes' unresolvable owl:imports were meant to supply added explicitly,
  since without them nothing is targeted and every graph "conforms". A
  deliberately broken graph is asserted to report, so a passing report
  means something.
- The hub-consumer contract is a test (#70): `tests/hub_contract.py` freezes
  every symbol metaseed-hub imports from metaseed (generated by
  `scripts/regenerate_hub_contract.py` from the hub's actual imports), and
  the contract test resolves each one — renaming or deleting hub-used
  surface turns metaseed's own CI red before a release ships the break.

### Changed
- `OntologyService` is the synchronous OLS adapter, full stop: its async
  `search`/`get_term` twins — ~200 byte-identical lines that had already
  drifted once and had no production caller — are deleted. Async access goes
  through `TermRouter`, whose `search`/`get_term` wrap the sync
  implementations in a worker thread; a scan test keeps the twins from
  growing back.
- Nested-entity resolution binds to the generated class, not to a mutable
  global. The model context's profile:version was set by every `get_model`
  call and facade build while `_convert_nested_entities` ran at validation
  time — so building a second facade for another profile made every later
  validation through the first resolve nested entities in the WRONG profile
  (MIAPPE and ISA share entity names). A generated class now carries
  `__model_key__` and resolves its nested types under it. The two parallel
  model caches with different key schemes are one: `get_model` reads and
  writes the same `ModelContext` store the resolution reads, and
  `ModelRegistry` is deleted (only `ModelNotFoundError` remains).
- The parent-child invariant of the entity tree is decided in ONE module
  (`facade.linking`, ADR 005): which parent field references a child type,
  the LIST-vs-ENTITY shape rule, and the structural link/unlink. The store
  and both repositories apply the same decisions to their own
  representations, and a gate test fails if the shape rule grows a second
  home — the dangling-reference bug class the 260814 triage fixed three
  times is now unwritable without editing the one module that owns it.

## v0.37.0 (260814)

### Added
- `pride/2.0`: a `Publication` is identified by its `doi` (#249) — `title`
  is a display label two submissions can share. A MAJOR version because the
  marker changes what existing datasets are keyed by; 1.0 is untouched. The
  doi-or-pubmed question is answered with a value-dependent rule
  (`publication_identity`): a publication without a `pubmed_id` must carry a
  `doi`.
- A self-referencing field must not close a loop (#250). Two shapes resolved
  and therefore passed the existence check: a record naming itself, and a
  cycle (`A.parent = B`, `B.parent = A`) — both of which a tree render or an
  ancestry export walks forever. `DatasetValidator` now reports them as
  `reference_self` and `reference_cycle`, blocking value errors on the same
  channel as `reference_integrity`, reported against the cycle's members
  only: a clean record hanging off a pre-existing loop is not blamed for it.

### Fixed
- `to_graph` draws list-valued references — one dashed edge per member — so
  MIAPPE's `Event.observation_unit_ids` finally appears; it is the one link a
  containment tree cannot show (#251). A reference edge whose endpoints
  already share a containment edge carries `redundant: true`: still drawn,
  since the reference is declared, but a consumer can suppress or style it
  without re-deriving containment itself.

## v0.36.0 (260814)

### Fixed
- Silent data-loss and wrong-write paths: `load()` refuses a payload with
  neither `tree` nor `entities` instead of clearing the store; nested-array
  linking no longer depends on input order (a parented mid-level node still
  links its own children); deleting a child removes its identifier from the
  parent's reference field (file and memory paths); an exactly-one-child
  (`type: entity`) reference stays a scalar instead of being coerced into a
  list; nothing the file repository returns can mutate its internal store;
  and a child that fails to save for any reason stays in the form with an
  error instead of vanishing.
- Validation gaps: `validate(cascade=True)` descends entity-typed (singly
  nested) children — Darwin Core's Event and Organism were never visited —
  and no longer feeds the child dict into the parent's model;
  `TypeConverter._to_boolean` reports an unrecognized value as a failed
  conversion instead of storing `False`; a malformed local vocabulary file
  names itself at load and degrades term checks to NOT_CHECKED instead of
  raising inside validators; PRIDE's file-mapping presence rules fire on an
  empty mapping instead of being skipped by it.
- UI correctness: notification toasts show the message, not the literal word
  "error" (seven swapped call sites, now gated by a scan test); every table
  mutation route applies the cell editor's valid-field gate (bulk, paste,
  file parts, malformed paste entries); switching profiles clears the stale
  version; server redirects stay inside the mount prefix; the explore routes
  answer bad input with 400 and name the malformed profile spec; the field
  editor can author `isa_tag`; the typing-time uniqueness warning and the
  conditional formatting in exported workbooks derive from one `key_columns`
  rule.
- MCP and CLI: `create_dataset` proves the profile loads before touching the
  live session; `metaseed migrate` exits non-zero on per-file errors, tracks
  every mutation it makes, and keeps `_node_id` while a dangling parent link
  still needs it; `metaseed validate` reports an unknown entity cleanly and
  runs profile-declared `validate` actions — the ProteomeXchange
  submission/CV checks are now reachable from the shell (new `validate`
  action kind in the adapter registry).
- Profile machinery: a renamed profile (`jerm` → `seek`) resolves on every
  lookup path including the constructor default; `SpecBuilder.update_field`
  validates through the model like `update_rule` (bad `isa_tag`, duplicate
  identifiers, and half-applied edits all refused); the merge comparator
  derives its attribute set from `FieldSpec.model_fields` instead of a
  9-item memory of it; merged entities keep their `seek` role config; the
  least-restrictive merge lets an unconstrained profile drop bounds and
  neither strategy returns an empty `Constraints()`.
- Exports and SEEK: the ISA-Tab investigation names its `s_*.txt` study
  files; a draft value cannot make the ENA XML unparseable; the downloaded
  DCAT card carries the user's catalog metadata and dataset name like the
  page card (exports can now declare host-context parameters); each
  MetaboLights assay reads the MAF it declares (multi-MAF studies import
  again); the SEEK sync resolves JERM roles from ontology annotations at all
  three remaining name-only sites; Controlled Vocabulary ids keep their
  entity namespace end to end; `SyncResult` reports `synced_count` and a
  `created_count` that actually excludes reused records, with reuse recorded
  for studies and assays too.

### Removed
- The `llm` package (`LLMService`): wired to no interface in this repository
  and unused by the hub. Dead per the project rule that a capability
  reachable only as a library call is unfinished work.
- Dead declarations kept alive only by their own tests: `mime_types` on the
  parser protocol and parsers, `get_parent_identifier`,
  `SpecBuilderState.is_active`/`get_entity_names`; the export-side
  `collect_entities_by_type` was renamed `collect_rows_by_type` to end the
  same-name/different-meaning collision; the triplicated spec-builder
  `_require_spec` bodies now delegate to `access.require_spec`, gated.
- Docstrings stopped promising behavior the code does not have: the file
  repository's nested-children format and default-path claims, `create()`'s
  ontology-validation note, the controlled-terms identifier claim, and the
  model registry's version-key contract.

## v0.35.0 (260813)

### Fixed
- `ValidationError.kind` survives every boundary that rebuilds errors: the
  cascade path, `validate_directory`'s file prefixing, the extraction agent's
  `ValidationIssue` (which gained a `kind` field) and the public API's
  `ValidationIssue` (likewise). The VALUE/COMPLETENESS split was computed by
  the validators and then discarded at each of these, so every consumer
  downstream saw a half-entered dataset as blocking-invalid. One gate test per
  boundary now constructs a missing-required-field error and asserts the kind
  arrives.
- Profile versions order numerically. Both "latest version" answers — the
  catalogue's and the spec filesystem's — sorted version strings as text, so
  releasing 1.10 after 1.9 stepped *latest* back to 1.9. One
  `version_sort_key`, used by `SpecLoader.list_versions` (the root every
  caller reads) and the descending list.
- `applies_to` means the same thing at load time and run time. The load-time
  predicate checks matched entity names exact-case and read a bare string as
  "all", while the engine normalises case and separators — the same defect
  class as the 54 silently-disabled rules, one layer up. One matcher
  (`specs.schema.applies_to_entity`), imported by both.
- Six places stopped bypassing the object the application composed for an
  ambient or private one: the facade asks its injected loader for the root
  entity; the adapter-export route builds its client with
  `MetaseedClient.from_facade` instead of `__new__` plus a private attribute;
  `EntityService` takes its change notifier by injection instead of
  try-importing the websocket module; spec notes travel through the
  `SpecPersistence` port instead of a path computed beside its return value;
  the browser CRUD auto-saves pass the app's composed dataset factory; and the
  dataset-manager factory holds one manager per live state (evicted with the
  state) instead of a weakly-held manager that vanished between requests with
  its `current_dataset` silently reset.
- A failing spec-builder edit changes nothing. Rule and field edits assigned
  the stored object attribute by attribute, so an unreadable value halfway
  left the draft half-edited (and the field route 500'd on top). Both build a
  copy and swap it in on success; the rule form's error path now keeps the
  typed `when` rows as well as the `where` rows.
- SEEK provisioning enriches CV terms through the application's term-source
  router instead of a never-passed `OntologyService` parameter: the route now
  supplies the composed source, so a locally configured vocabulary enriches
  too, and a term gets an IRI only when a hit's label matches the enum value
  exactly.

### Removed
- Code superseded by mechanisms that shipped earlier, verified unused by the
  hub before deletion: the `metaseed.core` package (exception hierarchy,
  execution context, serialization helpers — no production callers),
  `validate_term`/`validate_term_sync` (replaced by three-outcome
  `check_term`), `ChainedTermSource` and `VocabularyStore.as_source`
  (replaced by `TermRouter`), `BrAPIClient.observations()` (never called),
  the pre-split 1775-line `ui/static/js/app.js` (its pages load the split
  modules), the unused `ctx` parameters on `SpecLoader` methods, and the
  facade-era `to_json_dict` serialization tests.

### Fixed
- The spawned MCP server can no longer deadlock on its own logging. It was
  started with piped stdout/stderr that nothing drained, so once uvicorn's
  access log filled the ~64KB OS pipe buffer the child's next write blocked
  and the server froze mid-request. Output goes to `mcp-server.log` under the
  user data directory; a server that dies on startup reports the log tail.
- `validate_ontology_terms` (MCP) asks the configured term sources instead of
  speaking OLS4's HTTP API directly, and answers with three outcomes: a
  vocabulary configured on the server is now visible to it, and an OLS outage
  reads as `checked: false`, never as invalid data. The adapter gate has been
  widened to list the tool, and its exemption for this module is now stated to
  cover the OLS catalogue alone — this is the tool that slipped through it.
- The SEEK importer's 4xx degradation fires. It caught `httpx.HTTPStatusError`,
  which `SeekClient` never lets escape (it raises `SeekApiError`), so an
  instance without ISA-JSON observation units aborted the whole import instead
  of importing the study without samples.
- Loading a dataset keeps its catalog metadata. The load set the catalog card
  and then called `reset()`, which clears it — so opening a dataset wiped the
  card it was opening, and the next save persisted the wipe.

## v0.34.0 (260813)

### Added
- A term source declares whether it can serve interactive lookup, and how
  expensive it is to materialise (#247, sections 1 and 4). A picker is a person
  waiting at a keyboard: plan07 measured OLS answering PO in 51 seconds and PATO
  in 32 against 20-55 ms from a local store, which is not slow but unusable —
  while looking fully implemented, because nothing could tell the difference.
  `search_sync(..., interactive=True)` now leaves out a source that says it
  cannot serve a picker, and the term-search route names what it left out as
  `not_asked` so the dialog can say so: a shorter list of results is otherwise
  indistinguishable from there being less to find. Validation still asks
  everything — a slow source is the right thing to ask whether a term exists.
  An adapter that declares nothing is read as interactive, so nothing that works
  today stops working.

  Cost (`none` / `cheap` / `large` / `unknown`) is declared but not acted on
  here: metaseed materialises nothing, so it skips nothing, and the declaration
  exists so a consumer that does import ontologies reads one interface instead
  of inventing its own. `TermRouter.capabilities()` reports the worst case it
  holds.
- `within` constrains validation, not only the picker (#229). A field scoped to
  a branch of an ontology accepted any term in that ontology when a dataset was
  validated, so the restriction held only where values were *offered* — and a
  rule enforced only in the picker is one that typing or importing walks around.
  The term port gained `is_within_sync(term_id, ancestor)`, answered from OLS4's
  `hierarchicalAncestors` endpoint, which is the same relation `childrenOf`
  scopes the picker by.

  Three outcomes, as everywhere else in this check: beneath the branch passes,
  demonstrably outside it is reported (`NOT_IN_BRANCH`), and anything that
  cannot be established is *not checked*. That covers a flat local vocabulary
  with no hierarchy to walk, a service that did not answer, an OLS page that
  truncated, and — the case that matters for MIAPPE — a 200 carrying no
  ancestors, which OLS returns both for a term it does not host and for one
  genuinely at the top of its tree. Reading either as "not beneath" would report
  every Crop Ontology value as wrong.

  `within` is also settable from the field editor. It reached `FieldSpec` and
  the MCP tools when the picker learned about branches, but never the web spec
  builder, so a profile author working there could not declare the restriction
  the validator now enforces.

  Blast radius measured before shipping: two shipped fields declare `within`
  (`Event.event_accession_number` in miappe 1.1 and 1.2) and no shipped example
  populates either, so no shipped data changes verdict. A populated one reports
  *not checked*, since OLS carries no CO_715 and no local vocabulary for it
  ships.
- A reference may declare that its target resolves outside the dataset
  (`reference_scope: external`, spec_version 0.8). A reference has meant one
  thing — the target is a record in this file — but many identifiers are minted
  elsewhere: Darwin Core's `acceptedNameUsageID` names a taxon in GBIF's
  backbone, `occurrenceID` can name a museum catalogue record, and DiSSCo and
  ENA both carry external accessions. Declaring those as plain references
  reported correct data as broken, so they were left undeclared and checked by
  nothing at all. Three outcomes now, as the term check has: a value naming a
  record here is still checked, one that does not is reported as *not checked*,
  and only a within-dataset reference can be broken. "Not checked" is reported
  once per field with a count, not once per value — a checklist of 10,000 rows
  would otherwise repeat itself 10,000 times.
- Darwin Core declares its three self-referencing identifiers (`parentEventID`,
  `acceptedNameUsageID`, `parentNameUsageID`), which had been waiting on that
  key. The cycle guard in `EntityStore` was already in place for them. Measured
  against every shipped example: no error count changed.
- The spreadsheet export leaves an externally-scoped reference column
  unrestricted. Offering only this dataset's rows would tell someone their
  correct value is wrong.
- Validation rules can depend on field values (#211, spec_version 0.7,
  [ADR 003](docs/architecture/decisions/003-value-dependent-validation-rules.md)).
  A `cardinality` rule may carry a `where` predicate selecting which items it
  counts; a `uniqueness` rule may carry one selecting which records it compares,
  which is how an exemption is written; and a `conditional` rule may carry
  `when`/`require`, a requirement that depends on another field's value. The
  legacy `condition` only ever tested whether fields were *present*.
  A rule about *some* of a collection had no expression, so "exactly one
  attribute is the display column" lived in a checker outside metaseed — which
  found a template with zero display columns that metaseed reported as valid.
  A predicate is a mapping (`{field, op, value}`, or a group `all`/`any`/`not`),
  not an expression string: a mapping is canonical under `canonical_json`, so
  reformatting one cannot change a content hash or force a MAJOR bump. Its
  one-line spelling survives as the rendering, which is what messages, the rules
  list and `spec_validate` show.
- A predicated failure states what was counted and out of what — "expected
  exactly 1 of 24 'attributes' to match is_display_column == true, found 0" —
  and names the offending members when there are too many, by the item entity's
  own `is_label`/`is_identifier` field. "Expected 1, got 0" cannot be acted on
  against 24 children.
- Predicates are checked at profile load and by `spec_validate`, not when a
  record is validated: a predicate naming a field the entity does not declare is
  a rule that never fires. Bounds (depth 8, 64 nodes, 256-entry literal lists)
  are structural and checked once, which the form has no backtracking to defeat.
- The rule editor builds a predicate as rows of (field, operator, value), with
  the field offered from the fields the counted entity declares — so the
  load-time "unknown field" error is unreachable from the editor. A predicate
  that nests deeper than rows can show is displayed as its one-line spelling and
  survives a save untouched.
- `SUPPORTED_SPEC_VERSION`: metaseed had no record of which format versions it
  understands, so a profile using a newer construct failed with a message naming
  the rejected key and not the reason. The load error now says which.

### Changed
- `spec_add_rule` and `spec_update_rule` take every attribute of the rule format,
  gated by a test against the model. They took six; an agent could declare a
  cardinality rule's type but not its bounds, a uniqueness rule but not its
  scope.
- A rule edit whose only difference is its predicate is classified on its own
  terms rather than as "the rule changed". Adding a `where` narrows what a rule
  rejects, so it is compatible — except on a rule with `min_items`, where
  narrowing the counted population is exactly how a record that satisfied the
  bound stops satisfying it. Editing or removing one is breaking: predicate
  containment is not decidable here, the same reason a changed `pattern` counts
  as tightened.
- `is_identifier` is compared per entity rather than per field (#212). What a
  consumer can observe is which field an entity is keyed by — the marked one, or
  absent a marker the first non-reference one — so declaring the field inference
  already resolved to is now classified `identifier_declared`, compatible: it
  records a decision the format was already making and re-keys nothing. Marking a
  different field, dropping a marker inference would not reproduce, or reordering
  fields past an undeclared identifier is `identifier_changed`, breaking. Before
  this, saying out loud what a profile already did counted as a breaking change,
  which is why three shipped profiles carried an undeclared identifier.
- `isa` 1.0 `Process`, `miappe-htp` 1.0 `Location` and `ObservationLevelHierarchy`
  declare the identifier they were already keyed by. No version was bumped,
  because nothing about them is keyed differently. Two of the five entities the
  advisory reported are unchanged and stay reported: `miappe-htp`
  `SpatialDistribution` is a value object with no identity of its own, and
  `pride` `Publication` is identified by its `doi` rather than the `title`
  inference picks — moving it is a real change and belongs in a MAJOR version.
- One definition of the identifier rule, `specs.schema.identifying_field`, used by
  the facade, the weak-identifier advisory and the comparator. It was written out
  three times; three copies of an inference rule is three chances to disagree
  about what a dataset is keyed by.

### Fixed
- A validation rule scoped to a nested entity now fires on the path the
  application validates through. A profile writes `SampleAttribute`, the dataset
  validator reaches a nested child as `sample_attribute` and its own root as
  `sampletype`, and the three were compared on case alone — so the root matched
  and every nested entity missed, silently disabling 54 rules across the shipped
  profiles. Found while wiring #211, whose first constraint is a rule on a
  nested entity. Blast radius measured against every shipped example: no error
  count changed.
- An entity annotated with the JERM class it represents is exported as it
  (#234). The SEEK role map read the entity's *name* against nine strings and
  never its `ontology_term`, so a profile derived faithfully from JERM exported
  almost nothing: an entity called `Experiment` annotated as an Assay was
  skipped, while one merely named `Assay` and annotated with nothing was
  exported. The annotations were decorative on this path.

  Only the class an annotation *names* is read — `JERM:Assay`,
  `…JERMOntology#Assay`. The recognised names were read from the ontology
  itself: JERM declares 294 classes and no numeric accession at all, so
  `JERM:00021` names nothing there and stays unmapped rather than being matched
  against an invented table. Four of those classes have a place in the chain
  SEEK's reader walks, along with the three subclasses JERM declares beneath
  `Assay`; the observation-unit level is PPEO's `observation_unit`, which is
  what this exporter emits. `treatment` is a real JERM class with no slot in
  that chain, so it is reported rather than placed as something it is not. A
  release-gated test re-reads the ontology and fails when a recognised name is
  not in it.
- An entity that maps to no JERM class is named in a warning rather than
  silently omitted. The complaint in #234 was not that the export fails, but
  that it succeeds while producing less than its author expects.
- miappe 1.2 types its method and event accessions as ontology terms, as 1.1
  and the MIAPPE checklist do; they were plain strings, so their values were
  checked by nothing. The event field also carries the branch the standard
  names (`within: CO_715:0000006`). Both stay optional and sit beside required
  free-text names — MIAPPE's own answer to a method or event with no term yet
  is to fill in the name and leave the accession empty, and an `ontology_term`
  field accepts free text and omission regardless. The 1.2 example carried the
  same wrong AGRO accessions as 1.1 (`AGRO:00000007` is *desuckering*,
  `AGRO:00000006` is *irrigation process*); removed on the same grounds. Both
  MIAPPE examples now validate clean.
- A child entity held singly is validated as an entity. Only list-valued
  children were descended into, so an entity nested one-to-one — Darwin Core
  nests both its Event and its Organism this way — was never visited: its own
  fields were checked against its *parent's* spec, reporting every one of them
  as "Extra inputs are not permitted", and its references were never checked at
  all.
- Reference integrity works for a profile that does not use MIAPPE's
  `unique_id`. Only entities carrying a field literally named `unique_id` were
  ever registered, so for Darwin Core (`occurrenceID`), DiSSCo (`identifier`)
  and ENA (`alias`) the registry stayed empty and a declared reference could
  never resolve. Nothing reported it, because a reference is only checked when
  the field holds a value — the failure was invisible until Darwin Core
  declared its first reference and a plainly-present identifier came back "not
  found". The referenced field is now read from the declaration itself: a field
  saying `reference: "Occurrence.occurrenceID"` states that an Occurrence is
  referenced by its `occurrenceID`. `unique_id` is still always registered.
- Darwin Core declares its within-dataset cross-references, as the other five
  profiles do: `Event.occurrenceID`, `Location.eventID`,
  `Identification.occurrenceID` and `Organism.occurrenceID` (#246). A consumer
  rendering reference pickers gave DwC users free-text boxes where every other
  profile got a checked lookup. Measured across every shipped example: no new
  errors in Darwin Core, and one surfaced in the ISA example — `assay_id`
  declares `reference: "Assay.filename"` and names something that is not an
  Assay filename, which the empty registry had been hiding.
- A reference field naming its own entity type can build a hierarchy without
  the risk of closing one. Because a reference decides the parent here, two
  records naming each other each became the other's parent: the dataset then
  had no roots at all — every node had a parent, so it read as empty — and the
  `children` graph recursed without end. A node is never parented under one of
  its own descendants, and the refusal is logged rather than silent.

  No shipped profile declares a self-referencing reference yet, so nothing
  changes today. Darwin Core is full of them — `parentEventID` names another
  Event, `acceptedNameUsageID` another Taxon — and this is what has to be right
  before those can be declared (#246).

### Changed
- An `ontology_term` field that names no ontologies means **any** ontology, now
  stated in the schema and pinned by tests rather than left to be inferred
  (#246). The value is still checked to be a real term; only the restriction is
  lifted. `isa` and `seek` both declare `OntologyAnnotation.term_accession`
  this way, so the one field whose declared type is literally "ontology term"
  offered a consumer nothing — read as "no lookup" instead of "unrestricted".
  A test also fails if no shipped profile relies on this any more, so the
  documented meaning cannot come to rest on nothing.

## v0.33.0 (260812)

### Added
- A value in an ontology-term field is checked against the ontologies its field
  names, not merely against OLS at large: a field declaring
  `ontologies: ["to"]` no longer accepts a phenotype term (#215). The pointer
  had been decoration since it shipped.

  Three outcomes rather than two, because a boolean cannot carry the one that
  matters: a value is right, wrong, or **not checked** — and an OLS outage
  produces the third. Someone else's downtime must not mark a researcher's data
  invalid, and a check that silently reports "fine" when it learned nothing is
  worse than none.

- Vocabularies can be held locally, as JSON files kept apart from the
  specifications that use them (`METASEED_VOCABULARIES`). A spec names an
  ontology and says nothing about where its terms come from, so one vocabulary
  serves many specs and is versioned on its own. Several files may declare the
  same ontology and layer in filename order, which is how a project extends a
  vocabulary someone else maintains without forking it; each term remembers
  which file supplied it.

### Fixed
- MIAPPE's own specification decides what its accession fields take, replacing
  declarations that contradicted it (#248). The checklist says a scale
  accession comes from the **Crop Ontology** (illustrated with
  `CO_322:0000510`); the profiles declared the Units Ontology, which made every
  Crop Ontology scale in the shipped example report as wrong — the declaration
  was at fault, not the data. Method accessions now allow the Trait Ontology,
  as the standard states. The event accession keeps `co_715` and gains
  `within: CO_715:0000006`, because the standard scopes it to that branch.

  The example's event accessions are removed rather than replaced: they named
  real AGRO terms meaning the wrong things — `AGRO:00000007` is *desuckering*,
  not sowing; `AGRO:00000006` is *irrigation process*, not fertilization — and
  `AGRO:00000012` does not exist at all. MIAPPE requires a CO_715 term, CO_715
  is not in OLS and AgroPortal needs a key, so no real accession could be
  verified. An absent optional field is honest; a wrong one teaches a wrong
  identifier. The ISA example's five unresolvable EFO and NCBITaxon accessions
  and miappe 1.2's Units Ontology scales were removed on the same grounds.
- Validating a dataset no longer crashes when a reference field holds several
  identifiers or an embedded child. Both went straight into a set lookup, so
  three of the seven shipped examples — isa 1.0, miappe 1.1 and miappe 1.2 —
  aborted with `TypeError: unhashable type`, and no dataset shaped like them
  could be validated at all. An embedded object is not a dangling reference:
  the entity is present and is checked when the walk reaches it.
- A reference dropdown offers each row once. Every entity is present twice —
  as a stored node, and as the dict still embedded in its parent — and the
  picker walked both, so it listed 96 Samples for a dataset holding 24 and
  doubled every other type. The export was fixed for this; the picker was left
  behind. Measured against the MIAPPE example: option counts now equal the
  stored entities exactly, type by type, so nothing was dropped along with the
  repeats.
- The ontology-term check runs where a researcher can see it. It existed, and
  was reachable from the library API, the MCP tools and the CV validators, but
  not from `DatasetValidator` — which is what the application validates
  through — so nobody editing a dataset was ever told that a value came from
  the wrong ontology (#215). Reported as rule `ontology_term`; a value that
  could not be checked is still not reported.

  Measured against every shipped example: only miappe/1.1 changes, where it
  surfaces 11 pre-existing contradictions between the profile and the example —
  `scale_accession_number` declares `uo` while the example carries CO_321 scale
  terms, and `event_accession_number` declares `co_715` while the example
  carries AGRO terms. Both are real inconsistencies in shipped content, not
  false positives, and neither the profile nor the example has been changed to
  hide them.
- A dataset written as a nested document loads through the client API. Every
  shipped example returned **0** entities from `load_yaml` — silently — because
  the loader read only the store's own serialization, where each entity carries
  a `_type`, and a document written by a person carries none. The examples are
  the natural source of realistic data for anyone building on metaseed, and
  none of them could be loaded by a consumer (#246). `ProfileFacade.load_nested`
  loads a document directly, honouring `owns` containment and treating a plain
  string in a child field as the reference it is.
- A load that drops every entity now says so. Returning zero quietly is how a
  whole dataset went missing unnoticed; the warning names the method that does
  work.
- A range of quantities is checked as quantities, however the rule is written.
  Routing by operand type first reached only the path that *infers* a rule's
  type; the same parsing existed a second time for rules declaring
  `type: date_range`, so writing that one line of YAML over two numeric fields
  still produced "not a valid date". Both paths now share one parser and one
  builder. Where a declared type contradicts its operands the data wins — a
  numeric field cannot hold a date — and the contradiction is logged rather
  than quietly reinterpreted. No shipped profile declares the type explicitly,
  so no shipped rule changes. Any `A >= B` condition became
  a date-range rule whatever it compared, so Darwin Core's
  `maximumDepthInMeters >= minimumDepthInMeters` reported two floats as "not a
  valid date" and those two fields could never both be populated (#246).
  Comparisons are now routed by the declared type of their operands, and
  `NumericRangeRule` checks the numeric ones.

  Measured across every shipped profile: two rules change, both Darwin Core's
  (depth and elevation). MIAPPE's four date comparisons are still date ranges.
  A comparison whose operand types cannot be resolved keeps the date reading it
  had.
- A profile's own identifier pattern is enforced instead of MIAPPE's. Any field
  named `identifier` or `unique_id`, in any profile, was given MIAPPE's shape —
  alphanumerics, underscores and hyphens — chosen by the field's name. DiSSCo
  identifies a specimen by a DOI, which contains `:` and `/`, so the profile's
  own pattern and the imposed one could not both be satisfied and no valid
  DiSSCo specimen could be created while identifier validation was on (#246).

  Measured against every shipped profile: only DiSSCo changes. The identifier
  patterns declared by isa, metabolights, miappe, pride and seek are identical
  to the default that was being imposed, and `seek-ready-template` declares
  none and keeps it.

### Changed
- Reading a document is its own module (`metaseed.facade.documents`) rather
  than four methods on a facade that had grown to thirty-eight. It depends on
  three questions — store this entity, what may nest in this type, does the
  profile declare containment — stated as a protocol, so it can be exercised
  without a profile, a spec loader or a store. `ProfileFacade.load_nested` and
  `load_yaml` are unchanged for callers.
- The example route asks the facade to load a document instead of walking it
  itself. Its private copy of that walk was what made the previous entry's bug
  possible: the application could load a nested dataset and a library consumer
  could not, because only the application had the code.
  `tests/test_ui_does_not_reimplement_the_library.py` fails if a UI module
  grows its own entity-tree walk again.
- OLS is now one term source among several rather than the only one. Term
  lookup goes through a router (`metaseed.services.terms.get_term_source`)
  holding whichever adapters are configured, asked in order, with the rule that
  the first source claiming an ontology answers for it alone — otherwise a list
  someone narrowed on purpose would be silently widened again by a public
  service. `TermSource` is a Protocol, so an adapter for a service metaseed has
  never heard of conforms by having the methods, without importing metaseed.

  This reaches the interfaces, not just the library: the term picker in the UI
  and the MCP search and lookup tools built OLS4 HTTP queries themselves, so a
  vocabulary held locally could not appear in a dropdown no matter what was
  configured. `tests/test_term_sources_are_adapters.py` fails when a module
  reaches for OLS directly again.
- The entity lookup asks the endpoint the page names (`data-lookup-url`),
  defaulting to the standalone application's `/api/lookup/`. An application
  embedding these tables serves its own — the hub's is scoped to a dataset —
  and could not before, so its reference columns had no lookup at all.

## v0.32.1 (260812)

### Fixed
- An entity was exported twice: once as its own row, once as the dict still
  embedded in its parent's data. Every child appeared in the sheet twice, and
  the copy carried no parent, since only a stored row knows what it hangs from.
  The ENA example exported 12 samples where it has 6, 27 files where it has 15,
  and an analysis that appeared to belong to nothing. A copy is recognised by
  being contained in a stored row under the same parent — not by identifier,
  because entities repeat one legitimately and deduplicating on that deletes
  real rows (16 sample attributes, in the attempt before this one).
- The uniqueness rule treated an entity's first field as its identifier, which
  is what the facade falls back to when a profile declares no key. ENA's
  `File.filename` and every attribute `tag` column were flagged on every row
  that repeated by design. A column counts as a key when the specification says
  so, or when another entity references it.

## v0.32.0 (260812)

### Added
- Exported spreadsheets carry the standard, not just its column names, after
  RightField (Wolstencroft et al., 2011): a column with a declared vocabulary
  becomes a dropdown, a column that names another sheet picks from the rows
  that exist, and an identifier column objects when it repeats. The terms and
  where they came from travel in a hidden sheet, so nothing semantic is lost to
  a label.

  An ontology is documented, never embedded — NCBI Taxonomy cannot go in a
  spreadsheet and a dropdown of thousands is worse than typing — so those
  columns stay free text and are checked on import instead.

  The rules warn rather than block: a vocabulary is rarely complete, and
  someone who knows their value is right should not be locked out of their own
  spreadsheet. Whatever they accept stays coloured by conditional formatting,
  which also catches pasted values — validation dialogs never fire on a paste.

- Exported sheets are readable by the person filling them in: real Excel tables
  (so a row typed underneath inherits the banding and the dropdowns), the
  heading row and identifier column frozen, each heading carrying its
  description from the specification as a comment, columns sized to their
  content, and wrapped text.

### Fixed
- Timestamps written by the library were the machine's local time with no
  offset: a dataset's `modified` field, the same field in the file and
  filesystem repositories, and the date stamped into export filenames. A naive
  timestamp cannot be ordered against a UTC one, so "which copy is newer" was
  guesswork across a DST change or a differently configured machine. All clock
  reads are UTC, and a test fails on a naive one.

### Added
- A release gate that refuses a tag with no matching `CHANGELOG.md` section.
  Sixteen releases once shipped without an entry because the rule existed only
  as prose; it runs before the test suite, so a missing entry fails in seconds.

### Changed
- The built-in `seek` profile is described as what it is: the full model SEEK
  can represent, for exploring and visualizing an instance. Only its ISA core
  syncs and its `Project` root does not, so it is a reference model rather than
  an upload target — `seek-ready-template` is the profile to build on.

## v0.31.0 (260811)

### Fixed
- Pushing a dataset to SEEK twice created a second copy of everything. Nothing
  looked for what the previous push had made: only Sample Types were ever
  reused. Investigations, Studies, Assays and Samples are now found before they
  are created, and what was reused is reported separately from what was
  created.

  Matching is by title within the parent, because SEEK's ids stay in SEEK:
  nothing here records them. The cost is that renaming a record in the dataset
  makes the next push create a new one and leave the old behind — a rename to
  do in both places, rather than a copy of SEEK's ids to keep in step.

## v0.30.0 (2026-08-10)

### Added
- Excel import: the Import button also takes a workbook exported by metaseed,
  sniffed by content. The export writes a `_parent` column carrying the tree
  (no profile declares `parent_ref`, so the linkage must ride along), and the
  import feeds the same loader JSON uses. A workbook from a different profile
  is refused instead of importing nothing silently.
- Long optional-field sections in entity forms get a filter box (more than
  eight fields); a 43-field section becomes type-what-you-want.

### Changed
- Excel export writes every cell as text, so gene names stay names and
  identifiers keep their leading zeros. An empty scalar list exports as an
  empty cell — it exported as "0", which failed validation on reimport and
  silently dropped the whole entity.
- Profile descriptions in the new-dataset picker clamp at five lines with the
  full text in a tooltip under the title; Load Example aligns right.
- The seek sync links a material to its assay through the field the profile
  declares as a reference, not by scanning values for anything that matches.
- `_mapping` is public as `metaseed.mapping`; four adapters share it.

## v0.29.0 (2026-08-05)

### Added
- The SEEK page shows what a profile becomes **before** uploading: a browsable
  panel of the Sample Types (each expandable to its columns) that provisioning
  will create, and the Extended Metadata the Investigation, Study and Assay
  records carry. It refreshes live with the profile/version dropdowns and writes
  nothing to SEEK. Backed by `metaseed.seek.preview.build_model_preview`, read
  from the same plan `Provision` executes so it cannot drift.
- `seek-ready-template`, a minimal ISA-shaped built-in profile
  (Investigation → Study → Assay → Sample) whose datasets upload to SEEK with
  nothing left behind, plus a guide on authoring SEEK-ready profiles.
- A study's data files sync to SEEK as one remote data file linking to their
  common base URL, so externally hosted files (e.g. an S3 bucket) are recorded
  by filename without uploading bytes. `DataFile` is a valid SEEK role.
- The SEEK page can provision a chosen profile **version**, not only the latest.
- A dataset can be imported into SEEK through its FAIR Data Station importer,
  driven from the UI.

### Changed
- The SEEK page describes provision, sync and export in the user's terms, and
  explains that "Project" is a project on the SEEK server.
- A sync that leaves entities behind now warns instead of reporting plain
  success, and says once, actionably, why each entity was skipped.
- A plain `list` field is sent as the single string SEEK's Text attribute
  expects, and every synced sample is given a title SEEK will accept.
- The property URI is percent-encoded wherever a dataset is exported, not only
  where it is provisioned; a gate keeps provisioning and export naming a field
  identically, so a sample is never rejected for a URI the two sides disagree on.

## v0.28.0 (2026-08-04)

### Changed
- The built-in profile is named for the platform it describes rather than its
  ontology: `jerm` became `seek`.
- A dataset keeps loading under the profile name it recorded, so renaming a
  built-in profile does not orphan datasets authored against the old name.

## v0.27.0 (2026-08-04)

### Fixed
- A property URI is built so a field name cannot break it (a name containing a
  space produced an invalid URI and SEEK rejected the sample type); the refusal
  reason SEEK returns is now reported instead of a bare failure.
- A profile is listed once whatever case its directory carries.

### Changed
- A specification's help text is shown rather than hidden in a `title`
  attribute, and the help cursor is offered only where there is help.

## v0.26.0 (2026-08-04)

### Added
- `tests/test_public_api.py` gates the public surface: the stable-surface table
  in `docs/specification/api-contract.md` is compared against `metaseed.__all__`
  in both directions, every promised name must resolve, and the documented
  import example must run.

### Changed
- An incomplete entity can be saved, and the editor reports what it still needs
  instead of refusing the save. Required fields drive validation reporting, not
  whether a record can be stored.
- The empty canvas accepts the double-click it invites, and the field form is
  reusable with its checkbox layout fixed.
- The core no longer imports the web application. Importing
  `metaseed.cli.migrate` used to construct the FastAPI app; `get_datasets_dir`
  moved to `metaseed.paths`, `metaseed.ui` resolves the app lazily, and the MCP
  host's dependency on the shared editing session is declared once in
  `metaseed.agent.mcp.ui_session`.
- The dataset factory is supplied to the UI rather than discovered by it.
  `metaseed.ui.datasets` no longer imports the MCP server to find out whether an
  agent session is running; `set_factory` is called by whoever composes the
  application.
- `DEFAULT_DATASETS_DIR` was hardcoded to `~/.local/share` in two modules, so
  `XDG_DATA_HOME` was honoured for specs and ignored for datasets. Both now
  derive from the same base.

### Removed
- `UniquenessRule` and `EntityReferenceRule` from the validation engine, with
  the `available_refs` parameter that fed the latter. Neither could ever fire:
  a fresh engine is built per record, and the reference rule was constructed and
  then discarded. Uniqueness and reference integrity are enforced by
  `DatasetValidator`, which is unchanged.
- The dissco 0.4 rule `scientific_name_required`, which duplicated a field
  already declared `required: true` and whose `condition: required` could never
  pass.

### Fixed
- A save callback bound `auto_save` when the session was built, so a test that
  patched it afterwards still ran the real one and wrote to the user's datasets
  directory.

## v0.25.0 (2026-08-02)

### Added
- `import_from_database` MCP tool and a matching web route, so a public record
  can be imported by accession from the editor as well as from a tool call.
  Both go through one seam in `metaseed.adapters`.

### Changed
- Coverage is measured once per release instead of on every pull request, where
  it trebled the gate for a number nobody reads mid-review. The threshold still
  blocks a publish.
- Validating an extracted record now runs the profile's cross-field validation
  rules, not only the record's own field constraints. `validate_extracted`
  previously ignored `validation_rules` entirely, so a profile rule could not
  reject a record on that path. Rules needing sibling records (`uniqueness`) or
  a child collection (`cardinality` over children) still cannot be evaluated on
  a single record and are skipped rather than reported as passing.

### Removed
- `tests/fixtures/isa_examples/`, referenced by nothing and carrying real
  researcher names, institutional addresses, telephone numbers and ORCIDs.
  `tests/test_no_real_personal_data.py` gates the parts a test can decide.

## v0.24.0 (2026-08-01)

### Added
- The twelve declarative field markers are settable from the MCP spec tools:
  `codename`, `ontologies`, `unique_within`, `dcat`, `owns`, `is_identifier`,
  `is_label`, `example`, `options`, `unit`, `label`, `tier`. The set is derived
  from `FieldSpec.model_fields`, so it cannot drift from the schema. An unset
  marker is absent from the serialized spec rather than written as `false`, so
  the content hash does not record whether one was toggled.
- `SpecBuilder.warnings()`, advisory findings that never affect validity, and a
  `warnings` key on `spec_validate`. The first warning reports an entity whose
  identifier is not declared and whose inferred one is an optional free-text
  field. It finds five such cases in shipped profiles (issue #212).

## v0.23.0 (2026-07-31)

### Added
- `metaseed.deprecation.deprecated`, giving the documented deprecation policy a
  mechanism: it warns at the caller's line, requires a removal version, and
  appends the notice to the docstring. Deliberately absent from `__all__`.
- `MetaseedClient.load(data, on_skip=...)` and the public `SkippedNode`.
  Permissive loading is opt-in and the callback both enables it and receives the
  reports, so it cannot be switched on without somewhere for them to go.

### Fixed
- A nested entity whose parent node carried no `id` was flattened into a root,
  because recursion passed the stored id rather than the one the node was
  created under.
- `SpecBuilder.validate()` now reports a `list` or `entity` field with no
  `items`, which previously validated clean. `items` naming a primitive is
  still valid.

### Changed
- Pull requests run the fast gate (lint, format, types, tests). Before this the
  workflow ran only on tags, where the job skips itself, so branch protection
  required a check that could never report.

## v0.22.1 (2026-07-31)

### Added
- `metaseed migrate-specs`, repairing profile versions the 0.22.0 validator made
  unloadable. Dry-run by default; normalisation is explicit (strip a leading
  `v`, pad a single integer, drop a pre-release suffix, truncate three or more
  components and flag it lossy), and anything underivable is reported rather
  than guessed.
- `SpecBuilder.update_field_constraints(entity, field, *, clear=(), **values)`,
  merging constraint edits. Constraints are one object holding eight named
  values, so assigning it wholesale silently dropped the seven not supplied.

### Fixed
- The loader created an empty `Constraints` object when a rule applied nothing
  to a field, so identical content hashed two ways and broke the round-trip
  stability the content hash promises.

## v0.22.0 (2026-07-31)

### Added
- Profile versions are validated as `MAJOR.MINOR` and mean something: MAJOR
  signals that datasets valid under the previous version may fail.
- `content_hash` and `short_hash` on `ProfileSpec`, a canonical fingerprint that
  is stable across a YAML round trip and unaffected by key order, so two specs
  claiming the same name and version can be told apart.
- `compare_specs` and `required_bump`, classifying every change between two
  specs as breaking or compatible, and the `spec_compare` MCP tool.

### Changed
- Publishing is gated on a fresh-resolution install of the built wheel. The
  locked test suites cannot see resolver drift: mcp 2.0.0 satisfied an unbounded
  `mcp>=1.0.0` pin and removed `mcp.server.fastmcp`, so every fresh install of
  v0.21.0 crashed while CI stayed green.

### Note on earlier releases

Entries for v0.13.0 through v0.21.1 were not written at the time and are not
reconstructed here; `git log` between the tags is the record for those versions.

## v0.21.1 (2026-07-30)

### Fixed
- `mcp` is bounded below 2.x. Version 2 removed `mcp.server.fastmcp`, which the
  MCP server imports directly, so an unbounded requirement let a fresh
  resolution install a version that breaks on import. Lockfile-based suites
  stayed green while fresh installs failed.

## v0.21.0 (2026-07-30)

### Changed
- The spec-builder graph core was extracted into a reusable factory so the hub
  can consume it instead of maintaining a fork.

## v0.20.1 (2026-07-30)

### Fixed
- Reference edges name both connected fields; entity-only edges hid the join
  columns.

## v0.20.0 (2026-07-30)

### Added
- MCP agents can link spec entities into a tree. A flat spec validates but is
  unusable, so the tools now express parent-child nesting.

### Fixed
- BrAPI transport failures are translated into the mistake they usually are,
  rather than surfacing as a bare connection error.
- A selenium test waited for presence rather than visibility, so the hidden
  seek-role select made it flaky.

### Changed
- Documented that validation feedback is spec-derived and must not be
  re-implemented, and corrected the `ValidationResult` truthiness claim.

## v0.19.0 (2026-07-27)

### Fixed
- Every PRIDE record is imported as its own entity, and `doi`, licence and
  experiment types are no longer dropped.

## v0.18.0 (2026-07-27)

### Added
- The DCAT record is offered as an export for every profile, and PRIDE and
  MetaboLights datasets describe themselves in DCAT. A publishing platform can
  bind a card to where it serves the dataset; a repository accession is recorded
  as provenance rather than as the card's identity.

### Changed
- MCP tools serve the caller's session rather than the process default. A host
  passes the resolver that identifies its caller, and the MCP context has a
  scope a host can bind without a shared singleton.

## v0.17.0 (2026-07-27)

### Added
- `MetaseedClient.from_facade`, wrapping an existing facade.
- A normative Specification section in the docs, and a package front door that
  describes metaseed as multi-standard rather than MIAPPE-only.

### Fixed
- `ValidationIssue.field` is the bare field name, and the issue carries
  `entity_id`.
- The shared dataset factory is reused instead of a fresh one being created.

## v0.16.1 (2026-07-26)

### Added
- `AsyncSpecDraftStore` port with an in-memory default adapter.

### Fixed
- An entity's `is_identifier` field is respected when auto-creating
  back-references, and a child's parent reference is auto-filled from
  `parent_id`.
- PRIDE datasets held as child nodes export, not only inline-authored ones.
- Sample characteristics are emitted in the ISA-Tab study table.

### Removed
- Real personal data from examples and fixtures; tests are no longer packaged.

## v0.16.0 (2026-07-25)

### Fixed
- `AsyncDatasetRepository`, the async half of the storage contract, was restored.

## v0.15.0 (2026-07-24)

### Fixed
- The open dataset stays selected when reloading for a poll.

## v0.14.0 (2026-07-24)

### Added
- A declarative plugin capability model (`Action` plus UI surfaces).
- Import of Samples, Metabolites and DataFiles from ISA-Tab.
- Spec field markers for owning parent, declared identity and field metadata.

### Changed
- Adapter exports are offered on the dataset page, not only after a save.
- Publishing to PyPI happens on a version tag via trusted publishing.

## v0.13.0 (2026-07-23)

The release that introduced the SEEK integration.

### Added
- `metaseed[seek]`: a JSON:API client, Controlled Vocabulary and idempotency
  lookups, two-phase provisioning (create the model, then sync data), a SEEK
  export page, per-adapter plugin configuration, and FAIR Data Station Turtle
  RDF for SEEK's native import. Entity **role** became a SEEK-specific model
  constraint in the Spec Builder.
- A plugin registry with a feature switch and a Plugins UI page.
- PRIDE SDRF-Proteomics sample-to-data export, the MetaboLights Metabolite
  Assignment File (MAF), and CV-term compliance validation for both.

### Fixed
- Security: Excel formula injection in the UI export, a ReDoS on the MCP
  validate path, and path traversal via spec name/version and dataset names.
- Validation enforced rather than silently dropped: Pydantic constraints on
  every validation path, rule-level enum/pattern/range constraints, declared
  uniqueness across records, unknown rule types rejected, a required field set
  to `None` treated as missing, and files declaring an unknown entity `_type`
  rejected instead of failing open.
- List-cardinality rules are satisfied from created children.

### Removed
- Unbuilt async dataset infrastructure (no implementations, no callers) and
  dead symbols.

## v0.12.0 (2026-06-29)

A bidirectional bridge to scientific data repositories: import public metadata
into a validated profile dataset, and export a dataset back to a repository's
submission format. Each adapter is an optional extra, a pure mapper/writer, and
imports without pulling in the web framework. **First step — smoke-tested
against live records and code-reviewed, but not yet validated at scale or
against the real submission systems (except ENA export, which is XSD-valid).**

### New Features
- **ENA** (`metaseed[ena]`): import a study/sample/experiment/run accession into
  the `ena` profile; export ENA SRA submission XML. Files are referenced, not
  downloaded.
- **BrAPI** (`metaseed[brapi]`): import from any BrAPI v2 server (configurable
  URL + optional bearer token) into the `miappe` profile; export BrAPI v2 JSON.
- **PRIDE** (`metaseed[pride]`): import a ProteomeXchange `PXD` project into the
  `pride` profile; export the px `submission.px`.
- **MetaboLights** (`metaseed[metabolights]`): import an `MTBLS` study into the
  `metabolights` profile; export ISA-Tab + the MAF.
- **`metaseed.isatab.to_isatab`**: a shared ISA-Tab writer reused by the
  `metabolights` and `isa` profiles (and a head start for FAIRDOM-SEEK).

### Bug Fixes
- BrAPI read `observationLevel` and block/replicate from the wrong BrAPI v2
  nesting, silently dropping those fields on every conformant server
- ISA-Tab export duplicated each study's factors/protocols/assays into every
  study and dropped investigation-level contacts for multi-study investigations
- PRIDE `submission.px` lacked the `FMH` header and ordered FME columns wrongly,
  so it would not load as a submission
- MetaboLights dropped a study's contributors and publications (recorded on the
  study, not the investigation)
- ENA file checksums could misalign when a `fastq_ftp` URL segment was empty

### Internal
- The PRIDE and BrAPI clients page through all results (no silent truncation)
- A shared retry helper (`metaseed._http`) retries transient network failures
  (timeouts, connection errors, 429/5xx) across all repository clients
- The ENA export is validated against ENA's official SRA XSD schemas
- Integration approach documented in `docs/architecture/integration-adapters.md`

## v0.11.0 (2026-06-28)

### New Features
- DCAT export: a profile's dataset can be rendered as a DCAT catalog card in
  JSON-LD and Turtle. Mapping is spec-driven via a per-field `dcat:` annotation
  in `profile.yaml` (spec_version 0.5); RDF serialization uses rdflib behind the
  optional `metaseed[dcat]` extra. The UI exposes a card viewer with copy/download
  and an editor for explicit catalog metadata, so record-rooted profiles (Darwin
  Core, DiSSCo) also get a real card (#24, #27, #28, #53, #54, #58)
- Spec-builder MCP: `spec_*` tools to create and edit profiles over MCP, sharing
  the SpecBuilder engine with the UI (#51)
- `metaseed.forms`: framework-agnostic, profile-driven form generation that other
  apps can reuse without importing the web app
- Public `metaseed.list_profiles()` entry point
- `InvalidSpecError` raised by `MetaseedClient.from_spec`/`from_yaml`

### Bug Fixes
- MCP session state no longer reverts to the default profile after
  `create_dataset` (#32); fixed the deeper root where importing the UI installed
  the MCP context at import time — it now installs in the app lifespan
- DCAT serialization produces valid RDF for identifiers/URLs containing spaces or
  other non-IRI characters; the DCAT routes return a clean error instead of a 500
- `convert` honors `--profile` instead of defaulting to `miappe`
- `update_entity` returns the updated entity, not the pre-update snapshot
- A missing required field is reported once, not twice
- `batch_create` auto-fills reference fields like `create_entity`
- Spec merge resolves constraint-only field differences via the chosen strategy
  (e.g. most-restrictive wins) instead of silently taking the first spec
- The entity form fires the correct HTMX event via an explicit flag rather than
  matching the message text

### Internal
- The FastAPI app is loaded lazily from `metaseed.api`, so importing `metaseed`
  (or any submodule) no longer pulls in FastAPI/Starlette or the UI app
- Full multi-agent codebase review recorded in `docs/REVIEW.md`; all gates green
- Run tests in parallel (pytest-xdist); remove dead code

## v0.10.0 (2026-06-23)

### New Features
- Attach relational hints (`expected_children`, `typical_next`,
  `cross_ref_consumers`) to each `batch_create` result, matching
  `create_entity`, so agents building datasets in bulk keep the same guidance
  toward cross-referenced entities (#17)

## v0.9.2 (2026-06-23)

### Bug Fixes
- Make the ENA Sample fields `collection_date` and `geographic_location_country`
  optional. They are checklist-level attributes (e.g. checklist ERC000011), not
  properties of the base Sample, so requiring them universally blocked import of
  valid public ENA/DDBJ samples that omit them (#20)

## v0.9.1 (2026-06-17)

### Bug Fixes
- Materialize inline nested entity items (e.g. a File added under a Run) as
  standalone child nodes on save, so they appear in the tree and exports like
  entities created via the MCP

### Internal
- Update the ruff pre-commit pin to 0.15.7 and migrate the deprecated TCH rule
  codes to TC, so the formatter stops rewriting unrelated files
- Mark the browser-driven selenium tests and exclude them from the pre-push hook

## v0.9.0 (2026-06-16)

### New Features
- Add a "Stop Physics" control to freeze the entity-graph force simulation
- The MCP server advertises a usage workflow on connect (initialize instructions),
  so clients read the profile schema before creating entities

### Bug Fixes
- Persist the node id in saved datasets so the entity graph no longer re-adds
  unchanged nodes on every poll (the permanent "pop-in" / continuous redraw)
- Reject an unsupported entity type with the active profile's supported types and
  a closest-match suggestion instead of a dead-end "Unknown entity type" error

### Internal
- Make the MCP extraction prompts profile-agnostic (drop hardcoded MIAPPE examples)

## v0.8.1 (2026-06-15)

### Bug Fixes
- Respect the explicit TSV delimiter instead of letting the CSV sniffer override it
- Read Excel sheet names before closing the workbook
- Return 404 instead of a 500 when bulk-updating a field that is not nested

### Internal
- Make dataset entity-type detection profile-agnostic (no hardcoded MIAPPE field names)
- Resolve nested entity types from the spec only; remove field-name guessing
- Correct inaccurate docstrings, add missing type annotations, and record the review-appendix triage

## v0.8.0 (2026-06-15)

LLM relationship-guidance tooling for the MCP server (closes #17). All tools derive
from the active profile's schema and work for any spec.

### New Features
- `get_profile_relationships`: per-entity identifier, child types, and cross-references
- `get_example_dataset`: one cross-referenced instance of every entity type
- `validate_relationships`: flag empty references, unreferenced entities, and empty containers
- `validate_ontology_terms`: check `ontology_term` values against OLS with suggestions
- `create_entity` returns relational next-step hints (expected children, cross-reference consumers)
- Template tools and validation errors report the identifier field, field types, format
  constraints, and a note for entities that deviate from the `unique_id` convention

## v0.7.11 (2026-06-15)

### Bug Fixes
- Fix dataset load discarding all entities, causing apparent data loss on reload (#16)
- Stop entities that share an identifier from overwriting each other on load
- Dock the validation panel below the header so its close button is reachable

### New Features
- MCP validation errors name the identifier field and hint when an id alias (e.g. `unique_id`) is sent to the wrong type

### Internal
- Send a descriptive User-Agent to EMBL-EBI OLS and credit OLS in the UI and README
- Rename the "Spec Builder" UI label to "Builder"
- Repair the release workflow's test step

## v0.7.10 (2026-06-15)

Full codebase review with 24 confirmed fixes.

### Bug Fixes
- Preserve the `ontologies` field and fix enum loss during profile merges
- Report malformed dates as validation errors instead of aborting the run
- Keep falsy child-entity values (`0`, `False`, `""`) instead of dropping them
- Count nested entities so per-type counts match the total
- Add the missing `column_ontologies` key for unknown entity types

### Internal
- Bring the file repository to parity with the memory backend
- Return a copy from the ontology search cache to prevent caller mutation
- Remove dead code; correct docstrings, typing, and naming

## v0.7.9 (2026-06-10)

- Maintenance release (release tooling).

## v0.7.8 (2026-06-10)

### Bug Fixes
- Case-insensitive profile comparison in `get_or_create_facade`
- Fix display-name case and clarify button labels
- Allow saving drafts with incomplete ontology terms

## v0.7.7 (2026-06-10)

### Bug Fixes
- Allow underscores in ontology term prefixes during validation

### Internal
- Add a pre-push hook that runs tests (skipping network-dependent ones)

## v0.7.6 (2026-06-10)

### New Features
- Add a search filter to the datasets list
- Add `ValidationCheck` for detailed validation reports

### Bug Fixes
- Fix ontology modal single-select behavior; improve styling; remove inline autocomplete

### Specifications
- Use the `ontology_term` type for accession fields; restore the ISA term-accession rule

### Documentation
- Guides for the ontologies field and constraints UI; add an OLS4 browser link

## v0.7.5 (2026-06-10)

### New Features
- Add the `ontologies` field to `FieldSpec` for OLS lookup filtering

### Internal
- Light logo variants with PNG exports; extract helpers to reduce duplication

## v0.7.4 (2026-06-08)

### Bug Fixes
- `serialize()` returns JSON-serializable data (dates and URLs as strings)

### Internal
- Add safety tests against JSON serialization regressions

## v0.7.3 (2026-06-06)

### Bug Fixes
- Remove the internal `_node_id` from dataset serialization
- Use a distinct `data-testid` for the header validate button

## v0.7.2 (2026-06-04)

### New Features
- Add missing constraints to the PRIDE and MetaboLights specs

### Bug Fixes
- Stable graph node IDs using the entity identifier field

## v0.7.1 (2026-06-03)

### Internal
- Apply CropXR Python standards

## v0.7.0 (2026-06-01)

### Bug Fixes
- Make the ontology modal single-select by default

### Internal
- Refactor `facade.py`, standardize `Self` typing, add exception documentation

## v0.6.2 (2026-06-01)

### Documentation
- Add ontology lookup documentation

## v0.6.1 (2026-06-01)

### New Features
- Move up/down buttons for fields in the spec builder

### Internal
- Add open-source community files

## v0.6.0 (2026-06-01)

### New Features
- Explicit rule types and custom messages in the validation system

## v0.5.1 (2026-05-29)

### Bug Fixes
- Fix reference fields, graph edges, and spec-builder tests
- Use a contextvar instead of patching a removed global in tests

### Internal
- Refactor the API: extract helpers, add public accessors, memory optimization
- Ignore all Selenium tests in the release workflow

## v0.5.0 (2026-05-28)

### New Features
- Add the `MetaseedClient` public API with a clean boundary
- Tree serialization format with auto-detect load; `get_entity_label`
- `load_yaml`/`from_yaml` on `ProfileFacade` and `MetaseedClient`
- `skip_validation` for permissive entity editing

### Internal
- Make `invalidate_cache()` public on `AppState`

## v0.4.0 (2026-05-28)

### Breaking Changes
- Remove global state management in favor of dependency injection
- Remove backward-compatibility globals from dataset_manager.py
- MCPContext now required for MCP tools

### New Features
- Add full dataset validation in UI (Validate button in header)
- Add parent-child relationship validation in MCP entity creation
- Add DatasetManagerFactory for managing dataset managers per AppState

### Bug Fixes
- Fix state synchronization between MCP and UI (root cause of dataset loading bugs)
- Fix graph not updating when MCP creates entities
- Fix Explorer and Spec Builder routing

### MIAPPE Profiles
- Add events field to ObservationUnit in MIAPPE 1.1 and 1.2 (matches original spec: "0+ per study/observation unit")
- MIAPPE-HTP already had this field

### Internal
- Create MCPContext dataclass for explicit dependency injection
- Centralize state management in app.state.mcp_context
- Update MCP tool prompts to emphasize importing only explicit data

## v0.3.9 (2026-05-28)

### Spec Builder Enhancements
- Add copy to clipboard button for YAML preview
- Add edit YAML directly feature with Apply/Cancel
- Redesign YAML preview modal with cleaner styling
- Unify all modals with dark theme and larger size
- Fix button alignment in preview header
- Remove non-functional +Relationship button

### MetaboLights Profile
- Fix validation rules to reference merged Assay entity
- Add multi-technique study support documentation
- Clarify when polymorphism is needed vs enum-based differentiation

### CropXR Profile
- Create unified CropXR v1.0 profile with assay-type discriminator
- Combine phenotyping and sequencing into single profile
- Remove old fragmented profiles (cropxr-phenotyping, cropxr-sequencing)

### Documentation
- Add MetaboLights design discussion
- Update JupyterLab demo with MetaboLights example
- Document entity relationships (nested vs reference)

## v0.3.8 and earlier

See git history for previous changes.
## v0.3.7 (2026-05-26)

### Changed
- Fix Selenium test to use correct btn-new-dataset testid
- Refactor facade and UI components for better separation of concerns
- Add files field to ENA Run entity
- Refactor entity storage to use ProfileFacade as source of truth
- Fix loading to link children via parent's nested arrays
- Auto-fill reference fields when single parent exists
- Add study_ref field to ENA Sample for parent auto-detection
- Add lenient loading to handle schema evolution
- Add edge case tests for MCP data integrity
- Fix MCP parent linking duplication and add schema validation tests

## v0.3.6 (2026-05-21)

### Changed
- Remove embedded files from Run, use File.run_ref reference instead

## v0.3.5 (2026-05-21)

### Changed
- Add run_ref field to ENA File entity for parent reference

## v0.3.4 (2026-05-21)

### Changed
- Add version to footer and fix spec builder navigation

## v0.3.3 (2026-05-21)

### Changed
- Use first field convention for entity labels
- Revert is_identifier explicit marking in favor of convention
- Add is_identifier to spec builder and documentation
- Use field-level is_identifier instead of entity-level attributes
- Add spec-defined identifier_field and label_field support
- Style reference edges with distinct orange color
- Support string reference fields in graph (ENA sample_ref pattern)
- Use get_identifier helper instead of hardcoded field names
- Fix graph identifier mapping to check multiple fields
- Handle list and single reference fields in graph edge building
- Normalize reference fields to store IDs instead of embedded objects
- Disable graph polling since UI and MCP share state
- …and 20 further changes; see git history.

## v0.3.2 (2026-05-20)

### Changed
- Update dataset repository docs with async interface examples
- Add AsyncDatasetRepository and AsyncDatasetManager for database backends
- Add dataset repository architecture documentation

## v0.3.1 (2026-05-20)

### Changed
- Add tests for dataset DI refactoring
- Export DatasetRepository classes from repositories module
- Update MCP dataset tools to use DatasetManager
- Update API routes to use DatasetManager directly
- Refactor datasets.py to use DatasetManager
- Add DatasetManager with dependency injection support
- Add DatasetRepository ABC and FilesystemDatasetRepository

## v0.3.0 (2026-05-20)

### Changed
- Add MCP tools, JS modules, migration CLI, and refactor code
- Fix get_field_spec: check hasattr before accessing example
- Extract nested items from tree children for MCP-created entities
- Add validate_entity to validators module for shared validation
- Fix run_server to accept transport parameters from CLI
- Remove in-process MCP mounting, keep button-only approach
- Fix MCP API routes to use MCPServerManager for port 8001
- Fix MCP server mounting - actually mount SSE app at /mcp
- Remove trivial and redundant tests
- Reorganize UI helpers into subpackage
- Update architecture overview with MCP server and agent layer
- Consolidate label derivation logic to single implementation
- …and 20 further changes; see git history.

## v0.2.4 (2026-05-12)

### Changed
- Fix merger to include REMOVED fields from source profiles
- Remove orphaned isa-miappe-combined tests (profile was removed in 21e4d0e)
- Configure pre-commit to lint entire codebase
- Fix ruff linting error in test_examples.py
- Change spec builder default version to 0.1, remove fallbacks
- Fix get_root_entity_types to use facade's injected spec
- Add dependency injection to ProfileFacade for custom spec loading

## v0.2.3 (2026-05-08)

### Changed
- Remove isatools dependency (no longer used)

## v0.2.2 (2026-05-08)

### Changed
- Document REST API endpoints and Facade API
- Remove ISA importer feature
- Complete documentation for recent changes and missing profiles
- Refactor codebase based on code review
- Refactor test_examples.py for improved code quality

## v0.2.1 (2026-05-07)

### Changed
- Complete all examples with full entity list population
- Remove cropxr and isa-miappe-combined specs from built-in specs

## v0.2.0 (2026-05-07)

### Changed
- Add comprehensive example validation tests and fix field type mismatches
- Fix linting configuration for pre-commit consistency
- Fix API route to allow single profile for explore mode
- Add configurable base_url to templates for reusability
- Rename /merge/ routes to /explore/ and add get_templates_dir
- Export SpecPersistence and SpecProvider from metaseed.ui
- Extract reusable UI components with abstract interfaces
- Prevent saving specs with built-in spec names
- Restructure header: Logo | Nav | Breadcrumb
- Rename Explore to Explorer in nav
- Add explore mode to compare page
- Refactor CLI and add user feedback improvements
- …and 88 further changes; see git history.

## v0.1.0 (2026-04-24)

### Changed
- Add automatic versioning from git tags
- Improve code architecture with shared utilities and type hints
- Refactor routes.py into domain modules and encapsulate model context
- Complete DiSSCo spec with TombstoneMetadata entity
- Fix DiSSCo spec: mark modified field as required
- Add DiSSCo spec and improve ISA example and export
- Improve spec builder UI and field validation options
- Add interactive spec builder with ERD visualization
- Update validators, routes, and examples
- Add codename field to FieldSpec schema
- Add MIAPPE 1.2 specification and example
- Fix hierarchical graph levels with explicit level tracking
- …and 151 further changes; see git history.
