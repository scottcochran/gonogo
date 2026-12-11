package langchain_cloud.sources.sufficiency_test

import data.langchain_cloud.profiles_test
import data.langchain_cloud.registry_test
import data.langchain_cloud.sources.plan
import data.langchain_cloud.sources.sufficiency

now := "2026-07-01T12:00:00Z"

# A start inside every domain's horizon (the shortest is 72 hours), and one
# beyond every horizon (the longest is 720 hours).
starts := {"near": "2026-07-02T12:00:00Z", "far": "2026-09-01T12:00:00Z"}

domains := [
	"advisories",
	"weather",
	"hazards",
	"access-and-traffic",
	"health",
	"security",
	"seasonal-and-historical",
]

grid contains [profile, band] if {
	some profile in ["travel", "camping", "event", "mission", "emergency-response"]
	some band in ["near", "far"]
}

not_judged := {
	"sufficient": false,
	"rules": ["sources.sufficiency.default"],
	"domains": [],
	"sources": [],
	"relied_on": [],
}

# ---- Building an input -------------------------------------------------------------
#
# The sources come from the registry typed out in registry_test.rego, and the
# rows from the tables typed out in profiles_test.rego: never from the data.

# A source that can be asked about a domain: it serves one, and it is not
# link-only. Lists of facilities serve none; the emergency plan reads those.
askable contains id if {
	some id, entry in registry_test.expected_registry
	count(entry[1]) > 0
	entry[4] == false
}

# Every source that can be asked, asked just now, saying there is nothing for
# the area.
all_nothing := [entry |
	some id in askable
	entry := {"id": id, "covered": true, "reached": true, "fetched": now, "reported": "nothing"}
]

# A source that was asked just now and reported findings.
report(id) := {"id": id, "covered": true, "reached": true, "fetched": now, "reported": "findings"}

fetched(id, when) := {"id": id, "covered": true, "reached": true, "fetched": when, "reported": "findings"}

# Every source that can be asked answers, but for those in "replaced", which
# gives the reports to send instead: none, one or several.
reports(replaced) := [entry |
	some id in askable
	some entry in reports_for(replaced, id)
]

reports_for(replaced, id) := replaced[id]

reports_for(replaced, id) := [report(id)] if not replaced[id]

without(ids) := reports({id: [] | some id in ids})

asked(profile, band, sources) := {
	"now": now,
	"profile": profile,
	"envelope": {"window": {"start": starts[band]}},
	"sources": sources,
}

line(decision, domain) := entry if {
	some entry in decision.domains
	entry.domain == domain
}

status_of(decision, id) := entry.status if {
	some entry in decision.sources
	entry.id == id
}

# Every row of the tests' tables, and where it sits.
rows contains [profile, band, domain, row] if {
	some profile, by_domain in profiles_test.expected_requirements
	some domain, by_band in by_domain
	some band, list in by_band
	some row in list
}

required contains [profile, band, domain, source] if {
	some [profile, band, domain, row] in rows
	row[0] == "required"
	some source in row[1]
}

groups contains [profile, band, domain, row[1]] if {
	some [profile, band, domain, row] in rows
	row[0] == "one-of"
}

expected contains [profile, band, domain, source] if {
	some [profile, band, domain, row] in rows
	row[0] == "expected"
	some source in row[1]
}

optional contains [profile, band, domain, source] if {
	some [profile, band, domain, row] in rows
	row[0] == "optional"
	some source in row[1]
}

# The cases above are picked out by a filter, and a filter that matches
# nothing makes a test with no cases, which passes. So the counts are stated.
test_the_cases_are_as_many_as_the_tables_hold if {
	count(askable) == 19
	count(grid) == 10
	count(required) == 50
	count(groups) == 2
	count(expected) == 115
	count(optional) == 18
}

# ---- Golden cases ------------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.sources.sufficiency) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.sources.sufficiency
	decision := sufficiency.decision with input as fixture.input
	decision == fixture.decision
}

# ---- Not judged --------------------------------------------------------------------

test_an_input_that_cannot_be_judged_is_not_sufficient[note] if {
	some note, given in {
		"nothing": {},
		"no profile": {"now": now, "envelope": {"window": {"start": starts.near}}, "sources": reports({})},
		"a profile the table does not have": asked("holiday", "near", reports({})),
		"no time": {"profile": "travel", "envelope": {"window": {"start": starts.near}}, "sources": reports({})},
		"a time with no zone": {
			"now": "2026-07-01T12:00:00",
			"profile": "travel",
			"envelope": {"window": {"start": starts.near}},
			"sources": reports({}),
		},
		"no window": {"now": now, "profile": "travel", "envelope": {}, "sources": reports({})},
	}
	decision := sufficiency.decision with input as given
	decision == not_judged
}

