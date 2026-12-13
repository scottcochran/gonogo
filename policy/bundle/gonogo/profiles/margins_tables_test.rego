package gonogo.profiles_test

import data.gonogo.profiles

# Every cell of every profile's margins table and limits table, written out
# a second time (ADR 0040). A mode is [corridor_width_km, delay_hours, speed_kmh]. The
# tests do not take their expected values from the data, so a change to a
# table breaks them and must be made here in the same commit. cells_test.rego
# checks that these tables and the data name the same cells.
expected_margins := {
	"travel": {
		"destination_radius_km": 25,
		"slack_before_hours": 6,
		"slack_after_hours": 12,
		"drive": [10, 3, 40],
		"cycle": [5, 4, 10],
		"walk": [2, 4, 3],
	},
	"camping": {
		"destination_radius_km": 30,
		"slack_before_hours": 12,
		"slack_after_hours": 24,
		"drive": [10, 4, 40],
		"cycle": [5, 6, 10],
		"walk": [5, 8, 3],
	},
	"event": {
		"destination_radius_km": 5,
		"slack_before_hours": 3,
		"slack_after_hours": 6,
		"drive": [5, 2, 40],
		"cycle": [2, 2, 10],
		"walk": [1, 1, 3],
	},
	"mission": {
		"destination_radius_km": 30,
		"slack_before_hours": 12,
		"slack_after_hours": 24,
		"drive": [15, 6, 40],
		"cycle": [10, 6, 10],
		"walk": [5, 8, 3],
	},
	"emergency-response": {
		"destination_radius_km": 50,
		"slack_before_hours": 6,
		"slack_after_hours": 24,
		"drive": [20, 6, 40],
		"cycle": [10, 6, 10],
		"walk": [5, 8, 3],
	},
}

# The largest envelope each profile is assessed for.
expected_envelope_limits := {
	"travel": {"max_area_km2": 50000, "max_duration_hours": 504},
	"camping": {"max_area_km2": 20000, "max_duration_hours": 336},
	"event": {"max_area_km2": 5000, "max_duration_hours": 96},
	"mission": {"max_area_km2": 50000, "max_duration_hours": 336},
	"emergency-response": {"max_area_km2": 50000, "max_duration_hours": 168},
}

test_each_margin_cell_is_as_expected[note] if {
	some profile, cells in expected_margins
	some cell, expected in cells
	note := sprintf("%s/%s", [profile, cell])
	actual_margins(profile)[cell] == expected
}

# A profile's margins table, in the shape of the table above.
actual_margins(profile) := {
	"destination_radius_km": table.destination_radius_km,
	"slack_before_hours": table.slack_before_hours,
	"slack_after_hours": table.slack_after_hours,
	"drive": [table.modes.drive.corridor_width_km, table.modes.drive.delay_hours, table.modes.drive.speed_kmh],
	"cycle": [table.modes.cycle.corridor_width_km, table.modes.cycle.delay_hours, table.modes.cycle.speed_kmh],
	"walk": [table.modes.walk.corridor_width_km, table.modes.walk.delay_hours, table.modes.walk.speed_kmh],
} if {
	table := profiles[profile].margins
}

test_each_envelope_limit_is_as_expected[note] if {
	some profile, cells in expected_envelope_limits
	some cell, expected in cells
	note := sprintf("%s/%s", [profile, cell])
	profiles[profile].limits.envelope[cell] == expected
}

# A city event gets the narrowest margins and the smallest envelope
# (ADR 0017).
test_an_event_looks_least_far if {
	others := object.keys(expected_margins) - {"event"}
	count(others) == 4
	every profile in others {
		expected_margins.event.destination_radius_km < expected_margins[profile].destination_radius_km
		expected_envelope_limits.event.max_area_km2 < expected_envelope_limits[profile].max_area_km2
	}
}

# The widest envelope the margins can add to a plan still fits the limit on
# its duration with room for the stay: the slack and both delays come to
# less than the limit.
test_the_margins_alone_do_not_fill_the_duration_limit[note] if {
	some profile, cells in expected_margins
	some mode in ["drive", "cycle", "walk"]
	note := sprintf("%s/%s", [profile, mode])
	added := (cells.slack_before_hours + cells.slack_after_hours) + (2 * cells[mode][1])
	added < expected_envelope_limits[profile].max_duration_hours
}
