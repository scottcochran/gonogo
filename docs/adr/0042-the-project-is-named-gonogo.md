# 0042. The project is named gonogo

- Status: Accepted
- Date: 2026-12-11

## Context

The repository was named `langchain-cloud`. The name had two faults.

- **It contained "LangChain", a mark of LangChain, Inc.** The project uses that company's open-source libraries and has no other tie to it. The name could be read as one of its products ([0041](0041-licence-apache-2-and-cc-by-4.md) left this open).
- **It was generic.** It said what the project is built with and where it runs. It did not say what the project does.

What the project does is help with one call: whether to go ahead with a plan ([0016](0016-the-application-plan-risk-briefings.md)). The comparison with other tools in [docs/](../gonogo%20against%20other%20go%20no-go%20planning%20solutions.md) already describes it in those words.

The name was not only a title. It was written into the things below, in three spellings.

| Where | Spelt |
| --- | --- |
| The prefix of every cloud resource, and the `project` tag or label ([0002](0002-follow-the-multi-cloud-structure.md)) | `langchain-cloud` |
| Schema identifiers ([0017](0017-plan-model-and-assessment-envelope.md), [0019](0019-findings-in-cap-vocabulary.md), [0020](0020-briefing-contract.md)) | `urn:langchain-cloud:schema:<name>:v<N>` |
| The root of the policy bundle, and so every package and decision path ([0026](0026-policy-engine-opa-sidecar.md), [0027](0027-policy-bundle-as-a-second-image.md)) | `langchain_cloud` |
| The source of an event ([0008](0008-event-envelope-cloudevents-json.md)), secret names ([0012](0012-identity-and-secrets.md)), node pool labels, cluster contexts | `langchain-cloud` |
| The title on each diagram | `LANGCHAIN-CLOUD` |
| The GitHub repository | `<owner>/langchain-cloud` |

On 2026-12-11 a change of name cost only text. Nothing was deployed. No briefing had been stored, so no document named a schema. No bundle had been served, so no digest was on record anywhere. No source had been sent the project's name. Each later phase takes one of those away.

## Decision

**The project is named `gonogo`.** One word, lower case, no hyphen: go or no-go.

| Where | Before | Now |
| --- | --- | --- |
| Resource prefix, `project` tag or label | `langchain-cloud` | `gonogo` |
| Schema identifiers | `urn:langchain-cloud:schema:<name>:v<N>` | `urn:gonogo:schema:<name>:v<N>` |
| Policy bundle root and decision paths | `langchain_cloud`, `data.langchain_cloud.verdict.decision` | `gonogo`, `data.gonogo.verdict.decision` |
| Event source, secret names, node pool label, cluster contexts | `langchain-cloud/aws/worker`, `langchain-cloud/pool` | `gonogo/aws/worker`, `gonogo/pool` |
| Diagram titles | `LANGCHAIN-CLOUD` | `GONOGO` |
| GitHub repository | `<owner>/langchain-cloud` | `<owner>/gonogo` |

**One spelling.** The old name had two: policy wrote it with an underscore, where a hyphen is awkward. A name with no hyphen is the same everywhere.

**What keeps its name.**

- The Python package and the image, `agents` ([0009](0009-langgraph-app-shape.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md)).
- Kafka topics and consumer groups, which never carried the project's name ([0005](0005-topic-classes-local-and-shared.md), [0006](0006-three-way-active-active-mm2-mesh.md)).
- The sibling project, `../multi-cloud`.
- LangGraph and LangChain, wherever the libraries themselves are meant. `NOTICE` still says the project is not affiliated with their owner.

**The old name is replaced everywhere, in Accepted ADRs too.** [0001](0001-record-architecture-decisions.md) says an Accepted ADR is not rewritten. This is one exception, made by the project owner on 2026-12-11, for three reasons.

- A name is not a decision. No ADR decides anything different because of it.
- An ADR that tells a reader to prefix resources with a name nothing uses is a wrong instruction.
- The record would otherwise carry the mark for good.

Only the three spellings were replaced, and nothing else in those ADRs. The old name remains in this ADR, in [0041](0041-licence-apache-2-and-cc-by-4.md) where it explains itself, and where a document lists what is left in the clouds.

