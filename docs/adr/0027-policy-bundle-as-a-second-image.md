# 0027. Policy bundle: one versioned bundle, shipped as a second image

- Status: Accepted
- Date: 2026-12-10

## Context

OPA needs its policy and data delivered to it ([0026](0026-policy-engine-opa-sidecar.md)). OPA's own way is to poll a bundle from a server, an object store or a registry. Across three clouds that means three ways to authenticate, and a bundle that can change underneath a run in progress.

[0013](0013-delivery-one-image-one-chart-manual-helm.md) already has a way to put the same artefact in all three clouds: build an image once and push it to three registries. Each cluster already pulls from its own registry.

Deploys are by hand, one cloud at a time ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). For a while after any change, the clouds differ. For policy, that means the same plan can get different verdicts in different clouds.

## Decision

**`policy/bundle/` builds one bundle.** It holds everything the decision points read. Schemas, test fixtures and the capabilities file sit beside it in `policy/` and are not part of it.

| Part | Holds |
| --- | --- |
| Rego packages | One per decision point ([0026](0026-policy-engine-opa-sidecar.md)), with `_test.rego` files beside them. Tests are left out of the built bundle |
| Prompts | The system prompt and each role's prompt ([0028](0028-prompts-and-guardrails-as-policy.md)) |
| Profiles | Margins ([0017](0017-plan-model-and-assessment-envelope.md)), source requirements ([0029](0029-source-requirements-policy.md)), thresholds ([0030](0030-verdict-thresholds.md)), emergency plan contents ([0031](0031-emergency-planning-policy.md)), quotas ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) |
| Fixed text | Verdict sentences, emergency instructions and numbers, notices |
| Registry attributes | Source ids, tiers, domains and maximum ages, generated from `sources/` ([0021](0021-source-registry.md)). Until `sources/` exists, the file is written by hand and marked provisional. It holds no coverage: the app reports whether each source covers the envelope ([0029](0029-source-requirements-policy.md)) |

**The bundle ships as an image, `agents-policy`.** `scripts/push-image.sh` builds it once and pushes it to the three registries, as it does the app image. The chart pins it by digest. An init container copies the bundle into a volume the OPA sidecar reads.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Registry | ECR | Artifact Registry | ACR |
| Pulled by | The kubelet, with the node's existing registry access | The same | The same |

**The policy digest names a bundle.** It is the SHA-256 of the bundle's source files: their paths in sorted order and their bytes, with tests left out. It is computed before the build, then written into a data document and into the manifest as the bundle's revision. The same sources always give the same digest.

It is not the image digest. The chart pins the image by its registry digest, and separately names the policy digest it expects. The app reads the policy digest at start and refuses to become ready if it is not the one the chart names. OPA reports the same value: a decision asked with provenance names the loaded bundle's revision. This was checked on OPA 1.23.2 with a bundle loaded from disk. Every decision, every briefing ([0020](0020-briefing-contract.md)) and every run event ([0039](0039-privacy-and-retention.md)) carries it.

**A bundle never changes under a running pod.** OPA does not poll. New policy arrives as a new image digest and a rollout. A run finishes on the policy it started with.

**Drift between clouds is detected.** Each cloud sees the others' policy digest on run events. An alert fires when the three differ for longer than a deploy should take ([0014](0014-observability-baseline.md)).

**Checks in `scripts/check.sh`:**

| Check | Tool |
| --- | --- |
| Compiles under strict mode, using only allowed built-ins and only declared input fields ([0026](0026-policy-engine-opa-sidecar.md)) | `opa check --strict --capabilities --schema` |
| Tests pass, with a coverage floor | `opa test --coverage --threshold` |
| Every cell of every table has a test ([0040](0040-evaluation-scenarios-and-policy-tests.md)) | A completeness test, in Rego |
| Lint | Regal |
| Inputs, outputs and data match their schemas. Data is checked as OPA built it, not as it was typed | `check-jsonschema` |
| The bundle builds, and builds to the same digest twice | `opa build` |

OPA and Regal are pinned in `platform/versions.yaml` with their release checksums ([0026](0026-policy-engine-opa-sidecar.md)). `scripts/check.sh` and CI use exactly those versions.

**This amends [0013](0013-delivery-one-image-one-chart-manual-helm.md):** there is one app image and one policy image. `charts/agents` gains the init container and the sidecar.

## Consequences

- Policy delivery uses nothing new: the same script, registries and pull access as the app.
- A policy change is a release with a digest. "Which policy produced this briefing" always has an exact answer.
- Policy cannot be changed in seconds. A bad threshold is fixed by a rollout, as a bad build is.
- Two images to build and pin. A change to prompts or thresholds does not rebuild the app, and the reverse.
- Hand deploys make drift normal for minutes and possible for days. The alert and the digest on every briefing make it visible.

## Decided against

- **OPA polling a bundle from each cloud's object storage or registry.** Three authentication schemes for OPA itself, and policy that can change mid-run. Revisit if policy must change faster than a rollout.
- **The bundle in a ConfigMap rendered by the chart.** Simple, but limited to one mebibyte, not pinned by digest, and prompts and tables will grow.
- **Policy inside the app image.** One image, but every prompt edit is an app release and the two cannot be told apart in a briefing. Revisit if two images prove a burden.
- **OPA's bundle signing.** The bundle never leaves our registries, and the digest pin already says which bundle runs. Revisit if bundles are ever fetched from outside.

## Open questions

- Who may approve a policy change. The repository cannot enforce review ([0040](0040-evaluation-scenarios-and-policy-tests.md)).
- Whether prompts need their own version within the bundle, for comparing evaluation runs.

## References

- Open Policy Agent documentation: bundles, `opa build`, `opa test`; Regal
- [0013](0013-delivery-one-image-one-chart-manual-helm.md), [0014](0014-observability-baseline.md), [0021](0021-source-registry.md), [0026](0026-policy-engine-opa-sidecar.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