test_with_no_domains_nothing_is_sufficient if {
	decision := sufficiency.decision with input as asked("travel", "near", reports({}))
		with data.langchain_cloud.vocabulary.domains as []
	decision == not_judged
}

# ---- Every source answers ----------------------------------------------------------

test_when_every_source_answers_every_domain_has_enough[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	decision := sufficiency.decision with input as asked(profile, band, reports({}))
	decision.sufficient == true
	decision.rules == ["sources.sufficiency.every-domain"]
	decision.domains == [entry |
		some domain in domains
		entry := {"domain": domain, "lead_time": band, "sufficient": true, "failed": [], "absent": []}
	]
}

# "Nothing for this area" is an answer (ADR 0029).
test_when_every_source_reports_nothing_every_domain_has_enough[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	decision := sufficiency.decision with input as asked(profile, band, all_nothing)
	decision.sufficient == true
	decision.rules == ["sources.sufficiency.every-domain"]
	statuses := {entry.status | some entry in decision.sources}
	statuses == {"empty", "link-only"}
}

# Silence is not a clean result. Every profile, at every lead time, has a row
# that must be met, so a run in which nothing answered never has enough.
test_when_no_source_is_reported_nothing_has_enough[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	decision := sufficiency.decision with input as asked(profile, band, [])
	decision.sufficient == false
	decision.rules == ["sources.sufficiency.short"]
	decision.relied_on == []
	statuses := {entry.status | some entry in decision.sources}
	statuses == {"unreachable", "link-only"}
}

test_a_list_of_sources_that_is_missing_or_not_a_list_reports_nothing[note] if {
	some note, given in {
		"missing": {"now": now, "profile": "travel", "envelope": {"window": {"start": starts.near}}},
		"a word": asked("travel", "near", "all of them"),
		"null": asked("travel", "near", null),
	}
	decision := sufficiency.decision with input as given
	decision.sufficient == false
	decision.rules == ["sources.sufficiency.short"]
	decision.relied_on == []
}

# ---- Each kind of row, over every row of the tables ---------------------------------

test_without_a_required_source_its_domain_fails[note] if {
	some [profile, band, domain, source] in required
	note := sprintf("%s/%s/%s/%s", [profile, band, domain, source])
	decision := sufficiency.decision with input as asked(profile, band, without({source}))
	decision.sufficient == false
	decision.rules == ["sources.sufficiency.short"]
	entry := line(decision, domain)
	entry.sufficient == false
	{"requirement": "required", "sources": [source]} in entry.failed
	status_of(decision, source) == "unreachable"
	not source in decision.relied_on
}

test_without_every_source_of_a_group_its_domain_fails[note] if {
	some [profile, band, domain, group] in groups
	note := sprintf("%s/%s/%s", [profile, band, domain])
	decision := sufficiency.decision with input as asked(profile, band, without({source | some source in group}))
	decision.sufficient == false
	decision.rules == ["sources.sufficiency.short"]
	entry := line(decision, domain)
	entry.sufficient == false
	entry.failed == [{"requirement": "one-of", "sources": group}]
}

test_one_source_of_a_group_is_enough[note] if {
	some [profile, band, domain, group] in groups
	some source in group
	note := sprintf("%s/%s/%s/%s", [profile, band, domain, source])
	others := {other | some other in group} - {source}
	count(others) > 0
	decision := sufficiency.decision with input as asked(profile, band, without(others))
	decision.sufficient == true
	entry := line(decision, domain)
	entry == {"domain": domain, "lead_time": band, "sufficient": true, "failed": [], "absent": []}
	source in decision.relied_on
	every other in others {
		not other in decision.relied_on
	}
}

# An expected source that did not answer is shown, and fails nothing.
test_without_an_expected_source_its_domain_still_has_enough[note] if {
	some [profile, band, domain, source] in expected
	note := sprintf("%s/%s/%s/%s", [profile, band, domain, source])
	decision := sufficiency.decision with input as asked(profile, band, without({source}))
	entry := line(decision, domain)
	entry == {"domain": domain, "lead_time": band, "sufficient": true, "failed": [], "absent": [source]}
}

