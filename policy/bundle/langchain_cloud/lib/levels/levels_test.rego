package langchain_cloud.lib.levels_test

import data.langchain_cloud.lib.levels

# The order of each scale, lowest first, written out by hand. These tests do
# not read data.langchain_cloud.scales: they are a second statement of the
# order, so a change to the data breaks them (ADR 0040). cells_test.rego
# checks that this table and the data name the same levels.
expected_order := {
	"severity": ["Minor", "Moderate", "Severe", "Extreme"],
	"certainty": ["Unlikely", "Possible", "Likely", "Observed"],
	"urgency": ["Past", "Future", "Expected", "Immediate"],
}

# Levels that must never be placed, for every scale.
unplaceable := ["Unknown", "", "severe", "Catastrophic", 3, null]

no_level := [{"headline": "no level at all"}]

expected_set(true) := {0}

expected_set(false) := set()

test_rank_is_the_position_in_the_order[note] if {
	some scale, order in expected_order
	some position, level in order
	note := sprintf("%s/%s", [scale, level])
	levels.rank(scale, level) == position
}

test_every_pair_is_met_or_below[note] if {
	some scale, order in expected_order
	some t, threshold in order
	some l, level in order
	note := sprintf("%s/%s against %s", [scale, level, threshold])
	records := [{scale: level}]
	levels.meets(records, scale, threshold) == expected_set(l >= t)
	levels.below(records, scale, threshold) == expected_set(l < t)
	levels.ranked(records, scale) == {0}
	levels.unranked(records, scale) == set()
}

test_an_unplaceable_level_is_never_met_and_never_below[note] if {
	some scale, order in expected_order
	some threshold in order
	some level in unplaceable
	note := sprintf("%s/%v against %s", [scale, level, threshold])
	records := [{scale: level}]
	levels.meets(records, scale, threshold) == set()
	levels.below(records, scale, threshold) == set()
	levels.unranked(records, scale) == {0}
}

test_a_record_with_no_level_is_unranked[note] if {
	some scale, order in expected_order
	some threshold in order
	note := sprintf("%s against %s", [scale, threshold])
	levels.meets(no_level, scale, threshold) == set()
	levels.below(no_level, scale, threshold) == set()
	levels.unranked(no_level, scale) == {0}
}

test_a_level_from_another_scale_is_unranked if {
	records := [{"severity": "Likely"}, {"certainty": "Severe"}]
	levels.unranked(records, "severity") == {0, 1}
	levels.unranked(records, "certainty") == {0, 1}
}

test_a_threshold_outside_the_scale_places_nothing if {
	records := [{"severity": "Extreme"}, {"severity": "Minor"}]
	levels.meets(records, "severity", "Unknown") == set()
	levels.below(records, "severity", "Unknown") == set()
	levels.ranked(records, "severity") == {0, 1}
}

test_a_scale_that_does_not_exist_places_nothing if {
	records := [{"danger": "Extreme"}]
	levels.meets(records, "danger", "Extreme") == set()
	levels.unranked(records, "danger") == {0}
}

test_mixed_records_split_three_ways if {
	records := [
		{"severity": "Extreme"},
		{"severity": "Unknown"},
		{"severity": "Minor"},
		{"severity": "Severe"},
		{},
	]
	levels.meets(records, "severity", "Severe") == {0, 3}
	levels.below(records, "severity", "Severe") == {2}
	levels.unranked(records, "severity") == {1, 4}
}

test_no_records_gives_empty_sets if {
	levels.meets([], "severity", "Minor") == set()
	levels.below([], "severity", "Minor") == set()
	levels.unranked([], "severity") == set()
}
