# 0041. Licence: Apache-2.0 for code, CC BY 4.0 for documentation

- Status: Accepted
- Date: 2026-12-11

## Context

The repository has no licence. It is private today. Without a licence, a reader of a public copy may read it and may not copy, change or run it.

The repository holds two kinds of work. One is code and configuration: OpenTofu, Helm charts, Rego policy, JSON Schemas, specs, scripts and the Python application. The other is prose and pictures: the plan, forty decision records, the READMEs and the generated diagrams. The prose is a large share of the work, and other projects may want to quote it.

Most of the project owner's repositories are under the Apache License 2.0. The recent ones (TOPAK, tla-kit and the diagram repositories) split by content type: Apache-2.0 for code, CC BY 4.0 for documentation, and a `NOTICE` file that says which is which. `diagrams/src/lib.py` and `diagrams/src/metrics.py` come from TOPAK, where they are Apache-2.0.

What the project builds on is permissive. The packages pinned in `app/pyproject.toml` today are jsonschema and PyYAML under the MIT licence, httpx and Shapely under the BSD licence, and defusedxml under the Python Software Foundation's. None of it is copied into the repository.

The source registry names data that belongs to others, each under its own terms ([0021](0021-source-registry.md)). A recorded response is committed only where its owner allows redistribution ([0022](0022-source-access-cache-and-evidence.md)). By the time this was accepted, recordings of four sources were committed under `app/tests/recordings/`, and the outline of each country, built from Natural Earth's files, under `sources/shapes/`. Each owner's terms allow them to be passed on. Two, the Open Government Licences of Canada and of the United Kingdom, ask for a statement of attribution wherever the information goes.

When this was written the repository was named `langchain-cloud`. The name contained "LangChain", a mark of LangChain, Inc. It has since been renamed ([0042](0042-the-project-is-named-gonogo.md)).

## Decision

License the repository by content type, as TOPAK and tla-kit do.

| Content | Licence | File |
| --- | --- | --- |
| Code and configuration | Apache License 2.0 (`Apache-2.0`) | `LICENSE` |
| Documentation: Markdown prose and the rendered diagrams | Creative Commons Attribution 4.0 International (`CC-BY-4.0`) | `LICENSE-DOCS` |

- **`NOTICE` sorts the content.** It names the copyright holder, lists which directories and kinds of file fall under which licence, and says what is under neither: material from TOPAK, the data of the registered sources, third-party software and other owners' names.
- **Files carry no licence header.** Each file already opens with a comment that says why it exists. `NOTICE` covers them by kind, so a new file needs nothing added.
- **Data from others keeps its owner's terms.** A recorded response and an outline built from another owner's files are under neither licence. `NOTICE` names each, where it lies, and the attribution its owner asks for.
- **A new kind of content changes `NOTICE` in the same change.** So does the first recording of each source, and each new set of outlines.
- **The licence texts are not edited.** `LICENSE` and `LICENSE-DOCS` are the published texts, byte for byte the files in TOPAK and tla-kit.
- **The same on every cloud.** Nothing here differs between AWS, Google Cloud and Azure.

## Consequences

- Anyone may use, change and redistribute the code, with a patent grant from each contributor. Whoever redistributes it keeps `NOTICE` (Apache-2.0, section 4).
- Anyone may quote or adapt the plan, the decision records and the diagrams with attribution.
- Whoever redistributes the repository passes on the attributions `NOTICE` gives for the data in it.
- A contribution comes in under the licence of the file it changes. There is no contributor agreement.
- `NOTICE` must stay true. It is one more file to read when a directory or a kind of content is added.
- The licences cover this repository and not what is built from it. The application image will contain other people's software. It needs a list of that software and its licences when it is first built (phase 4).
- The licences grant no right to anyone's name. `NOTICE` says the project is not affiliated with LangChain, Inc. or with the other owners it names.
- `app/pyproject.toml` may declare `license = "Apache-2.0"`. Nothing publishes the package, so nothing depends on it.

## Decided against

- **Apache-2.0 for everything.** One file and no sorting. It is written for software: its terms on source and object forms and on patents fit a decision record or a diagram poorly, and people who reuse prose expect a Creative Commons licence. Revisit if the split costs more than it gives, for instance if many files hold both kinds of work.
- **MIT.** Shorter, and the licence of LangGraph itself. It has no patent grant and no `NOTICE` mechanism, and it is not what the owner's other repositories use.
- **A copyleft licence (AGPL-3.0).** It would make whoever runs a changed copy as a service publish the changes. Nothing here needs that, and it would keep some readers from using the work at all.
- **No licence.** Enough while the repository is private. A public copy could be read and not used. Revisit only if the repository is to stay private for good.
- **A licence header in every file.** It repeats in some four hundred files what `NOTICE` says once, and sits above the comment that explains the file.

## Open questions

- A search of the trademark registers for the project's name before the repository is made public. The question this ADR first asked, whether the repository keeps a name that could be read as a product of LangChain, Inc., is answered: it was renamed ([0042](0042-the-project-is-named-gonogo.md)).
- Whether the source specs in `sources/` are code or documentation. They are sorted with the code here, because the application and the policy bundle read them. The readings in them are prose.

## References

- [0001](0001-record-architecture-decisions.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md)
- `../TOPAK/NOTICE`, `../tla-kit/NOTICE` and tla-kit's ADR-0011
- Apache License 2.0: <https://www.apache.org/licenses/LICENSE-2.0>
- CC BY 4.0: <https://creativecommons.org/licenses/by/4.0/legalcode>
- SPDX licence list: <https://spdx.org/licenses/>
