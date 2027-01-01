# Installation

## Requirements

- Python 3.11 or higher
- [uv](https://docs.astral.sh/uv/) package manager

## Install from PyPI

```bash
uv tool install 'metaseed[profiles]'      # library, command line, MCP server, and the standard profiles
uv tool install 'metaseed[profiles,ui]'   # the same plus the web interface
uv tool install 'metaseed[all]'           # every profile, the web interface, and every adapter
```

`metaseed` without an extra installs the engine and no profile. The profiles of the standards (MIAPPE, ISA, Darwin Core, DiSSCo, REMBI, Health-RI core) are a separate distribution, `metaseed-profiles`, installed by the `profiles` extra, and the ENA, PRIDE, MetaboLights and FAIRDOM-SEEK profiles come with their adapters' extras (`metaseed[ena]`, `metaseed[pride]`, `metaseed[metabolights]`, `metaseed[seek]`); until the distribution is installed, asking for one of them fails with an error naming `metaseed[profiles]`. A profile you build yourself, or one from another plugin, needs no extra.

In a virtual environment, use `pip install 'metaseed[profiles]'` or `pip install 'metaseed[profiles,ui]'`. The `ui` extra adds FastAPI, Jinja2 and python-multipart, which the web interface and the reusable web elements in `metaseed.web` use; the core does not import them. Run without the extra, `metaseed ui` exits with code 3 and prints the install command for `metaseed[ui]`.

## Install from Source

```bash
git clone <repository-url>
cd metaseed
make install
```

## Development Installation

```bash
make setup
```

This installs dev dependencies (pytest, ruff, pre-commit) and docs dependencies (MkDocs).

## Verify Installation

```bash
uv run metaseed version
make test
```

## Upgrading

### Upgrading from 0.78 to the next release

The FAIRDOM-SEEK adapter moved out of the `metaseed` distribution into `metaseed-seek`, with its `seek` and `seek-ready-template` profiles, its `metaseed seek` commands and its pages in the web interface ([ADR 007](../architecture/decisions/007-profiles-and-adapters-are-plugins.md), step 3). Upgrading with `pip install -U metaseed` removes them; install them with the extra:

```bash
uv tool install --reinstall 'metaseed[seek]'
pip install -U 'metaseed[seek]'
```

Datasets, your own profiles and the SEEK settings on the Plugins page are not affected.

### Upgrading to 0.78

The standard profiles moved out of the `metaseed` distribution into `metaseed-profiles`, and the ENA, PRIDE, MetaboLights and BrAPI adapters into distributions of their own ([ADR 007](../architecture/decisions/007-profiles-and-adapters-are-plugins.md)). Upgrading with `pip install -U metaseed` removes them; install them with the extras you use, or `metaseed[all]`:

```bash
uv tool install --reinstall 'metaseed[profiles]'
pip install -U 'metaseed[profiles]'
```

Datasets and your own profiles are not affected.

### Upgrading to 0.22

0.22 requires a profile spec's `version` to be `MAJOR.MINOR` (see [Profile Versioning](../api/schema-specs.md#profile-versioning)). Specs already on disk can violate the rule — earlier releases minted versions such as `1.2-dev-a1b2c3` when a template was cloned — and such a spec is still listed by `metaseed profiles` but fails to load.

After upgrading, check for affected specs and repair them:

```bash
uv run metaseed migrate-specs           # report only
uv run metaseed migrate-specs --apply   # rewrite the version values
```

The command reports anything it will not repair on its own rather than guessing; see [`migrate-specs`](../api/cli.md#migrate-specs).
