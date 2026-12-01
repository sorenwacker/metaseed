<figure markdown="span">
  ![Metaseed](images/metaseed-logo-400.png){ width="200" }
</figure>

# Metaseed

- **Try it without installing** — [the hub](https://metaseed.ewi.tudelft.nl/hub/), a hosted metaseed you sign into
- **Install it** — [`metaseed` on PyPI](https://pypi.org/project/metaseed/) · `uv tool install 'metaseed[profiles]'` for the command-line tool, the MCP server and the standard profiles, `uv tool install 'metaseed[profiles,ui]'` to add the web interface, `uv add 'metaseed[profiles]'` or `pip install 'metaseed[profiles]'` for library use
- **Source** — [metaseed](https://github.com/sorenwacker/metaseed) · [metaseed-hub](https://github.com/sorenwacker/metaseed-hub)
- **The hub's documentation** — [how the hosted version works](https://sorenwacker.github.io/metaseed-hub/)


Metaseed helps research teams create, validate and share standardized metadata. It supports domain standards such as MIAPPE, ISA and Darwin Core, and the submission formats of repositories such as ENA, PRIDE and MetaboLights. Each standard becomes a guided form with automated checks and suggestions from controlled vocabularies. Researchers can import public records, export files in the format a repository expects, and compare or combine standards without programming. Metaseed runs in the browser (locally or on the hosted hub), from the command line, from Python, or through an AI assistant.

Metaseed writes every standard in one common form. That makes standards themselves something researchers can read, examine and compare side by side: which information two standards share, where they differ, and what combining them would require. Where no standard fits, a group can define its own or combine existing ones.
