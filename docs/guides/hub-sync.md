# Pushing and pulling with metaseed-hub

Metaseed runs on one machine for one person; [metaseed-hub](https://github.com/sorenwacker/metaseed-hub) is the shared, deployed service a group works in. Both hold profiles (specifications) and datasets. This guide covers moving them between the two from the metaseed UI: a dataset or a profile built locally goes to the hub with *Push*, and one on the hub comes down with *Pull*. Nothing is merged automatically and nothing is overwritten without being chosen.

## One-time setup

The hub actions are hidden until the adapter is enabled and pointed at a hub.

1. Get a token for the hub. On the hosted hub, create an application token for the Metaseed Hub application in SRAM (the collaboration's **Application tokens** tab); it is as alive as your place in SRAM and SRAM shows it once. On a local hub, create a personal access token under **Access tokens** on your profile; the hosted hub accepts these too, but they outlive your place in SRAM. Either acts as you, so everything pushed lands in your account and your tenant.
2. In metaseed, open **Settings → Plugins**, enable **Metaseed Hub**, and set:
   - **URL** — the hub, e.g. `https://hub.example.org` (required).
   - **Access token** — the token from step 1 (required).
3. Press **Check connection**. A working connection shows which hub account and tenant the token acts as; a failure names the cause as the hub gave it (unreachable host, a token the hub refused and why, a hub too old for the exchange). A hub that could not check a SRAM token because SRAM was unreachable is reported as *not checked*, not as a refusal.

Every request to the hub runs beside the rest of the interface: while a push, pull or list waits for a slow or unreachable hub, the other pages, the graph and **Validate** keep answering. The waiting panel shows the failure once the hub has not answered within 30 seconds.

The token is stored in `settings.json` in your data directory, like the SEEK API key. Changing the hub URL deletes the stored token, and changing the SEEK URL deletes the SEEK API key, so a secret is only ever sent to the address it was entered for; enter it again with the new address.

## Datasets

### Push

On the datasets overview every dataset's card has **Push to hub**, the upward arrow beside **Delete**. Pushing creates a hub dataset of the same name, profile and version in your tenant, holding the same entities. If the hub already has a dataset of that name:

- identical content (the same entities under the same parents, in any order; neither a field's position within an entity nor how the file writes a link to a parent counts): nothing is sent, and the page says so;
- different content: the page shows what differs (entity counts per type, the entities that would be added, changed or removed) and offers **Replace on hub**. Nothing changes until that is pressed.

The hub stores every dataset in its own tree form; a dataset pushed as a flat list is stored that way too. Pulling and planning a push read that tree with the loader that reads a saved dataset, and write it out as a saved dataset is written, so a dataset saved in the hub's web interface pulls with all its entities and compares with a local copy in one form. Both need the dataset's profile installed here. The pull list still shows a dataset whose profile is not, with its entity count; pulling it is refused, and the page names the profile and version to pull first under **Settings > Plugins**, **Push / pull profiles**. `metaseed hub pull-dataset` refuses it the same way and exits with an error. `metaseed hub list` reported 0 entities for such datasets and a pull brought them down empty.

A push needs the dataset's profile to exist on the hub: a built-in profile always does, a user-local profile has to be pushed first (below). The hub refuses a dataset it cannot load under its profile (HTTP 422), and the page shows the hub's message.

### Pull

**Pull from hub** on the datasets overview lists your hub datasets (name, profile, version, entity count, last change) and the name each would be saved under. Pulling one saves it locally under the same name. If a local dataset of that name exists:

- identical content: nothing is written;
- different content: the pulled copy is saved as `<name>-hub` beside the local one, and the page says so. Merging is a manual step on your side.

A pull never writes over a dataset it did not come from. A hub name a local dataset cannot have, such as one with a space or a slash (`My trial 2026`), is saved under a name made from it (`my-trial-2026`). That name, and `<name>-hub`, get a number (`<name>-hub-2`) when a dataset already has them, so a second pull of a changed dataset does not replace the first copy.

### The outcome

A push or pull that changes the overview reloads it, and its outcome stays at the bottom right of the reloaded page: *Created*, *Replaced* or *Pulled* fades after five seconds, and a pulled copy saved beside a differing local dataset is a warning that stays until it is closed. A refusal by the hub is shown with the hub's reason and stays until it is closed.

### Provenance

Each pushed or pulled dataset records where it came from and when in its own metadata: the hub URL, the hub account, the direction and the time. The datasets overview shows this on the dataset's card.

## Profiles

### Push

On **Settings > Plugins**, under **Profiles on the hub**, **Push / pull profiles** lists your user-local profiles (those under your data directory, not the built-in ones), each with **Push as draft** and **Publish**. A push lands in *your* account as a **private draft** — only you see it. The hub keeps one draft per name and version, as your specs directory does: pushing the same version again updates that draft, and pushing another version adds a draft beside it. **Publish** (asked for explicitly, with a confirmation) releases it, and asks who for: **Everyone on the hub**, or one of the collaborations the hub reports for your account. Its groups are not offered: a release belongs to the collaboration. When the hub cannot be asked for them (an expired token, an unreachable hub), the panel says why above the list and offers **Everyone on the hub** only. A profile published to a collaboration is a release like any other, immutable and version-gated, and its members can build datasets against it, but for everyone else it does not appear at all. The choice is offered only when the hub knows of a collaboration for you; the hub applies its version-bump gate, so a name and version already published are not replaced — bump the version locally and publish again. A profile you published shows **Unpublish**, which withdraws it to your draft of that name and version, replacing a draft you already hold there (the hub refuses while datasets are built on it). Under **On the hub**, each of your drafts has **Delete on hub**, which deletes that draft after a confirmation; the hub refuses while datasets are built on it. `metaseed hub delete-profile <name> <version>` does the same from the command line. The push reports the content hash the hub stored, which matches the local profile's; the page and `metaseed hub push-profile` word the result the same way, from `ProfilePushOutcome.message`, and name a collaboration without its `urn:mace:surf.nl:sram:group:` prefix. Which entry on the hub is yours for a name and version (your publication, else your draft) is decided once, in `metaseed.hub.profiles.caller_entries`, for the panel, `metaseed hub profiles`, **Unpublish** and **Delete on hub**; an entry the hub does not mark as yours (`mine`) is not treated as yours. The command line and the page once disagreed on that for a hub that leaves `mine` out (#834). A profile kept as a LinkML schema (`profile.linkml.yaml`) is listed and pushed like one in metaseed's format; the hub stores metaseed's format, so the push sends the same profile written in it, and the content hash is the same.

A local profile that metaseed cannot read (invalid YAML, a repeated key, or content the profile format refuses) is listed as **unreadable** with the reader's message and offers no push, and the other profiles are listed as usual; `metaseed hub profiles` gives it `"on_hub": "unreadable"` and the message under `"error"` (#596). Pulling the hub's profile of the same name and version does not replace it: it counts as present with other content.

A profile the hub's own metaseed version cannot read is refused with HTTP 422 naming the field it did not expect — a template-bound profile (one carrying `seek_attribute_type` or `seek_controlled_vocab`) pushed to a hub running an older metaseed does exactly this. The hub has to be running a metaseed release that knows those fields; the message names which field, so the cause is not a guess.

### Pull

The same panel lists what the hub holds — your drafts and every published specification, each marked — with **Pull** on those not here. Pulling one saves it under your data directory as `<name>/<version>/profile.yaml`. The page then reloads with *Pulled* at the bottom right. A profile at that name and version already present locally, in either format, is not replaced: the page shows whether the two are identical or differ, and a differing one has to be removed or renamed locally before it can be pulled. The pulled text is checked as a profile, as loading it would, before anything is written; a hub answer that is no profile is reported and leaves the directory as it was. A name or version that would lead out of the data directory (`..`, a slash) is refused; such a profile on the hub is listed as *name not usable here*, without **Pull**. Profile files are found the way the profile loader finds them, so what the panel lists is what loads: a pull once wrote `profile.yaml` beside an existing `profile.linkml.yaml`, after which that profile no longer loaded.

## What the hub exposes for this

The hub's REST API (`/api`, bearer token) carries the exchange:

| Call | Used for |
|------|----------|
| `GET /api/me` | Connection check: the account and tenant the token acts as, and the collaborations a publish may name |
| `GET /api/datasets`, `GET /api/datasets/{id}` | Pull list and pull |
| `POST /api/datasets`, `PATCH /api/datasets/{id}` | Push (create, replace) |
| `GET /api/specs`, `GET /api/specs/{name}/{version}` | Pull list and pull |
| `POST /api/specs` | Push as a draft; `publish: true` publishes (refused when the version exists) |
| `POST /api/specs/{id}/unpublish` | Withdraw a published profile to a draft |

Everything else — comparison, the `-hub` suffix, provenance — happens in metaseed. Automatic two-way synchronisation (detecting changes on both sides and proposing the direction) is not part of this; push and pull are explicit.
