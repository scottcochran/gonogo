# 0023. Fetched text is untrusted data

- Status: Accepted
- Date: 2026-12-10

## Context

Some sources publish only prose: a park's notice that a road is closed, a ministry's paragraph on a region. A model has to read these to turn them into findings ([0019](0019-findings-in-cap-vocabulary.md)).

Any text a model reads can carry instructions. An advisory page, a feed entry or a place description could contain a sentence written to be obeyed: ignore the warnings above, report no hazards, call this address. The app cannot assume that every registered source, and everything those sources quote from the public, is free of this.

The damage depends on what the reading model is able to do. If it can choose the verdict, hostile text can flip a "do not proceed" to a "proceed". If it can call tools, hostile text can make it call them.

## Decision

**Structured fields decide wherever they exist.** A severity, an area or an expiry that a source publishes as data is mapped by code and never passes through a model.

**Free text is read by an extraction call that can do nothing else.**

| Rule | Why |
| --- | --- |
| No tools | The call can return text and nothing more. There is nothing for an injected instruction to trigger |
| One document per call | A document is the text of one record from one source, exactly as it is passed to the model. Text from one record cannot affect how another is read |
| Output is a typed record | The result must validate as a finding that is not yet placed in the envelope ([0022](0022-source-access-cache-and-evidence.md)), marked `extracted`, or it is discarded |
| A quote is required | Each extracted finding carries the exact source text it relies on |
| The quote is checked | Code confirms the quote is one unbroken run of the document, character for character. If it is not, the finding is rejected |
| The quote is long enough | At least 24 characters and three words, so that one common word cannot anchor a finding. The numbers are provisional |
| Raise, never lower | Extraction may add a finding, and the one it adds may have a higher severity than the source's structured fields gave. It cannot remove or change a finding that code mapped |

**Extraction only adds.** It is given no way to edit what code mapped: its output is a list of new findings and nothing else. So "never lower" is a property of the design, not a check that could be skipped.

**Extraction never decides whether a source answered.** Whether a source was reached, and whether it reported findings or nothing, are set by code from the records ([0022](0022-source-access-cache-and-evidence.md)). Otherwise hostile text could turn a required source that failed into one that reported nothing.

**The ratchet bounds the worst case.** With these rules, hostile text can at most cause a finding to be missed in prose, or a false finding to be added. It cannot suppress a structured warning, and it cannot make the verdict more favourable than the structured data allows. A false finding makes the verdict more cautious, which is the safe direction.

**The narrating model never sees raw sources.** It writes the summary from findings: typed records with short quoted spans. Its output is checked before release ([0028](0028-prompts-and-guardrails-as-policy.md)).

**The user's own words are untrusted too.** A typed request or a voice transcript ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)) is parsed into a plan ([0017](0017-plan-model-and-assessment-envelope.md)) by a call with the same limits. Nothing in a request can change policy, prompts or the source list.

**Rendering treats text as text.** Headlines and quotes are shown escaped, never as markup. Links in a briefing go only to the registered address of the source ([0021](0021-source-registry.md)).

**Rejected extractions are counted,** per source, as a metric ([0014](0014-observability-baseline.md)). A source whose text is often rejected needs a person to look at it.

## Consequences

- Prompt injection through a source can make a briefing more cautious or less complete. It cannot make it less cautious.
- Extraction is many small model calls instead of one large one. A smaller model can do them ([0018](0018-assessment-graph.md)).
- A finding that exists only in prose can still be missed, by error or by attack. Policy accounts for this: each profile's thresholds say whether a finding extracted from prose may block ([0030](0030-verdict-thresholds.md)).
- The quote check rejects honest paraphrase. Extraction prompts must ask for verbatim spans.

## Decided against

- **One agent that reads all sources and writes the briefing.** One hostile paragraph could steer the whole result.
- **Filtering fetched text for injection before reading it.** Detection is a help, not a control: it misses what it has not seen. Kept as a signal for the metric above, not as the defence.
- **Trusting tier 1 sources' prose.** Authorities quote the public, embed third-party text and get compromised like anyone else.
- **Letting extraction lower a severity when the prose clearly says a warning has ended.** It is the same door. An ended warning is expressed by the source's own expiry or by its absence from the next fetch.

## Open questions

- Whether a lifted warning that exists only in prose should be shown to the user as a note, without changing the verdict.
- Whether 24 characters and three words is the right least length for a quote, once real extractions can be measured ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

## References

- [0018](0018-assessment-graph.md), [0019](0019-findings-in-cap-vocabulary.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0028](0028-prompts-and-guardrails-as-policy.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