test_without_an_optional_source_nothing_is_said[note] if {
	some [profile, band, domain, source] in optional
	note := sprintf("%s/%s/%s/%s", [profile, band, domain, source])
	decision := sufficiency.decision with input as asked(profile, band, without({source}))
	entry := line(decision, domain)
	entry == {"domain": domain, "lead_time": band, "sufficient": true, "failed": [], "absent": []}
}

# ---- What was relied on -------------------------------------------------------------

# The sources of travel's required rows, near departure. It has no one-of
# row then.
test_the_sources_relied_on_are_those_of_the_rows_that_must_be_met if {
	decision := sufficiency.decision with input as asked("travel", "near", reports({}))
	decision.relied_on == [
		"us-cdc-health-alerts",
		"us-dhs-ntas",
		"us-nifc-wildfires",
		"us-nws-alerts",
		"us-nws-forecast",
		"us-usgs-earthquakes",
	]
}

# The two decision points read the same rows: what is relied on is what the
# source plan asked for under a row that must be met.
test_what_is_relied_on_is_what_the_plan_asked_for[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	given := asked(profile, band, reports({}))
	judged := sufficiency.decision with input as given
	planned := plan.decision with input as {"now": given.now, "profile": given.profile, "envelope": given.envelope}
	must := {entry.source | some entry in planned.ask; entry.requirement in {"required", "one-of"}}
	count(must) > 0
	{id | some id in judged.relied_on} == must
}

# ---- The status of a source ---------------------------------------------------------

# us-nws-alerts is required for travel near departure, and may be an hour
# old. Each case replaces its report; every other source answers.
alerts_cases := {
	"findings, just now": [[report("us-nws-alerts")], "answered", true],
	"nothing for the area": [
		[{"id": "us-nws-alerts", "covered": true, "reached": true, "fetched": now, "reported": "nothing"}],
		"empty", true,
	],
	"an hour old to the second": [[fetched("us-nws-alerts", "2026-07-01T11:00:00Z")], "answered", true],
	"an hour and a second old": [[fetched("us-nws-alerts", "2026-07-01T10:59:59Z")], "stale", false],
	"a day old": [[fetched("us-nws-alerts", "2026-06-30T12:00:00Z")], "stale", false],
	"fetched a second after now": [[fetched("us-nws-alerts", "2026-07-01T12:00:01Z")], "unreachable", false],
	"not reported": [[], "unreachable", false],
	"outside its coverage": [[{"id": "us-nws-alerts", "covered": false, "reached": false}], "not-covered", false],
	"outside its coverage, though it answered": [
		[{"id": "us-nws-alerts", "covered": false, "reached": true, "fetched": now, "reported": "findings"}],
		"not-covered", false,
	],
	"outside its coverage, with a result a day old": [
		[{
			"id": "us-nws-alerts",
			"covered": false,
			"reached": true,
			"fetched": "2026-06-30T12:00:00Z",
			"reported": "findings",
		}],
		"not-covered", false,
	],
	"not reached": [[{"id": "us-nws-alerts", "covered": true, "reached": false}], "unreachable", false],
	"not reached, with an old result": [
		[{"id": "us-nws-alerts", "covered": true, "reached": false, "fetched": now, "reported": "findings"}],
		"unreachable", false,
	],
	"reached is not stated": [
		[{"id": "us-nws-alerts", "covered": true, "fetched": now, "reported": "findings"}],
		"unreachable", false,
	],
	"coverage is not stated": [
		[{"id": "us-nws-alerts", "reached": true, "fetched": now, "reported": "findings"}],
		"unreachable", false,
	],
	"coverage is a word": [
		[{"id": "us-nws-alerts", "covered": "yes", "reached": true, "fetched": now, "reported": "findings"}],
		"unreachable", false,
	],
	"no time": [
		[{"id": "us-nws-alerts", "covered": true, "reached": true, "reported": "findings"}],
		"unreachable", false,
	],
	"a time that does not parse": [[fetched("us-nws-alerts", "this morning")], "unreachable", false],
	"no word on what it found": [
		[{"id": "us-nws-alerts", "covered": true, "reached": true, "fetched": now}],
		"unreachable", false,
	],
	"a report this policy does not know": [
		[{"id": "us-nws-alerts", "covered": true, "reached": true, "fetched": now, "reported": "maybe"}],
		"unreachable", false,
	],
	"reported twice": [[report("us-nws-alerts"), report("us-nws-alerts")], "unreachable", false],
	"reported twice, once as not reached": [
		[report("us-nws-alerts"), {"id": "us-nws-alerts", "covered": true, "reached": false}],
		"unreachable", false,
	],
}

