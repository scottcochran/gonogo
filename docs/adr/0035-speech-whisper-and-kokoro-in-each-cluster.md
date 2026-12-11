# 0035. Speech: Whisper and Kokoro, self-hosted in each cluster

- Status: Proposed. Deferred by [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md): built in phase 13, after every other phase
- Date: 2026-12-10

## Context

The web app ([0032](0032-web-app-served-by-the-api.md)) must accept spoken requests and read briefings aloud.

The clouds' own speech services are not equally available. AWS is on the Free plan, which includes Polly for speech output but not Transcribe for recognition. A browser can recognise speech itself, but Firefox cannot, and Chrome sends the audio to Google.

A spoken request is a recording of a person's voice describing where they will be ([0039](0039-privacy-and-retention.md)). A misheard place name sends the whole assessment to the wrong place.

Open models can do both jobs on a processor, with no graphics card:

- **faster-whisper** (MIT) for recognition. Its published benchmark transcribes 13 minutes of audio in under two minutes with the `small` model on eight threads, using about 1.5 GB of memory.
- **Kokoro** (Apache-2.0) for speech output.
- Piper, the other common choice for output, was archived. Its successor is licensed GPL-3.0 and is looking for maintainers, and each voice has its own licence, some non-commercial.

The `apps` pool is two nodes of 2 vCPU and 8 GiB ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)), already holding the api, workers, MirrorMaker 2 and Postgres. Speech does not fit there.

## Decision

**Speech runs in every cluster, from the same open models.** Recognition is faster-whisper. Output is Kokoro. Nothing leaves the cluster.

**One `speech` Deployment** offers two HTTP endpoints in the OpenAI audio shape: one for transcription, one for speech. It runs an upstream image pinned by digest in `platform/versions.yaml` ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). Only the api can reach it.

**A fourth node pool, `services`.** This extends the pool list in [0003](0003-run-on-managed-kubernetes-in-each-cloud.md).

| Pool | Runs | Taint |
| --- | --- | --- |
| `services` | Self-hosted supporting services: speech, and the router ([0024](0024-geocoding-and-routes-on-open-data.md)) | `dedicated=services:NoSchedule` |

It starts at one node of about 4 vCPU and 16 GiB and is set by hand to zero or one, as the `kafka` pool is in the sandbox. When it is at zero, the web app hides the microphone and says why.

**Speaking a request.**

| Step | Rule |
| --- | --- |
| Record | Push to talk: one clip per press, capped in length by policy ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). No open microphone |
| Transcribe | The api checks the quota and passes the clip to the speech service |
| Confirm | The transcript is shown as editable text. Nothing is assessed until the user confirms it |
| Treat as input | The confirmed text is untrusted like any typed request ([0023](0023-fetched-text-is-untrusted-data.md)) |

**Reading a briefing aloud.**

- The spoken text is rendered from the briefing by template ([0020](0020-briefing-contract.md)): the verdict sentence and conditions first, word for word, then the summary, then the emergency plan.
- Everything spoken is also on screen as text. Speech is never the only way to receive a briefing ([0038](0038-accessible-themed-responsive-interface.md)).
- A saved briefing opened offline is read by the browser's built-in voice, because the cluster cannot be reached.

**Audio is never kept.** Clips and generated speech exist in memory for the request. They are not written to disk, logged, traced or put on Kafka ([0039](0039-privacy-and-retention.md)).

**English first.** Other languages follow the models' support and the fixed text's translation ([0028](0028-prompts-and-guardrails-as-policy.md)).

## Consequences

- Speech is identical in all three clouds and depends on no cloud's plan or product.
- A voice recording never leaves the cluster that received it.
- The `services` node is a real cost: on the order of $140 a month per cloud if left running, several times the current budget. It is scaled to zero between sessions like the rest, and [docs/cost-estimate.md](../cost-estimate.md) must be updated before the first apply.
- Recognition on a processor is slower than a cloud service. A clip takes seconds, not a stream of words as they are spoken.
- Speech is expensive to serve to the public. Its own quota and stop switch are in [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md).
- Model files are large and have to reach each cluster somehow.

## Decided against

- **Each cloud's speech service** (Transcribe and Polly, Google Speech, Azure Speech). Recognition is not available to this AWS project, the three differ, and audio would leave the cluster. Revisit if AWS moves to the Paid plan and quality on a processor proves too poor.
- **The browser's own recognition.** No support in Firefox, and Chrome sends audio to a third party the user did not choose.
- **Piper for output.** See Context. Revisit for a language Kokoro lacks, using only voices whose whole licence chain is permissive.
- **An open microphone with continuous recognition.** It holds a processor per listener and records more than the user meant to say.
- **Running speech on the `apps` pool.** It would starve the api and Postgres under load.

## Open questions

- **The server image.** The candidate, speaches (MIT), offers both endpoints with these models, but has one maintainer and no stable release in a year, and it bundles the GPL Piper library. Confirm it in phase 13. The fallbacks are another upstream server, or a thin server of our own around the two libraries, which would be a third image.
- **Model size and speed.** No published figure exists for 4 vCPU. Measure `base` and `small` before choosing, with real place names.
- **Where model files come from:** baked into the image, or kept in each cloud's object storage. Downloading from a public hub at start is a dependency to avoid.
- How place names, the words that matter most, can be checked against the gazetteer ([0024](0024-geocoding-and-routes-on-open-data.md)) to catch mishearing.

## References

- faster-whisper README (benchmarks); Kokoro-82M model card; speaches documentation
- AWS documentation: supported services for the new sign-up experience
- [0003](0003-run-on-managed-kubernetes-in-each-cloud.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md), [0020](0020-briefing-contract.md), [0032](0032-web-app-served-by-the-api.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md), [0039](0039-privacy-and-retention.md)
