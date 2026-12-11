# 0045. A local run may ask the live sources

- Status: Accepted
- Date: 2026-12-11

## Context

[0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md) builds the graph and the web app on one machine before any cloud is applied again. Its table of stand-ins says that, locally, sources answer from recordings and from fixtures written by hand, and that a source with neither is `unreachable`.

A recording answers only the request it was made from: the same address and every parameter ([app/README.md](../../app/README.md)). The tests are written to those requests. A person who runs the app on a plan of their own sends other requests, and every source would then be `unreachable`. Every run would end `insufficient-information` for that reason alone, and the graph and the web app could not be judged on anything but the recorded plans.

The client already keeps the good-client rules for a live request: an identifying header with a contact address, listed hosts only, a limit per host, bounded retries, a time limit, a size limit and a circuit breaker ([0022](0022-source-access-cache-and-evidence.md)). The recorder uses it. The contact address is `SOURCES_CONTACT`, held in `.env`, which is never committed.

## Decision

**A local run asks the live sources when two settings are both present.** `SOURCES_LIVE=1`, and `SOURCES_CONTACT` with a contact address. Otherwise it answers from recordings and fixtures, as [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md) says.

| | Tests | A local run, by default | A local run with `SOURCES_LIVE=1` |
| --- | --- | --- | --- |
| Sources answer from | Recordings and fixtures | Recordings and fixtures | The sources themselves, through the same client |
| A connection to a source | Refused, and the test fails | Refused | Allowed, to the listed hosts only |
| Cache and evidence | In memory | In memory | In memory, or a directory outside the repository |

**Without a contact address, live asking is refused at start.** The app does not ask a source without saying who it is.

**No test sets the switch.** The fixture that refuses connections stays on for every test, and `scripts/check.sh` never sets `SOURCES_LIVE`. A test that needs a source still needs a recording.

**What a live run fetches is never committed.** Evidence and cache from a live run stay outside the repository. A response becomes a recording only through the recorder, which refuses a source whose licence does not allow it to be passed on.

**Other parts of a local run.**

| Part | Locally |
| --- | --- |
| Thread ids | `local-<uuid7>`, in the form of [0010](0010-agent-state-per-cloud-checkpointer.md) with `local` for the cloud |
| Counts for admission | Kept in memory by the api, per session and per network address, and lost when it stops ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) |
| Tokens spent | Read from the usage the model's answer reports, per run and per day |

This narrows [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md) in one row only: sources. Its other stand-ins stand.

## Consequences

- A person can run the app on any plan in the sources' coverage and see what the sources say now.
- A live run spends the sources' capacity. The limiter and the circuit breaker hold it to the same manners as a run in a cloud.
- A live run's verdict can differ from one hour to the next. A test never relies on one.
- The briefing from a live run is not reproducible from the repository. Its evidence is, while it is kept.

## Decided against

- **Recordings only, as 0044 says.** Local runs would be useful only on the recorded plans.
- **Live by default.** A run would reach the network without anyone choosing it, and a missing contact address would be found late.
- **Recording each live response automatically.** Recordings are committed deliberately, one source at a time, and only where the licence allows.

## Open questions

None.

## References

- [0022](0022-source-access-cache-and-evidence.md): the client, the cache and the evidence.
- [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md): the stand-ins of a local run.
- [app/README.md](../../app/README.md): recordings and the rule that no test opens a connection.