test_a_sources_status_is_named_from_its_facts[note] if {
	some note, [given, status, counts] in alerts_cases
	decision := sufficiency.decision with input as asked("travel", "near", reports({"us-nws-alerts": given}))
	status_of(decision, "us-nws-alerts") == status
	decision.sufficient == counts
	relied_on := "us-nws-alerts" in decision.relied_on
	relied_on == counts
	weather := line(decision, "weather")
	weather.sufficient == counts
	weather.failed == failed_when[counts]
	weather.absent == []
}

# What the weather line says of its rows, by whether us-nws-alerts counted.
failed_when := {
	true: [],
	false: [{"requirement": "required", "sources": ["us-nws-alerts"]}],
}

# A row may be stricter about age than the registry. For a mission near
# departure the terrorism advisory may be 12 hours old; far ahead, and in the
# registry, 24.
test_a_source_is_judged_by_its_rows_maximum_age[note] if {
	some note, [band, when, status] in {
		"near, 12 hours old": ["near", "2026-07-01T00:00:00Z", "answered"],
		"near, 12 hours and a second old": ["near", "2026-06-30T23:59:59Z", "stale"],
		"far, 24 hours old": ["far", "2026-06-30T12:00:00Z", "answered"],
		"far, 24 hours and a second old": ["far", "2026-06-30T11:59:59Z", "stale"],
	}
	given := reports({"us-dhs-ntas": [fetched("us-dhs-ntas", when)]})
	decision := sufficiency.decision with input as asked("mission", band, given)
	status_of(decision, "us-dhs-ntas") == status
}

# A link-only source is listed whatever is said of it, and a source nobody
# knows is listed as unreachable. Neither changes the answer.
test_link_only_and_unknown_sources_are_listed_and_never_count if {
	given := [
		report("us-fhwa-road-conditions"),
		report("us-made-up"),
	]
	decision := sufficiency.decision with input as asked("travel", "near", given)
	status_of(decision, "us-fhwa-road-conditions") == "link-only"
	status_of(decision, "us-made-up") == "unreachable"
	decision.relied_on == []

	alone := sufficiency.decision with input as asked("travel", "near", [])
	status_of(alone, "us-fhwa-road-conditions") == "link-only"
	decision.domains == alone.domains
}

# The four tests are not put to a link-only source: it is link-only whatever
# is reported of it.
test_a_link_only_source_is_link_only_whatever_is_reported[note] if {
	some note, given in {
		"outside its coverage": {"id": "us-fhwa-road-conditions", "covered": false, "reached": false},
		"a day old": fetched("us-fhwa-road-conditions", "2026-06-30T12:00:00Z"),
		"not reached": {"id": "us-fhwa-road-conditions", "covered": true, "reached": false},
	}
	decision := sufficiency.decision with input as asked("travel", "near", [given])
	status_of(decision, "us-fhwa-road-conditions") == "link-only"
}

# Every source a current row names, every link-only source and every source
# reported has a status, in order of id.
test_every_source_has_one_status_in_order if {
	decision := sufficiency.decision with input as asked("travel", "far", [report("us-made-up")])
	[entry.id | some entry in decision.sources] == [
		"ca-travel-advice",
		"gdacs-alerts",
		"uk-fcdo-travel-advice",
		"us-avalanche-forecasts",
		"us-cdc-health-alerts",
		"us-cdc-travel-notices",
		"us-dhs-ntas",
		"us-fema-disaster-declarations",
		"us-fhwa-road-conditions",
		"us-made-up",
		"us-mn-work-zones",
		"us-ncei-climate-normals",
		"us-nhc-outlooks",
		"us-nifc-fire-history",
		"us-nifc-wildfires",
		"us-noaa-storm-events",
		"us-nps-alerts",
		"us-nws-alerts",
		"us-nws-forecast",
		"us-nws-river-gauges",
		"us-state-travel-advisories",
		"us-usgs-earthquake-history",
		"us-usgs-earthquakes",
		"us-wa-work-zones",
		"us-wi-work-zones",
		"who-outbreak-news",
	]
}
