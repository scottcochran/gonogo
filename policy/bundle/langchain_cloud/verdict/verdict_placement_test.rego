package langchain_cloud.verdict_test

import data.langchain_cloud.verdict

# Where each finding is placed, by a second implementation (ADR 0040).
#
# The policy compares levels by their rank against the profile's thresholds.
# This file does not. For each profile it types out, as plain sets, the
# levels and tiers that block, and it places a finding by asking which sets
# hold it. The two must agree on every combination of severity, certainty,
# tier, relation, method and kind: 800 findings for each profile.
#
# The findings here match no row of what always blocks. Those rows have
# their own file, verdict_always_test.rego.

severities := ["Minor", "Moderate", "Severe", "Extreme", "Unknown"]

certainties := ["Unlikely", "Possible", "Likely", "Observed", "Unknown"]

# The sets, typed out. A level of Unknown is in neither set of its scale.
sets := {
	"travel": {
		"severe": {"Severe", "Extreme"},
		"mild": {"Minor", "Moderate"},
		"sure": {"Likely", "Observed"},
		"unsure": {"Unlikely", "Possible"},
		"tiers": {1, 2},
		"kinds": {"alert"},
	},
	"camping": {
		"severe": {"Severe", "Extreme"},
		"mild": {"Minor", "Moderate"},
		"sure": {"Possible", "Likely", "Observed"},
		"unsure": {"Unlikely"},
		"tiers": {1, 2},
		"kinds": {"alert"},
	},
	"event": {
		"severe": {"Severe", "Extreme"},
		"mild": {"Minor", "Moderate"},
		"sure": {"Possible", "Likely", "Observed"},
		"unsure": {"Unlikely"},
		"tiers": {1, 2},
		"kinds": {"alert"},
	},
}

# The levels in lower case, for an id.
word := {
	"Minor": "minor",
	"Moderate": "moderate",
	"Severe": "severe",
	"Extreme": "extreme",
	"Unlikely": "unlikely",
	"Possible": "possible",
	"Likely": "likely",
	"Observed": "observed",
	"Unknown": "unknown",
}

# Every combination, in one fixed order. The id spells the combination out.
combinations := [combination |
	some severity in severities
	some certainty in certainties
	some tier in [1, 2, 3, 4]
	some relation in ["on-plan", "in-margin"]
	some method in ["mapped", "extracted"]
	some kind in ["alert", "baseline"]
	combination := {
		"id": sprintf("%s-%s-%d-%s-%s-%s", [word[severity], word[certainty], tier, relation, method, kind]),
		"source": {"id": "us-nws-alerts", "tier": tier},
		"kind": kind,
		"severity": severity,
		"certainty": certainty,
		"response": "Monitor",
		"method": method,
		"relation": relation,
		"meets": ["destination"],
	}
]

test_there_are_eight_hundred_combinations if {
	count(combinations) == 800
	count({combination.id | some combination in combinations}) == 800
}

# The second implementation: the rule a finding is placed by. The order of
# the questions is the order of ADR 0030's table of what blocks.
#
# It does not ask the method. Every shipped profile lets a finding read from
# prose block, so an extracted finding is placed as a mapped one is. A table
# that bars them fails the tests below until this file says so too.
# verdict_rules_test.rego shows the bar with a table of its own.
placed(profile, f) := placed_by(sets[profile], f)

placed_by(held, f) := "verdict.condition.in-margin" if {
	f.relation == "in-margin"
} else := "verdict.condition.baseline" if {
	not f.kind in held.kinds
} else := "verdict.condition.low-tier" if {
	not f.source.tier in held.tiers
} else := "verdict.condition.below-severity" if {
	f.severity in held.mild
} else := "verdict.short.unsettled" if {
	not f.severity in held.severe
} else := "verdict.condition.below-certainty" if {
	f.certainty in held.unsure
} else := "verdict.short.unsettled" if {
	not f.certainty in held.sure
} else := "verdict.blocks.threshold"

# The class one finding alone gives a plan with everything else in place.
class_for := {
	"verdict.blocks.threshold": "do-not-proceed",
	"verdict.short.unsettled": "insufficient-information",
	"verdict.condition.in-margin": "proceed",
	"verdict.condition.baseline": "proceed",
	"verdict.condition.low-tier": "proceed",
	"verdict.condition.below-severity": "proceed",
	"verdict.condition.below-certainty": "proceed",
}

# How many of the 800 the second implementation places under each rule. The
# numbers are worked out by hand from the sets above, so a second
# implementation that placed everything in one class would fail here.
#
#   in the margin:      half of all                                    400
#   baseline:           half of the rest                               200
#   low tier:           tiers 3 and 4 of the rest                      100
#   of the last 100 (5 severities x 5 certainties x 2 tiers x 2 methods,
#   so 4 findings for each pair of levels):
#     below severity:   2 severities x 5 certainties x 4                40
#     unsettled:        Unknown severity, 5 x 4, and Unknown certainty
#                       under 2 severities, 2 x 4                       28
#     below certainty:  2 severities x the unsure certainties x 4
#     blocks:           2 severities x the sure certainties x 4
expected_counts := {
	"travel": {
		"verdict.condition.in-margin": 400,
		"verdict.condition.baseline": 200,
		"verdict.condition.low-tier": 100,
		"verdict.condition.below-severity": 40,
		"verdict.short.unsettled": 28,
		"verdict.condition.below-certainty": 16,
		"verdict.blocks.threshold": 16,
	},
	"camping": {
		"verdict.condition.in-margin": 400,
		"verdict.condition.baseline": 200,
		"verdict.condition.low-tier": 100,
		"verdict.condition.below-severity": 40,
		"verdict.short.unsettled": 28,
		"verdict.condition.below-certainty": 8,
		"verdict.blocks.threshold": 24,
	},
	"event": {
		"verdict.condition.in-margin": 400,
		"verdict.condition.baseline": 200,
		"verdict.condition.low-tier": 100,
		"verdict.condition.below-severity": 40,
		"verdict.short.unsettled": 28,
		"verdict.condition.below-certainty": 8,
		"verdict.blocks.threshold": 24,
	},
}

