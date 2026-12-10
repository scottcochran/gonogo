package langchain_cloud.profiles_test

import data.langchain_cloud.profiles

# Every cell of every profile's thresholds table, written out a second time
# (ADR 0040). The tests do not take their expected values from the data, so
# a change to a table breaks them and must be made here in the same commit.
# cells_test.rego checks that this table and the data name the same cells.
#
# The three civilian profiles have limits. The two responder profiles have
# none yet (ADR 0030), and say so: their table holds the mode and the cap.
expected_thresholds := {
	"travel": {
		"mode": "thresholds",
		"severity": "Severe",
		"certainty": "Likely",
		"min_tier": 2,
		"extracted_may_block": true,
		"baseline_may_block": false,
		"valid_for_hours": 24,
	},
	"camping": {
		"mode": "thresholds",
		"severity": "Severe",
		"certainty": "Possible",
		"min_tier": 2,
		"extracted_may_block": true,
		"baseline_may_block": false,
		"valid_for_hours": 12,
	},
	"event": {
		"mode": "thresholds",
		"severity": "Severe",
		"certainty": "Possible",
		"min_tier": 2,
		"extracted_may_block": true,
		"baseline_may_block": false,
		"valid_for_hours": 12,
	},
	"mission": {"mode": "not-designed", "valid_for_hours": 6},
	"emergency-response": {"mode": "not-designed", "valid_for_hours": 6},
}

# What always blocks, in the order of the rows: the name, then the kinds,
# the responses and the parts of the plan the row matches, then the lowest
# authority it accepts. Typed once for each profile that has the rows.
expected_always := {
	"travel": [closure_row, evacuation_row, do_not_travel_row],
	"camping": [closure_row, evacuation_row, do_not_travel_row],
	"event": [closure_row, evacuation_row, do_not_travel_row],
}

closure_row := [
	"closure",
	["closure"],
	["Shelter", "Evacuate", "Prepare", "Execute", "Avoid", "Monitor", "Assess", "None"],
	["destination"],
	2,
]

evacuation_row := [
	"evacuation",
	["alert", "advisory", "closure", "incident"],
	["Evacuate"],
	["destination", "ingress", "egress"],
	2,
]

do_not_travel_row := ["do-not-travel", ["advisory"], ["Avoid"], ["destination"], 2]

test_each_threshold_cell_is_as_expected[note] if {
	some profile, cells in expected_thresholds
	some cell, expected in cells
	note := sprintf("%s/%s", [profile, cell])
	profiles[profile].thresholds[cell] == expected
}

test_what_always_blocks_is_as_expected[profile] if {
	some profile, expected in expected_always
	actual := [[row.name, row.kinds, row.responses, row.meets, row.min_tier] |
		some row in profiles[profile].thresholds.always
	]
	actual == expected
}

# ---- The tables and the vocabulary agree ------------------------------------------
#
# These read the shipped tables. They hold whatever the values are.

# A closure blocks unless it says the closure has ended. A response added to
# the vocabulary must be placed on one side or the other: this fails until
# it is. The rows are picked out by name, so their number is stated.
test_a_closure_row_names_every_response_but_all_clear if {
	rows := [row |
		some profile, _ in expected_always
		some row in profiles[profile].thresholds.always
		row.name == "closure"
	]
	count(rows) == 3
	every_response := {response | some response in data.langchain_cloud.vocabulary.responses}
	every row in rows {
		{response | some response in row.responses} == every_response - {"AllClear"}
	}
}

# A row that names a kind, a response or a part of the plan the vocabulary
# does not have could never match.
test_every_row_uses_names_the_vocabulary_has[note] if {
	vocabulary := data.langchain_cloud.vocabulary
	some profile, _ in expected_always
	some row in profiles[profile].thresholds.always
	note := sprintf("%s/%s", [profile, row.name])
	{kind | some kind in row.kinds} - {kind | some kind in vocabulary.kinds} == set()
	{response | some response in row.responses} - {response | some response in vocabulary.responses} == set()
	{part | some part in row.meets} - {part | some part in vocabulary.meets} == set()
}

# The rule a row names must be one name, so its rows have distinct names.
test_the_rows_of_a_profile_have_distinct_names[profile] if {
	some profile, _ in expected_always
	rows := profiles[profile].thresholds.always
	count({row.name | some row in rows}) == count(rows)
}
