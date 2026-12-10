package langchain_cloud.verdict_test

import data.langchain_cloud.verdict

# What always blocks the civilian profiles (ADR 0030): an official closure
# of the destination, an evacuation order on any part of the plan, and a
# "do not travel" advisory for the destination.
#
# As in verdict_placement_test.rego, a second implementation types the rows
# out as plain sets and places every combination of kind, response, part of
# the plan and tier: 648 findings. Their levels are the lowest there are, so
# a finding that no row matches is a condition.

rows_combinations := [combination |
	some kind in ["alert", "advisory", "closure", "incident", "observation", "baseline"]
	some response in ["Shelter", "Evacuate", "Prepare", "Execute", "Avoid", "Monitor", "Assess", "AllClear", "None"]
	some part in ["destination", "ingress", "egress"]
	some tier in [1, 2, 3, 4]
	combination := {
		"id": sprintf("%s-%s-%s-%d", [kind, response_word[response], part, tier]),
		"source": {"id": "us-nws-alerts", "tier": tier},
		"kind": kind,
		"severity": "Minor",
		"certainty": "Unlikely",
		"response": response,
		"method": "mapped",
		"relation": "on-plan",
		"meets": [part],
	}
]

# The responses in lower case, for an id.
response_word := {
	"Shelter": "shelter",
	"Evacuate": "evacuate",
	"Prepare": "prepare",
	"Execute": "execute",
	"Avoid": "avoid",
	"Monitor": "monitor",
	"Assess": "assess",
	"AllClear": "all-clear",
	"None": "none",
}

test_there_are_six_hundred_and_forty_eight_combinations if {
	count(rows_combinations) == 648
	count({combination.id | some combination in rows_combinations}) == 648
}

# The second implementation. The same for the three civilian profiles: their
# rows are the same, and so are the tiers they accept.
named_by(f) := "verdict.blocks.closure" if {
	f.kind == "closure"
	f.response in {"Shelter", "Evacuate", "Prepare", "Execute", "Avoid", "Monitor", "Assess", "None"}
	f.meets == ["destination"]
	f.source.tier in {1, 2}
} else := "verdict.blocks.evacuation" if {
	f.kind in {"alert", "advisory", "closure", "incident"}
	f.response == "Evacuate"
	f.source.tier in {1, 2}
} else := "verdict.blocks.do-not-travel" if {
	f.kind == "advisory"
	f.response == "Avoid"
	f.meets == ["destination"]
	f.source.tier in {1, 2}
} else := "verdict.condition.baseline" if {
	f.kind == "baseline"
} else := "verdict.condition.low-tier" if {
	f.source.tier in {3, 4}
} else := "verdict.condition.below-severity"

# Worked out by hand:
#   closure:        1 kind x 8 responses x 1 part x 2 tiers                    16
#   evacuation:     4 kinds x 1 response x 3 parts x 2 tiers, less the 2
#                   that the closure row took first                            22
#   do-not-travel:  1 kind x 1 response x 1 part x 2 tiers                      2
#   baseline:       1 kind x 9 x 3 x 4, and no row names a baseline           108
#   low tier:       5 kinds x 9 x 3 x tiers 3 and 4                           270
#   below severity: the rest, 648 - 40 - 108 - 270                            230
test_the_second_implementation_names_as_many_as_worked_out_by_hand[rule] if {
	some rule, expected in {
		"verdict.blocks.closure": 16,
		"verdict.blocks.evacuation": 22,
		"verdict.blocks.do-not-travel": 2,
		"verdict.condition.baseline": 108,
		"verdict.condition.low-tier": 270,
		"verdict.condition.below-severity": 230,
	}
	count([1 | some f in rows_combinations; named_by(f) == rule]) == expected
}

blocking_rules := {"verdict.blocks.closure", "verdict.blocks.evacuation", "verdict.blocks.do-not-travel"}

test_every_combination_is_blocked_or_not_as_the_rows_say[profile] if {
	some profile in civilian
	decision := verdict.decision with input as plan(profile, rows_combinations)
	decision.blockers == [{"rule": rule, "finding": f.id} |
		some f in rows_combinations
		rule := named_by(f)
		rule in blocking_rules
	]
	decision.conditions == [{"finding": f.id, "rule": rule} |
		some f in rows_combinations
		rule := named_by(f)
		not rule in blocking_rules
	]
	decision.shortfalls == []
	decision.class == "do-not-proceed"
	decision.rules == ["verdict.blocks.closure", "verdict.blocks.do-not-travel", "verdict.blocks.evacuation"]
}

# ---- One of each, alone ------------------------------------------------------------------

park_closed := finding("park-closed", {"kind": "closure", "severity": "Minor", "certainty": "Unlikely"})

ordered_out := finding("ordered-out", {"response": "Evacuate", "severity": "Minor", "meets": ["ingress"]})

level_four := finding("level-four", {"kind": "advisory", "response": "Avoid", "certainty": "Unlikely"})

test_each_row_alone_is_do_not_proceed[note] if {
	some profile in civilian
	some [f, rule] in [
		[park_closed, "verdict.blocks.closure"],
		[ordered_out, "verdict.blocks.evacuation"],
		[level_four, "verdict.blocks.do-not-travel"],
	]
	note := sprintf("%s/%s", [profile, f.id])
	decision := verdict.decision with input as plan(profile, [f])
	decision == blocked([rule], [{"rule": rule, "finding": f.id}], [], [])
}

