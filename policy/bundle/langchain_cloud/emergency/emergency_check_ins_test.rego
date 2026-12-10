package langchain_cloud.emergency_test

import data.langchain_cloud.emergency

# The builders, and the answers a plan is compared with, are in
# emergency_test.rego.

# ---- Check-in times -------------------------------------------------------------------
#
# The window is one day. For each profile, check-ins that just keep its gap,
# and the same with the first one a second late. The gaps are travel 24
# hours, camping and event 12, mission 6, emergency-response 4.

gap_cases := {
	"travel": [
		["2026-07-03T12:00:00Z"],
		["2026-07-03T12:00:01Z"],
	],
	"camping": [
		["2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z"],
		["2026-07-03T00:00:01Z", "2026-07-03T12:00:00Z"],
	],
	"event": [
		["2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z"],
		["2026-07-03T00:00:01Z", "2026-07-03T12:00:00Z"],
	],
	"mission": [
		["2026-07-02T18:00:00Z", "2026-07-03T00:00:00Z", "2026-07-03T06:00:00Z", "2026-07-03T12:00:00Z"],
		["2026-07-02T18:00:01Z", "2026-07-03T00:00:00Z", "2026-07-03T06:00:00Z", "2026-07-03T12:00:00Z"],
	],
	"emergency-response": [
		every_four_hours,
		[
			"2026-07-02T16:00:01Z",
			"2026-07-02T20:00:00Z",
			"2026-07-03T00:00:00Z",
			"2026-07-03T04:00:00Z",
			"2026-07-03T08:00:00Z",
			"2026-07-03T12:00:00Z",
		],
	],
}

test_check_ins_at_the_profiles_gap_are_kept[profile] if {
	some profile, [kept, _] in gap_cases
	decision := emergency.decision with input as changed(profile, {"check_ins": kept})
	decision == complete_plan
}

test_check_ins_a_second_over_the_profiles_gap_are_not[profile] if {
	some profile, [_, late] in gap_cases
	decision := emergency.decision with input as changed(profile, {"check_ins": late})
	decision == incomplete(["check-ins"], [], false)
}

test_the_gap_cases_cover_every_profile if {
	object.keys(gap_cases) == {profile | some profile in profile_names}
}

# Camping: a gap of 12 hours.
check_in_cases := {
	"none": [[], false],
	"in any order": [["2026-07-03T12:00:00Z", "2026-07-03T00:00:00Z"], true],
	"the same time twice": [["2026-07-03T00:00:00Z", "2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z"], true],
	"the last a second before the window ends": [["2026-07-03T00:00:00Z", "2026-07-03T11:59:59Z"], false],
	"the last 12 hours after the window ends": [
		["2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z", "2026-07-04T00:00:00Z"],
		true,
	],
	"the last 12 hours and a second after": [
		["2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z", "2026-07-04T00:00:01Z"],
		false,
	],
	"more of them after the window ends": [
		["2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z", "2026-07-04T00:00:00Z", "2026-07-04T12:00:00Z"],
		true,
	],
	"only one, after the window ends": [["2026-07-03T18:00:00Z"], false],
	"a gap of 12 hours and a second in the middle": [
		["2026-07-02T18:00:00Z", "2026-07-03T06:00:01Z", "2026-07-03T12:00:00Z"],
		false,
	],
	"the first when the window opens": [
		["2026-07-02T12:00:00Z", "2026-07-03T00:00:00Z", "2026-07-03T12:00:00Z"],
		true,
	],
	"the first a second before the window opens": [
		["2026-07-02T11:59:59Z", "2026-07-02T23:00:00Z", "2026-07-03T11:00:00Z", "2026-07-03T12:00:00Z"],
		false,
	],
	"one that does not parse": [["2026-07-03T00:00:00Z", "midday", "2026-07-03T12:00:00Z"], false],
	"one that is not text": [["2026-07-03T00:00:00Z", 12, "2026-07-03T12:00:00Z"], false],
	"not a list": ["every 12 hours", false],
}

test_check_ins_are_judged_against_the_window[note] if {
	some note, [check_ins, kept] in check_in_cases
	decision := emergency.decision with input as changed("camping", {"check_ins": check_ins})
	decision.complete == kept
	decision.missing == check_ins_missing_when[kept]
}

check_ins_missing_when := {
	true: [],
	false: ["check-ins"],
}

test_check_ins_need_a_window_that_makes_sense[note] if {
	some note, envelope in {
		"it ends before it starts": {"window": {"start": "2026-07-03T12:00:00Z", "end": "2026-07-02T12:00:00Z"}},
		"it ends four hours before it starts": {"window": {
			"start": "2026-07-02T16:00:00Z",
			"end": "2026-07-02T12:00:00Z",
		}},
		"no end": {"window": {"start": "2026-07-02T12:00:00Z", "end": null}},
		"a start that does not parse": {"window": {"start": "tomorrow", "end": "2026-07-03T12:00:00Z"}},
		"no window": {"window": null},
	}
	decision := emergency.decision with input as changed("camping", {"envelope": envelope})
	decision == incomplete(["check-ins"], [], false)
}

# A window that opens and closes at one moment needs one check-in then.
test_a_window_of_no_length_needs_one_check_in if {
	moment := {"window": {"start": "2026-07-02T12:00:00Z", "end": "2026-07-02T12:00:00Z"}}
	decision := emergency.decision with input as changed("camping", {
		"envelope": moment,
		"check_ins": ["2026-07-02T12:00:00Z"],
	})
	decision == complete_plan
}
