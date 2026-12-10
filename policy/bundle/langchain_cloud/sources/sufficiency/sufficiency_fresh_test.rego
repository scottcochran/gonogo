package langchain_cloud.sources.sufficiency_test

import data.langchain_cloud.sources.sufficiency

# When each source relied on stops being fresh: the time it was fetched,
# plus its strictest maximum age. The verdict reads this for the time it
# expires (ADR 0020). The builders, and "now", are in sufficiency_test.rego,
# and the swapped tables in sufficiency_rules_test.rego.

# A trip that starts tomorrow relies on these eight sources (the required
# and one-of rows typed out in profiles_test.rego). Each was fetched at
# 12:00, and is good for the hours typed out in registry_test.rego.
test_each_source_relied_on_has_the_time_it_goes_stale if {
	in_an_hour := time.parse_rfc3339_ns("2026-07-01T13:00:00Z")
	in_six_hours := time.parse_rfc3339_ns("2026-07-01T18:00:00Z")
	in_a_day := time.parse_rfc3339_ns("2026-07-02T12:00:00Z")
	times := sufficiency.fresh_until_ns with input as asked("travel", "near", reports({}))
	times == {
		"us-nws-alerts": in_an_hour,
		"us-nws-forecast": in_six_hours,
		"us-usgs-earthquakes": in_an_hour,
		"us-nifc-wildfires": in_six_hours,
		"us-dot-work-zones": in_six_hours,
		"us-nps-alerts": in_six_hours,
		"us-cdc-health-alerts": in_a_day,
		"us-dhs-ntas": in_a_day,
	}
}

# The time runs from when the result was fetched, not from the decision.
test_the_time_runs_from_when_the_result_was_fetched if {
	older := {"us-nws-forecast": [fetched("us-nws-forecast", "2026-07-01T09:15:00Z")]}
	times := sufficiency.fresh_until_ns with input as asked("travel", "near", reports(older))
	times["us-nws-forecast"] == time.parse_rfc3339_ns("2026-07-01T15:15:00Z")
	count(times) == 8
}

# A source that is not relied on has no time: one that is stale, one that
# did not answer, and one that is only expected.
test_a_source_not_relied_on_has_no_time if {
	replaced := {
		"us-nws-alerts": [fetched("us-nws-alerts", "2026-07-01T10:00:00Z")],
		"us-dhs-ntas": [{"id": "us-dhs-ntas", "covered": true, "reached": false}],
	}
	times := sufficiency.fresh_until_ns with input as asked("travel", "near", reports(replaced))
	object.keys(times) == {
		"us-nws-forecast",
		"us-usgs-earthquakes",
		"us-nifc-wildfires",
		"us-dot-work-zones",
		"us-nps-alerts",
		"us-cdc-health-alerts",
	}
}

test_with_no_usable_input_no_source_has_a_time if {
	times := sufficiency.fresh_until_ns with input as {}
	times == {}
}

# The strictest age applies: the registry's, or that of a row that names the
# source, whichever is shorter.
test_the_strictest_maximum_age_sets_the_time[note] if {
	some note, [registry_hours, row_hours, expected] in {
		"the row is stricter": [6, 2, "2026-07-01T14:00:00Z"],
		"the registry is stricter": [3, 6, "2026-07-01T15:00:00Z"],
		"they agree": [6, 6, "2026-07-01T18:00:00Z"],
	}
	times := sufficiency.fresh_until_ns with input as asked("travel", "near", [report("a")])
		with data.langchain_cloud.registry.sources as {"a": source(1, registry_hours)}
		with data.langchain_cloud.profiles as tables([row("required", ["a"], 1, row_hours)], [])
	times == {"a": time.parse_rfc3339_ns(expected)}
}
