# sources

One file per source, validated against [`../schema/source.schema.json`](../schema/README.md). This is the registry: the one list of sources that policy, the adapters, the briefing and the tests refer to ([0021](../docs/adr/0021-source-registry.md)).

```yaml
# yaml-language-server: $schema=../schema/source.schema.json
# Watches, warnings and advisories for the United States, issued by the
# National Weather Service's forecast offices.
id: us-nws-alerts
name: National Weather Service alerts
link: https://www.weather.gov/alerts
owner:
  name: National Weather Service
  type: government
tier: 1
domains: [weather]
facilities: []
max_age_hours: 1
link_only: false
```

| Field | Holds |
| --- | --- |
| `id` | Stable and lower case. The file is named `<id>.yaml` |
| `name`, `link` | The name and the page shown wherever the source is listed. The link is for a person to read, not the address an adapter calls |
| `owner` | Who runs it, and the owner's type: `government`, `intergovernmental`, `ngo` or `commercial` |
| `tier` | Authority, 1 to 4. It says who has standing over the area or hazard, not how good the data is |
| `domains` | The assessment domains it serves. Empty for a source that only lists facilities |
| `facilities` | The kinds of facility it lists, for the emergency plan: `hospital`, `shelter`, `station` |
| `max_age_hours` | How old a result may be and still count |
| `link_only` | True for a source that is listed for the user to check by hand and is never asked |

## What is here now

**22 sources, with the ids and values the policy tables were first written against.** They are first drafts.

**No licence has been read yet.** No source here may be asked until its terms are read and recorded in its file ([0021](../docs/adr/0021-source-registry.md)). That reading comes next, with each source's coverage, and it will change ids, tiers and maximum ages, and make some sources link-only. Nothing fetches anything yet.

| Field to come | With |
| --- | --- |
| `licence`, `coverage` | The licence readings |
| `access`, `limits`, `mapping` | The adapter that reads the source ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)) |

## Policy's copy is generated

Policy reads five attributes of each source: the tier, the domains, the facilities, the maximum age and whether it is link-only ([0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)). They are written to [`policy/bundle/langchain_cloud/registry/data.yaml`](../policy/bundle/langchain_cloud/registry/data.yaml) by [`scripts/build-registry.py`](../scripts/build-registry.py). That file is never edited by hand.

```sh
uv run --locked --script scripts/build-registry.py --write   # after changing a source
uv run --locked --script scripts/build-registry.py --check   # what scripts/check.sh runs
```

The generated file is part of the policy digest. A change to a tier or a maximum age here is a change to policy, and is reviewed as one.

## Adding or changing a source

1. Write or edit `sources/<id>.yaml`. Open it with a comment that says what the source is.
2. Run `scripts/build-registry.py --write`.
3. If the id, the tier, a domain, a facility, the maximum age or `link_only` changed, the policy tests will say what else must change: the second copy of the registry in `registry_test.rego`, and the requirement tables that name the source ([policy/](../policy/README.md)).
4. Run `scripts/check.sh`.

A source that no requirement table names fails a policy test, unless it is link-only or only lists facilities. A source cannot be half added.

Governed by [0021](../docs/adr/0021-source-registry.md) and [0022](../docs/adr/0022-source-access-cache-and-evidence.md). Pattern: [`../topics/`](../topics/README.md).
