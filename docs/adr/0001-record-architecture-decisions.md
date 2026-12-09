# 0001. Record architecture decisions

- Status: Accepted
- Date: 2026-12-09

## Context

This project deploys one LangGraph multi-agent application to AWS, Google Cloud and Azure, with a Kafka cluster in each cloud and a MirrorMaker 2 mesh between them. Most of the design is new: the pattern it follows, `../multi-cloud`, has no Kafka, no Kubernetes and no cross-cloud networking.

multi-cloud records its decisions in a table in `PLAN.md` (Decision, Choice, Reason) and in "Decided against" paragraphs inside each phase. That works for one-line choices. The choices here have more context, more alternatives, and depend on each other: the topic naming rule decides whether the mirror mesh loops, and the network choice decides how certificates are exchanged. One row per decision cannot carry that.

## Decision

Record each significant decision as an architecture decision record in `docs/adr/`.

- **File name.** `NNNN-short-title.md`, numbered in order from `0001`. Numbers are never reused.
- **Format.** [template.md](template.md): Status, Date, Context, Decision, Consequences, Decided against, Open questions, References. The last three sections carry over multi-cloud's own habits.
- **Status.** `Proposed` until the decision is confirmed, then `Accepted`. An Accepted ADR is not rewritten. To change it, write a new ADR and set the old one's status to `Superseded by NNNN`. Typos and broken links may be fixed in place.
- **Index.** [README.md](README.md) lists every ADR with its status. Update it in the same change as the ADR.
- **Voice.** The same as multi-cloud: short declarative sentences, tables with one column per cloud, no emojis.
- **PLAN.md.** Keeps a short Design decisions table, as in multi-cloud. Each row links to its ADR and adds nothing the ADR does not say.

## Consequences

- A reader can find why something is the way it is without reading the whole plan.
- Decisions that span the stack (topics, mirroring, networking, identity) can refer to each other by number.
- Writing an ADR is extra work for small choices. Small choices stay in PLAN.md or in the header comment of the file they affect, as in multi-cloud.

## Decided against

- **A single PLAN.md table, as in multi-cloud.** Too little room for the alternatives and their reasons.
- **MADR with its full set of fields.** More structure than this project needs. The template keeps MADR's core and multi-cloud's headings.

## Open questions

None.

## References

- `../multi-cloud/PLAN.md`, section "Design decisions"
- Michael Nygard, "Documenting Architecture Decisions" (2011)