# The levels are not asked: a row blocks at every pair of them, Unknown
# included. 25 pairs for each of the three rows, in one decision.
test_a_row_blocks_whatever_the_levels[profile] if {
	findings := [f |
		some base in [park_closed, ordered_out, level_four]
		some severity in severities
		some certainty in certainties
		f := object.union(base, {
			"id": sprintf("%s-%s-%s", [base.id, word[severity], word[certainty]]),
			"severity": severity,
			"certainty": certainty,
		})
	]
	count(findings) == 75
	some profile in civilian
	decision := verdict.decision with input as plan(profile, findings)
	count(decision.blockers) == 75
	decision.conditions == []
	decision.shortfalls == []
	decision.rules == ["verdict.blocks.closure", "verdict.blocks.do-not-travel", "verdict.blocks.evacuation"]
}

# What a row does not take. Each case is one finding and the rule it is
# placed by instead.
test_what_a_row_does_not_match_is_placed_by_its_levels[note] if {
	some note, [f, rule] in {
		"a closure that has ended": [
			finding("reopened", {"kind": "closure", "response": "AllClear", "severity": "Minor"}),
			"verdict.condition.below-severity",
		],
		"a closure on the way in": [
			finding("road-closed", {"kind": "closure", "severity": "Minor", "meets": ["ingress"]}),
			"verdict.condition.below-severity",
		],
		"a closure in the margin": [
			finding("next-valley", {"kind": "closure", "relation": "in-margin"}),
			"verdict.condition.in-margin",
		],
		"a closure that expired an hour ago": [
			finding("was-closed", {"kind": "closure", "expires": "2026-07-01T11:00:00Z"}),
			"verdict.condition.expired",
		],
		"a closure from a low authority": [
			finding("rumour", {"kind": "closure", "source": {"id": "us-nws-alerts", "tier": 3}}),
			"verdict.condition.low-tier",
		],
		"an order to evacuate in the margin": [
			finding("nearby-order", {"response": "Evacuate", "relation": "in-margin"}),
			"verdict.condition.in-margin",
		],
		"an advisory to avoid the way out": [
			finding("avoid-the-road", {"kind": "advisory", "response": "Avoid", "severity": "Minor", "meets": ["egress"]}),
			"verdict.condition.below-severity",
		],
		"an alert to avoid the destination": [
			finding("avoid-the-area", {"response": "Avoid", "severity": "Minor"}),
			"verdict.condition.below-severity",
		],
		"a closure that meets nothing": [
			finding("nowhere", {"kind": "closure", "severity": "Minor", "meets": []}),
			"verdict.condition.below-severity",
		],
		"a closure whose parts are a word": [
			finding("a-word", {"kind": "closure", "severity": "Minor", "meets": "destination"}),
			"verdict.condition.below-severity",
		],
	}
	decision := verdict.decision with input as plan("travel", [f])
	decision == proceed([{"finding": f.id, "rule": rule}])
}

# A closure on the way in is still judged by its levels, and blocks by them.
# A row asks the tier too, and a tier that is not one is not a high one. In
# Rego null and false sort below every number, so "at most 2" alone would
# let them through. The closure is then unsettled: no test places it.
test_a_row_does_not_match_a_tier_that_is_not_one[note] if {
	some note, tier in {
		"nought": 0,
		"minus one": -1,
		"a fraction": 1.5,
		"null": null,
		"false": false,
		"a word": "1",
	}
	closed := object.union(park_closed, {"source": {"id": "us-nws-alerts", "tier": tier}})
	decision := verdict.decision with input as plan("travel", [closed])
	decision == short(
		["verdict.short.unsettled"],
		[{"rule": "verdict.short.unsettled", "finding": "park-closed"}],
		[],
	)
}

test_a_closure_on_the_way_in_blocks_by_its_levels if {
	f := finding("road-closed", {"kind": "closure", "meets": ["ingress"]})
	decision := verdict.decision with input as plan("travel", [f])
	decision == blocked(
		["verdict.blocks.threshold"],
		[{"rule": "verdict.blocks.threshold", "finding": "road-closed"}],
		[],
		[],
	)
}

# A finding that meets several parts matches a row that names any of them.
test_a_closure_of_the_destination_and_more_still_blocks if {
	f := object.union(park_closed, {"meets": ["ingress", "destination"]})
	decision := verdict.decision with input as plan("travel", [f])
	decision.blockers == [{"rule": "verdict.blocks.closure", "finding": "park-closed"}]
}

# A closure that is also an order to evacuate is named by the first row.
test_the_first_row_that_matches_names_the_rule if {
	f := object.union(park_closed, {"response": "Evacuate"})
	decision := verdict.decision with input as plan("travel", [f])
	decision.blockers == [{"rule": "verdict.blocks.closure", "finding": "park-closed"}]
	decision.rules == ["verdict.blocks.closure"]
}

# The shipped profiles let a finding read from prose block (ADR 0019).
test_an_extracted_finding_blocks_by_a_row_and_by_its_levels[profile] if {
	findings := [
		object.union(park_closed, {"method": "extracted"}),
		finding("read-from-prose", {"method": "extracted"}),
	]
	some profile in civilian
	decision := verdict.decision with input as plan(profile, findings)
	decision.blockers == [
		{"rule": "verdict.blocks.closure", "finding": "park-closed"},
		{"rule": "verdict.blocks.threshold", "finding": "read-from-prose"},
	]
}
