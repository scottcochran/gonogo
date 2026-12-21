package gonogo.baselines_test

import data.gonogo.baselines
import data.gonogo.scales
import data.gonogo.vocabulary

# The baselines table (ADR 0025), written out a second time (ADR 0040). A
# change to the data breaks these, and is made here in the same commit. A
# band is [least years, severity, certainty].
expected_baselines := {
	"Fire": {
		"numbers": {"years": 20, "widen_weeks": 4, "min_acres": 300},
		"bands": [[10, "Moderate", "Possible"], [4, "Minor", "Possible"], [1, "Minor", "Unlikely"]],
	},
	"Geo": {
		"numbers": {"years": 50, "widen_weeks": 26, "min_magnitude": 5},
		"bands": [[25, "Moderate", "Possible"], [10, "Minor", "Possible"], [1, "Minor", "Unlikely"]],
	},
	"Met": {
		"numbers": {"years": 20, "widen_weeks": 4},
		"bands": [[10, "Moderate", "Possible"], [4, "Minor", "Possible"], [1, "Minor", "Unlikely"]],
	},
}

test_each_row_has_exactly_these_numbers[category] if {
	some category, expected in expected_baselines
	baselines[category] == object.union(expected.numbers, {"bands": baselines[category].bands})
}

test_each_row_has_exactly_these_bands[category] if {
	some category, expected in expected_baselines
	[[band.min_years, band.severity, band.certainty] | some band in baselines[category].bands] == expected.bands
}

test_every_row_is_for_a_category_of_finding if {
	count(baselines) == 3
	every category, _ in baselines {
		category in vocabulary.categories
	}
}

# ---- What must hold whatever the numbers ---------------------------------------------

# A single year with an event is always said, and no band is out of reach.
test_the_bands_reach_from_one_year_to_all_of_them[category] if {
	some category, row in baselines
	least := [band.min_years | some band in row.bands]
	least[count(least) - 1] == 1
	least[0] <= row.years
}

# The first band reached is the one that applies, so they go down.
test_the_bands_go_down[category] if {
	some category, row in baselines
	least := {band.min_years | some band in row.bands}
	count(least) == count(row.bands)
	[band.min_years | some band in row.bands] == [years |
		some i, _ in row.bands
		years := sort(least)[(count(row.bands) - 1) - i]
	]
}

# More years with an event never give a lower level.
test_more_years_never_give_a_lower_level[note] if {
	some category, row in baselines
	some scale in ["severity", "certainty"]
	note := sprintf("%s/%s", [category, scale])
	ranks := [rank |
		some band in row.bands
		some rank, level in scales[scale].order
		level == band[scale]
	]
	count(ranks) == count(row.bands)
	sort(ranks) == [ranks[(count(ranks) - 1) - i] | some i, _ in ranks]
}

# The past is not a warning: ADR 0025 holds the certainty to Possible, and
# no profile blocks on Moderate.
test_no_band_reads_as_a_warning[category] if {
	some category, row in baselines
	{band.certainty | some band in row.bands} - {"Unlikely", "Possible"} == set()
	{band.severity | some band in row.bands} - {"Minor", "Moderate"} == set()
}

# Widening by more than half a year on each side would count a day twice.
test_no_window_is_wider_than_a_year[category] if {
	some category, row in baselines
	row.widen_weeks <= 26
}
