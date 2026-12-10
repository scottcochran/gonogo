package langchain_cloud.verdict_test

import data.langchain_cloud.verdict

# Adding a finding never moves a verdict towards proceed (ADR 0029, 0040).
#
# Policy never lets one finding cancel another: each is placed on its own.
# So a finding added to a plan can only add to the lists, bring the expiry
# forward, and leave the class where it was or move it towards
# do-not-proceed.
#
# Each of the findings below is added to each of four plans: one that
# proceeds with nothing found, one that proceeds with a condition, one that
# is insufficient and one that is blocked.

towards_no := {"proceed": 0, "insufficient-information": 1, "do-not-proceed": 2}

before := {
	"nothing found": [],
	"a condition": [finding("earlier-condition", {"relation": "in-margin"})],
	"unsettled": [finding("earlier-unknown", {"severity": "Unknown"})],
	"blocked": [finding("earlier-warning", {})],
}

classes_before := {
	"nothing found": "proceed",
	"a condition": "proceed",
	"unsettled": "insufficient-information",
	"blocked": "do-not-proceed",
}

# What is added: the 200 combinations of severity, certainty, tier and
# relation from verdict_placement_test.rego, and one of each other way a
# finding can be placed.
added := [f |
	some part in [
		core,
		[
			finding("extracted", {"method": "extracted"}),
			finding("past-years", {"kind": "baseline"}),
			finding("expired", {"expires": "2026-07-01T11:00:00Z"}),
			finding("ends-soon", {"severity": "Minor", "expires": "2026-07-01T12:05:00Z"}),
			finding("all-clear", {"response": "AllClear", "severity": "Minor", "certainty": "Observed"}),
			finding("reopened", {"kind": "closure", "response": "AllClear", "severity": "Minor"}),
			park_closed,
			ordered_out,
			level_four,
			finding("odd", {"relation": "nearby"}),
		],
	]
	some f in part
]

test_two_hundred_and_ten_findings_are_added if {
	count(added) == 210
}

test_the_plans_start_in_all_three_classes[note] if {
	some profile in civilian
	some name, findings in before
	note := sprintf("%s/%s", [profile, name])
	decision := verdict.decision with input as plan(profile, findings)
	decision.class == classes_before[name]
}

# Each finding added to each plan: 840 pairs for each profile. The pairs
# that hold are counted, as in verdict_placement_test.rego: one that fails
# is left out, and the count is then short. One test for each profile,
# written out, for the reason given there.
test_adding_a_finding_never_moves_towards_proceed_for_travel if {
	hold := [1 |
		some findings in before
		earlier := verdict.decision with input as plan("travel", findings)
		some f in added
		later := verdict.decision with input as plan("travel", [g | some part in [findings, [f]]; some g in part])
		towards_no[later.class] >= towards_no[earlier.class]
		kept(earlier.blockers, later.blockers)
		kept(earlier.shortfalls, later.shortfalls)
		kept(earlier.conditions, later.conditions)
		later.valid_until <= earlier.valid_until
		(count(later.blockers) + count(later.shortfalls)) + count(later.conditions) == 1 + count(findings)
	]
	count(hold) == 840
}

test_adding_a_finding_never_moves_towards_proceed_for_camping if {
	hold := [1 |
		some findings in before
		earlier := verdict.decision with input as plan("camping", findings)
		some f in added
		later := verdict.decision with input as plan("camping", [g | some part in [findings, [f]]; some g in part])
		towards_no[later.class] >= towards_no[earlier.class]
		kept(earlier.blockers, later.blockers)
		kept(earlier.shortfalls, later.shortfalls)
		kept(earlier.conditions, later.conditions)
		later.valid_until <= earlier.valid_until
		(count(later.blockers) + count(later.shortfalls)) + count(later.conditions) == 1 + count(findings)
	]
	count(hold) == 840
}

test_adding_a_finding_never_moves_towards_proceed_for_event if {
	hold := [1 |
		some findings in before
		earlier := verdict.decision with input as plan("event", findings)
		some f in added
		later := verdict.decision with input as plan("event", [g | some part in [findings, [f]]; some g in part])
		towards_no[later.class] >= towards_no[earlier.class]
		kept(earlier.blockers, later.blockers)
		kept(earlier.shortfalls, later.shortfalls)
		kept(earlier.conditions, later.conditions)
		later.valid_until <= earlier.valid_until
		(count(later.blockers) + count(later.shortfalls)) + count(later.conditions) == 1 + count(findings)
	]
	count(hold) == 840
}

# Everything in the earlier list is in the later one.
kept(earlier, later) if {
	{entry | some entry in earlier} - {entry | some entry in later} == set()
}

# The same, where the plan was already short of a source and of a part of
# the emergency plan: what was short stays listed.
test_what_was_short_stays_short_when_a_finding_is_added_for_travel if {
	parts := {"sources": [], "routes": {"egress": [{"role": "primary", "lost": false}]}}
	earlier := verdict.decision with input as changed("travel", [], parts)
	earlier.class == "insufficient-information"
	hold := [f.id |
		some f in added
		later := verdict.decision with input as changed("travel", [f], parts)
		towards_no[later.class] >= 1
		kept(earlier.shortfalls, later.shortfalls)
		later.valid_until <= earlier.valid_until
	]
	count(hold) == 210
}

test_what_was_short_stays_short_when_a_finding_is_added_for_camping if {
	parts := {"sources": [], "routes": {"egress": [{"role": "primary", "lost": false}]}}
	earlier := verdict.decision with input as changed("camping", [], parts)
	earlier.class == "insufficient-information"
	hold := [f.id |
		some f in added
		later := verdict.decision with input as changed("camping", [f], parts)
		towards_no[later.class] >= 1
		kept(earlier.shortfalls, later.shortfalls)
		later.valid_until <= earlier.valid_until
	]
	count(hold) == 210
}

test_what_was_short_stays_short_when_a_finding_is_added_for_event if {
	parts := {"sources": [], "routes": {"egress": [{"role": "primary", "lost": false}]}}
	earlier := verdict.decision with input as changed("event", [], parts)
	earlier.class == "insufficient-information"
	hold := [f.id |
		some f in added
		later := verdict.decision with input as changed("event", [f], parts)
		towards_no[later.class] >= 1
		kept(earlier.shortfalls, later.shortfalls)
		later.valid_until <= earlier.valid_until
	]
	count(hold) == 210
}