This changes the prefix in the Naming row of [0002](0002-follow-the-multi-cloud-structure.md), which now reads `gonogo`. The rest of 0002 stands. It closes the open question about the name in 0041.

## Consequences

- **The policy digest changes.** The bundle's root is in every package and every path. No rule, table or test changed, and the same tests pass in the same number.

  | | Digest |
  | --- | --- |
  | Before | `sha256:a3b1ac6d76df3fb500d9f427aef669fecdefc4e6567bf5d6bc8b7a136623b9fd` |
  | After | `sha256:5d85240bc0b646ac4b5a93056d33ba1abcb46b95b613f6c6531a85c35f0163be` |

- **Schema identifiers change within version 1.** No document is stored, so none is left naming an identifier that no longer exists. The rule that a breaking change needs a new version binds from the first briefing the app stores ([0020](0020-briefing-contract.md)).
- **Every resource name is shorter.** The prefix is 6 characters, not 15, so a name that fitted a cloud's limit still fits. Azure's shortened prefix for names with no hyphens is now the whole name.
- **Some things are left in the clouds under the old name.** They were kept through the teardown of phase 1 ([bootstrap](../../bootstrap/README.md)). Nothing here renames them; a person removes them.

  | | AWS | GCP | Azure |
  | --- | --- | --- | --- |
  | Left | Budget `langchain-cloud-monthly` | Budget `langchain-cloud-monthly`; Workload Identity pool `langchain-cloud-github` | Budget `langchain-cloud-monthly`; resource group `langchain-cloud-sandbox`, if it was not deleted |
  | What takes its place | `scripts/set-budget.sh aws <usd>` creates `gonogo-monthly` | The same script; the next apply creates the pool `gonogo-github`, with nothing to import | The same script; `az group create -n gonogo-sandbox` |

  An old budget filters on the old label or the old resource groups, so it counts nothing the renamed project creates.
- **The GitHub repository is renamed by hand.** GitHub redirects the old address. The CI identities trust the repository's immutable ids, not its name, so a rename does not break them; none exists now.
- **Files outside the repository keep the old name until someone changes them:** the local directory, `.env` and each `backend.hcl`.
- **The name says what the briefing is for, not who decides.** The person decides. The app gives a verdict set by policy, the default is "insufficient information", and the briefing says it is an aid ([0016](0016-the-application-plan-risk-briefings.md), [0030](0030-verdict-thresholds.md)).
- **"Go/no-go" is a common phrase, and others use it:** a task in psychology, the checklist before a prescribed fire, a charting product in finance. It is no one company's name in this field, as far as a web search on 2026-12-11 showed. No trademark register was searched.

## Decided against

- **Keeping `langchain-cloud`.** Harmless while the repository is private. Public, it trades on another company's mark and says nothing of what the project does.
- **`gonogo-agent`.** The design's firmest rule is that a model never decides; policy does ([0026](0026-policy-engine-opa-sidecar.md), [0028](0028-prompts-and-guardrails-as-policy.md)). The name would point at the part with no authority. The image and the package are already `agents`.
- **`gonogo-briefing`.** It names what comes out and claims a little less. It is as long as the old name, and a second word brings back the hyphen and the second spelling.
- **`go-no-go`.** Easier to read. Two hyphens in every resource name, and a second spelling for policy.
- **Leaving the old name in Accepted ADRs,** with a note to read it as the new one. It keeps 0001's rule whole. It leaves wrong instructions in the record, and the mark with them.

## Open questions

- A search of the trademark registers for "gonogo" before the repository is made public, with the licence ([0041](0041-licence-apache-2-and-cc-by-4.md)).
- How the name is written for a person: `gonogo`, GoNoGo or Go/No-Go. Decide with the web app ([0032](0032-web-app-served-by-the-api.md)).

## References

- [0001](0001-record-architecture-decisions.md), [0002](0002-follow-the-multi-cloud-structure.md), [0016](0016-the-application-plan-risk-briefings.md), [0027](0027-policy-bundle-as-a-second-image.md), [0041](0041-licence-apache-2-and-cc-by-4.md)
- [The comparison with other go/no-go planning tools](../gonogo%20against%20other%20go%20no-go%20planning%20solutions.md)
