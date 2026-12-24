package gonogo.sources.plan_test

import data.gonogo.baselines_test
import data.gonogo.profiles_test
import data.gonogo.sources.plan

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

asked(profile, start) := {"now": now, "profile": profile, "envelope": {"window": {"start": start}}}

no_plan := {
	"ok": false,
	"rules": ["sources.plan.default"],
	"lead_times": [],
	"ask": [],
	"link_only": [],
	"baselines": {},
}

# ---- Golden cases ----------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.sources.plan) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.sources.plan
	decision := plan.decision with input as fixture.input
	decision == fixture.decision
}

# ---- No plan ---------------------------------------------------------------------

test_an_input_that_cannot_be_judged_gets_no_plan[note] if {
	some note, given in {
		"nothing": {},
		"no profile": {"now": now, "envelope": {"window": {"start": starts.near}}},
		"a profile the table does not have": asked("holiday", starts.near),
		"a profile that is not a word": asked(7, starts.near),
		"no time": {"profile": "travel", "envelope": {"window": {"start": starts.near}}},
		"a time with no zone": asked("travel", "2026-07-02T12:00:00"),
		"no window": {"now": now, "profile": "travel", "envelope": {}},
		"a date for a time": asked("travel", "2026-07-02"),
	}
	decision := plan.decision with input as given
	decision == no_plan
}

test_with_no_domains_there_is_no_plan if {
	decision := plan.decision with input as asked("travel", starts.near)
		with data.gonogo.vocabulary.domains as []
	decision == no_plan
}

# ---- The plan is the table --------------------------------------------------------

test_there_are_ten_profiles_and_lead_times if {
	count(grid) == 10
}

# The expected lines come from the table typed out in profiles_test.rego, not
# from the data.
test_every_source_of_every_row_is_asked_in_the_tables_order[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	decision := plan.decision with input as asked(profile, starts[band])
	decision.ok == true
	decision.rules == ["sources.plan.table"]
	decision.lead_times == [{"domain": domain, "lead_time": band} | some domain in domains]
	decision.ask == [line |
		some domain in domains
		some row in profiles_test.expected_requirements[profile][domain][band]
		some source in row[1]
		line := {"source": source, "domain": domain, "requirement": row[0], "max_age_hours": row[3]}
	]
	count(decision.ask) > 0
}

# Five days ahead is beyond the horizon of hazards and of roads, and inside
# the rest. Each domain is asked by its own lead time.
test_each_domain_is_asked_by_its_own_lead_time if {
	decision := plan.decision with input as asked("travel", "2026-07-06T12:00:00Z")
	decision.lead_times == [
		{"domain": "advisories", "lead_time": "near"},
		{"domain": "weather", "lead_time": "near"},
		{"domain": "hazards", "lead_time": "near"},
		{"domain": "access-and-traffic", "lead_time": "far"},
		{"domain": "health", "lead_time": "far"},
		{"domain": "security", "lead_time": "near"},
		{"domain": "seasonal-and-historical", "lead_time": "near"},
	]
	[line | some line in decision.ask; line.domain == "hazards"] == [
		{"source": "us-usgs-earthquakes", "domain": "hazards", "requirement": "required", "max_age_hours": 1},
		{"source": "us-nifc-wildfires", "domain": "hazards", "requirement": "required", "max_age_hours": 6},
		{"source": "us-nws-river-gauges", "domain": "hazards", "requirement": "expected", "max_age_hours": 3},
		{"source": "us-airnow", "domain": "hazards", "requirement": "expected", "max_age_hours": 3},
		{"source": "gdacs-alerts", "domain": "hazards", "requirement": "expected", "max_age_hours": 3},
	]
	[line | some line in decision.ask; line.domain == "weather"] == [
		{"source": "us-nws-alerts", "domain": "weather", "requirement": "required", "max_age_hours": 1},
		{"source": "us-nws-forecast", "domain": "weather", "requirement": "required", "max_age_hours": 6},
		{"source": "us-nhc-outlooks", "domain": "weather", "requirement": "expected", "max_age_hours": 6},
	]
}

# ---- The numbers for the record of past years (ADR 0025) ----------------------------

# The same table for every profile and lead time, as it is typed out in
# baselines_test.rego.
test_the_plan_carries_the_baseline_numbers[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	decision := plan.decision with input as asked(profile, starts[band])
	decision.baselines == {category: row |
		some category, expected in baselines_test.expected_baselines
		row := object.union(expected.numbers, {"bands": [line |
			some band_row in expected.bands
			line := {"min_years": band_row[0], "severity": band_row[1], "certainty": band_row[2]}
		]})
	}
	count(decision.baselines) == 3
}

# ---- Link-only sources -------------------------------------------------------------

test_link_only_sources_are_listed_and_never_asked[note] if {
	some [profile, band] in grid
	note := sprintf("%s/%s", [profile, band])
	decision := plan.decision with input as asked(profile, starts[band])
	decision.link_only == [
		"us-avalanche-forecasts",
		"us-cdc-health-alerts",
		"us-cdc-travel-notices",
		"us-fhwa-road-conditions",
		"us-ncei-climate-normals",
		"us-noaa-storm-events",
		"us-state-travel-advisories",
		"who-outbreak-news",
	]
	asked_sources := {line.source | some line in decision.ask}
	asked_sources & {id | some id in decision.link_only} == set()
}

test_link_only_sources_are_listed_in_order if {
	decision := plan.decision with input as asked("travel", starts.near)
		with data.gonogo.registry.sources as {
			"zebra": {"link_only": true},
			"apple": {"link_only": true},
			"mango": {"link_only": false},
		}
	decision.link_only == ["apple", "zebra"]
}
