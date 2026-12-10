package langchain_cloud.sources.sufficiency_test

import data.langchain_cloud.sources.sufficiency

# Rules the shipped tables cannot show.
#
# The checks in profiles_test.rego keep the shipped tables from ever needing
# these rules: no row asks for more authority than its source has, and so on.
# The rules must still hold if a table is wrong. So each test here swaps in a
# registry and a requirement table of its own, with rows for weather and for
# hazards and none for the other domains. The builders, and "now", are in
# sufficiency_test.rego.

source(tier, max_age_hours) := {
	"tier": tier,
	"domains": ["weather", "hazards"],
	"max_age_hours": max_age_hours,
	"link_only": false,
}

row(requirement, sources, min_tier, max_age_hours) := {
	"requirement": requirement,
	"sources": sources,
	"min_tier": min_tier,
	"max_age_hours": max_age_hours,
}

tables(weather, hazards) := {"travel": {"requirements": {
	"advisories": {"near": [], "far": []},
	"weather": {"near": weather, "far": []},
	"hazards": {"near": hazards, "far": []},
	"access-and-traffic": {"near": [], "far": []},
	"health": {"near": [], "far": []},
	"security": {"near": [], "far": []},
	"seasonal-and-historical": {"near": [], "far": []},
}}}

enough(domain) := {"domain": domain, "lead_time": "near", "sufficient": true, "failed": [], "absent": []}

test_the_swapped_tables_work if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("a"), report("b")])
		with data.langchain_cloud.registry.sources as {"a": source(1, 6), "b": source(1, 6)}
		with data.langchain_cloud.profiles as tables([row("required", ["a"], 1, 6)], [row("required", ["b"], 1, 6)])
	decision == {
		"sufficient": true,
		"rules": ["sources.sufficiency.every-domain"],
		"domains": [
			enough("advisories"),
			enough("weather"),
			enough("hazards"),
			enough("access-and-traffic"),
			enough("health"),
			enough("security"),
			enough("seasonal-and-historical"),
		],
		"sources": [{"id": "a", "status": "answered"}, {"id": "b", "status": "answered"}],
		"relied_on": ["a", "b"],
	}
}

# A source that answered, with less authority than its row asks for, does
# not count for that row. It counts for a row that asks for less.
test_a_source_with_too_little_authority_does_not_count if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("a")])
		with data.langchain_cloud.registry.sources as {"a": source(2, 6)}
		with data.langchain_cloud.profiles as tables([row("required", ["a"], 1, 6)], [row("required", ["a"], 2, 6)])
	decision.sufficient == false
	decision.rules == ["sources.sufficiency.short"]
	line(decision, "weather") == {
		"domain": "weather",
		"lead_time": "near",
		"sufficient": false,
		"failed": [{"requirement": "required", "sources": ["a"]}],
		"absent": [],
	}
	line(decision, "hazards") == enough("hazards")
	decision.sources == [{"id": "a", "status": "answered"}]
	decision.relied_on == ["a"]
}

test_a_group_needs_a_source_with_enough_authority if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("a")])
		with data.langchain_cloud.registry.sources as {"a": source(2, 6), "b": source(1, 6)}
		with data.langchain_cloud.profiles as tables([row("one-of", ["a", "b"], 1, 6)], [])
	decision.sufficient == false
	line(decision, "weather").failed == [{"requirement": "one-of", "sources": ["a", "b"]}]
	decision.relied_on == []
}

# An expected source with too little authority is shown as absent.
test_an_expected_source_with_too_little_authority_is_absent if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("a")])
		with data.langchain_cloud.registry.sources as {"a": source(3, 6)}
		with data.langchain_cloud.profiles as tables([row("expected", ["a"], 2, 6)], [])
	decision.sufficient == true
	line(decision, "weather").absent == ["a"]
}

# The registry may be stricter than the row. The source is judged by the
# stricter of the two.
test_the_registrys_maximum_age_holds_when_it_is_the_stricter[note] if {
	some note, [when, status, sufficient] in {
		"two hours old": ["2026-07-01T10:00:00Z", "answered", true],
		"two hours and a second old": ["2026-07-01T09:59:59Z", "stale", false],
	}
	decision := sufficiency.decision with input as asked("travel", "near", [fetched("a", when)])
		with data.langchain_cloud.registry.sources as {"a": source(1, 2)}
		with data.langchain_cloud.profiles as tables([row("required", ["a"], 1, 6)], [])
	status_of(decision, "a") == status
	decision.sufficient == sufficient
}

# A source has one status. Named by two rows, it is judged by the stricter,
# and when it is stale it is stale for both.
test_a_source_named_by_two_rows_is_judged_by_the_stricter[note] if {
	some note, [when, status, sufficient] in {
		"two hours old": ["2026-07-01T10:00:00Z", "answered", true],
		"two hours and a second old": ["2026-07-01T09:59:59Z", "stale", false],
	}
	decision := sufficiency.decision with input as asked("travel", "near", [fetched("a", when)])
		with data.langchain_cloud.registry.sources as {"a": source(1, 24)}
		with data.langchain_cloud.profiles as tables([row("required", ["a"], 1, 6)], [row("required", ["a"], 1, 2)])
	status_of(decision, "a") == status
	line(decision, "weather").sufficient == sufficient
	line(decision, "hazards").sufficient == sufficient
}

# A row with a requirement this policy does not know cannot be judged, so
# its domain does not pass.
test_a_row_with_an_unknown_requirement_fails_its_domain if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("a")])
		with data.langchain_cloud.registry.sources as {"a": source(1, 6)}
		with data.langchain_cloud.profiles as tables([row("mandatory", ["a"], 1, 6)], [row("expected", ["a"], 1, 6)])
	decision.sufficient == false
	decision.rules == ["sources.sufficiency.short"]
	line(decision, "weather") == {
		"domain": "weather",
		"lead_time": "near",
		"sufficient": false,
		"failed": [],
		"absent": [],
	}
	line(decision, "hazards") == enough("hazards")
}

# A row can name a source the registry does not have, or a link-only source.
# Neither can ever count, so the row fails however well the source answers.
test_a_source_the_registry_does_not_have_never_counts if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("ghost")])
		with data.langchain_cloud.registry.sources as {"a": source(1, 6)}
		with data.langchain_cloud.profiles as tables([row("required", ["ghost"], 1, 6)], [])
	decision.sufficient == false
	status_of(decision, "ghost") == "unreachable"
	line(decision, "weather").failed == [{"requirement": "required", "sources": ["ghost"]}]
}

test_a_link_only_source_never_counts_even_when_a_row_names_it if {
	decision := sufficiency.decision with input as asked("travel", "near", [report("a")])
		with data.langchain_cloud.registry.sources as {"a": {
			"tier": 1,
			"domains": ["weather"],
			"max_age_hours": 6,
			"link_only": true,
		}}
		with data.langchain_cloud.profiles as tables([row("required", ["a"], 1, 6)], [])
	decision.sufficient == false
	status_of(decision, "a") == "link-only"
	decision.relied_on == []
}

# With no row that must be met, every domain has enough with nothing asked.
test_with_no_rows_every_domain_has_enough if {
	decision := sufficiency.decision with input as asked("travel", "near", [])
		with data.langchain_cloud.registry.sources as {}
		with data.langchain_cloud.profiles as tables([], [])
	decision.sufficient == true
	decision.rules == ["sources.sufficiency.every-domain"]
	decision.sources == []
	decision.relied_on == []
}