test_the_second_implementation_places_as_many_as_worked_out_by_hand[note] if {
	some profile, counts in expected_counts
	some rule, expected in counts
	note := sprintf("%s/%s", [profile, rule])
	count([1 | some f in combinations; placed(profile, f) == rule]) == expected
}

test_the_second_implementation_knows_no_other_rule[profile] if {
	some profile, counts in expected_counts
	{placed(profile, f) | some f in combinations} == object.keys(counts)
	object.keys(counts) == object.keys(class_for)
}

# All 800 at once: each is placed where the second implementation places it,
# and the lists keep the order the findings were sent in.
test_every_combination_is_placed_as_the_sets_say[profile] if {
	some profile in civilian
	decision := verdict.decision with input as plan(profile, combinations)
	decision.blockers == [{"rule": "verdict.blocks.threshold", "finding": f.id} |
		some f in combinations
		placed(profile, f) == "verdict.blocks.threshold"
	]
	decision.shortfalls == [{"rule": "verdict.short.unsettled", "finding": f.id} |
		some f in combinations
		placed(profile, f) == "verdict.short.unsettled"
	]
	decision.conditions == [{"finding": f.id, "rule": rule} |
		some f in combinations
		rule := placed(profile, f)
		class_for[rule] == "proceed"
	]
	decision.class == "do-not-proceed"
	decision.rules == ["verdict.blocks.threshold"]
}

# One at a time: the class a single finding gives a plan that is otherwise
# in order, for the 200 combinations of severity, certainty, tier and
# relation. Method and kind are left to the test above, which places all 800
# in one decision: the test runner records every step, and thousands of
# decisions take it minutes.
#
# The decisions are counted inside one comprehension. One that disagrees is
# left out, and the count is then short. There is one test for each profile,
# written out, so that each has the whole of the time limit.
core := [f |
	some f in combinations
	f.method == "mapped"
	f.kind == "alert"
]

test_there_are_two_hundred_core_combinations if {
	count(core) == 200
}

test_one_finding_alone_gives_the_class_the_sets_say_for_travel if {
	agree := [f.id |
		some f in core
		rule := placed("travel", f)
		decision := verdict.decision with input as plan("travel", [f])
		decision.class == class_for[rule]
		decision.rules == rules_for(rule)
	]
	count(agree) == 200
}

test_one_finding_alone_gives_the_class_the_sets_say_for_camping if {
	agree := [f.id |
		some f in core
		rule := placed("camping", f)
		decision := verdict.decision with input as plan("camping", [f])
		decision.class == class_for[rule]
		decision.rules == rules_for(rule)
	]
	count(agree) == 200
}

test_one_finding_alone_gives_the_class_the_sets_say_for_event if {
	agree := [f.id |
		some f in core
		rule := placed("event", f)
		decision := verdict.decision with input as plan("event", [f])
		decision.class == class_for[rule]
		decision.rules == rules_for(rule)
	]
	count(agree) == 200
}

rules_for(rule) := ["verdict.proceed"] if {
	class_for[rule] == "proceed"
} else := [rule]

# How many of the 200 give each class, worked out by hand from the sets: 100
# in the margin and 50 from tiers 3 and 4 proceed. Of the last 50, two for
# each pair of levels: 20 below severity proceed, 14 are unsettled, and the
# rest block or proceed by certainty.
test_the_core_combinations_split_as_worked_out_by_hand[note] if {
	some note, [profile, class, expected] in {
		"travel proceeds": ["travel", "proceed", 178],
		"travel is unsettled": ["travel", "insufficient-information", 14],
		"travel blocks": ["travel", "do-not-proceed", 8],
		"camping proceeds": ["camping", "proceed", 174],
		"camping is unsettled": ["camping", "insufficient-information", 14],
		"camping blocks": ["camping", "do-not-proceed", 12],
		"event proceeds": ["event", "proceed", 174],
		"event is unsettled": ["event", "insufficient-information", 14],
		"event blocks": ["event", "do-not-proceed", 12],
	}
	count([1 | some f in core; class_for[placed(profile, f)] == class]) == expected
}

# A responder profile places none of them (ADR 0030). All 800 together, and
# one at a time for the 25 pairs of levels from the highest authority on the
# plan itself: its class never changes.
test_a_responder_is_insufficient_for_all_of_them_together[profile] if {
	some profile in responders
	decision := verdict.decision with input as plan(profile, combinations)
	decision == short(["verdict.short.profile-limits-not-defined"], [no_limits], [])
}

held_answer := short(["verdict.short.profile-limits-not-defined"], [no_limits], [])

strongest := [f |
	some f in core
	f.source.tier == 1
	f.relation == "on-plan"
]

test_a_mission_is_insufficient_for_each_pair_of_levels if {
	agree := [f.id |
		some f in strongest
		decision := verdict.decision with input as plan("mission", [f])
		decision == held_answer
	]
	count(agree) == 25
}

test_an_emergency_response_is_insufficient_for_each_pair_of_levels if {
	agree := [f.id |
		some f in strongest
		decision := verdict.decision with input as plan("emergency-response", [f])
		decision == held_answer
	]
	count(agree) == 25
}
