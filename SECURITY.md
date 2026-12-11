# Security policy

## What this repository is

gonogo is a planning aid. It takes a plan, checks government and NGO sources for the place and the way in and out, and returns a briefing with a verdict set by policy ([0016](docs/adr/0016-the-application-plan-risk-briefings.md)).

It is being built. Nothing is deployed, nothing is released, and there is no public service. The infrastructure is applied by hand and torn down after each check. The policy and the application are built and tested offline ([PLAN.md](PLAN.md)).

## What we most want to hear about

A briefing tells someone whether to go ahead. A wrong answer is a safety problem as well as a defect, so these are treated as security reports:

- A plan that policy would let through with `proceed`, or a briefing that drops a finding, when the sources say otherwise. That includes a policy table, a decision or a test that allows it ([docs/policy.md](docs/policy.md)).
- Text fetched from a source that can change a verdict, reach a tool, or get past the quote check ([0023](docs/adr/0023-fetched-text-is-untrusted-data.md)).
- A way to make the app ask a host that a source's file does not list, or send a source more than its request ([0021](docs/adr/0021-source-registry.md), [0022](docs/adr/0022-source-access-cache-and-evidence.md)).
- A path by which a secret, key or credential reaches OpenTofu state, Helm values, a recording or a log ([0012](docs/adr/0012-identity-and-secrets.md)).
- Configuration that would expose a cluster, a Kafka listener or a bucket more widely than the decision records say ([0007](docs/adr/0007-cross-cloud-connectivity.md)).
- Anything in this repository or its history that should not be public, such as a credential or personal data in a recording.

## How to report

Report it in private, through GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability**. Only you and the maintainer can see the thread.

Please do not report it in public first. Include:

- The file and the commit you read.
- What you expected, and what happens.
- A plan, a request or a source response that shows it, if you have one.

## What to expect

This is a project with one maintainer. These are the times that can be kept:

- An acknowledgement within 5 business days.
- An assessment within 15 business days of that: agreed, not agreed, or more needed.
- A confirmed problem is fixed through a pull request. Where the fix changes a decision, a new decision record says so. You are credited unless you ask not to be.
- If it is not agreed, you get the reason in writing. You may publish once the assessment is given.

## Scope

In scope: everything on the default branch.

Out of scope:

- The sources' own services and data. Report a problem in one to its owner. Each source's file in `sources/` links to its owner's page.
- Third-party software such as OpenTofu, Strimzi, Kafka, OPA, LangGraph and the Python packages. Report it upstream. How this repository uses one of them is in scope.
- Older commits. There are no releases, so only the default branch is supported.
