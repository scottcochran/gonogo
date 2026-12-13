# 0033. Public entry in each cloud; the client picks a cloud

- Status: Proposed
- Date: 2026-12-10

## Context

The web app must span all three clouds. The platform's rules for that are already set:

- "There is no global load balancer and no cross-cloud routing of requests. Each cloud's api is reached at its own address." ([0009](0009-langgraph-app-shape.md))
- A thread lives in one cloud, named in its id, and only that cloud can continue it ([0010](0010-agent-state-per-cloud-checkpointer.md)).
- 0009 put the api "behind a Service and an internal load balancer or ingress". Nothing public was decided for the app.

One address that fails over between clouds would need something in front of all three. Route 53 failover and latency routing are not available to this AWS project. A front door in any one cloud makes that cloud the single point the other two depend on.

The sandbox is torn down between sessions. Public addresses change on rebuild, and a certificate authority limits how often the same certificate can be issued.

## Decision

**Each cloud serves the whole app at its own name.** `aws.<domain>`, `gcp.<domain>` and `azure.<domain>`, each a complete copy: web app, api, speech, maps.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Load balancer ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)) | NLB, by the AWS Load Balancer Controller | Passthrough Network Load Balancer | Standard Load Balancer |
| Address | Elastic IPs | A reserved regional address | A static public IP |
| Created by | `modules/aws` | `modules/gcp` | `modules/azure` |

**One gateway, the same in every cluster.** A Gateway API controller runs behind the load balancer, installed from its upstream chart and pinned in `platform/versions.yaml` ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). It ends TLS, routes to the api, and applies a coarse rate limit per address. Envoy Gateway is the candidate.

**TLS by cert-manager.** Certificates come from a public authority. After issue, the certificate and key are saved to the cloud's secret store and restored after a rebuild ([0012](0012-identity-and-secrets.md)), so teardown does not use up the authority's limit on duplicate certificates.

**The web app is the load balancer.**

| Situation | What the client does |
| --- | --- |
| First load | Uses the cloud that served it. In the background it checks the health of the other two |
| Starting a run | Uses its current cloud. If that cloud refuses or does not answer, it offers the next healthy one |
| Following a run | Reads the cloud from the thread id's prefix and goes straight there |
| The run's home cloud is down | Says so plainly. The run cannot be continued elsewhere ([0010](0010-agent-state-per-cloud-checkpointer.md)). The user can start a new one in another cloud |
| A saved briefing | Opens from the device, with no cloud at all ([0032](0032-web-app-served-by-the-api.md)) |

The three addresses are built into the app. Each cloud's api allows requests from the other two origins.

**On one machine** ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)) only the client's part is built: the app's list of clouds has one entry, `local`; it follows a run by its thread's prefix; and it says plainly when the home cloud cannot be reached. The gateway, the certificates and the three names wait for the cloud test, and this record stays Proposed until then.

**This amends [0009](0009-langgraph-app-shape.md):** the api is public, behind the gateway. "No global load balancer" and "no cross-cloud routing of requests" stand.

## Consequences

- No fourth service in front of the three clouds, and no cloud depends on another to be reached.
- A user who has loaded the app once keeps a working copy, and it can reach any cloud that is up.
- A first visit needs one of three names. If that cloud is down, a new user sees nothing. This is the cost of having no front door.
- Runs do not fail over. Losing a cloud loses its runs in progress; the web app can only say so.
- Three public endpoints to secure and three certificates to keep.
- Reserved addresses cost a little each month while they exist, even when the cluster is torn down.

## Decided against

- **A global front door** (a third-party network, Azure Front Door or a Google global load balancer). One name and real failover, but a dependency all three share, and it changes 0009. Revisit if the project leaves the sandbox and a first visit must always work.
- **DNS failover or latency routing.** Not available to this AWS project, and DNS hosted in one cloud is again one cloud in front of the others.
- **Each cloud's own ingress product.** Three sets of behaviour and annotations for the same routes.
- **ingress-nginx.** Its project has announced retirement; not a base for new work.
- **Proxying a request to a thread's home cloud.** The cross-cloud request routing 0009 rules out.
- **A cloud web application firewall in front of each.** Three products with different rules. The gateway's rate limit and the policy quotas ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) are the same everywhere. Revisit if abuse outgrows them.

## Open questions

- The domain name, and where its DNS is hosted.
- A neutral first address: one name with three plain address records and no health checks, relying on browsers to try the next. Whether that works well enough to be worth a shared certificate.
- Whether the client should prefer a cloud where the required sources are currently healthy ([0022](0022-source-access-cache-and-evidence.md)).
- The certificate challenge type, which depends on where DNS is hosted.

## References

- Kubernetes Gateway API; cert-manager documentation
- [0003](0003-run-on-managed-kubernetes-in-each-cloud.md), [0009](0009-langgraph-app-shape.md), [0010](0010-agent-state-per-cloud-checkpointer.md), [0012](0012-identity-and-secrets.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md), [0032](0032-web-app-served-by-the-api.md)
