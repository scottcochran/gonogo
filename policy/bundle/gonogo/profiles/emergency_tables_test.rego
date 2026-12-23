package gonogo.profiles_test

import data.gonogo.profiles
import data.gonogo.registry

# Every cell of every profile's emergency table, written out a second time
# (ADR 0040). A facility is [required, max_distance_km, min_tier]. The tests
# do not take their expected values from the data, so a change to a table
# breaks them and must be made here in the same commit. cells_test.rego
# checks that this table and the data name the same cells.
expected_emergency := {
	"travel": {
		"alternate": true,
		"shared_ends_km": 5,
		"hospital": [true, 100, 2],
		"shelter": [false, 50, 4],
		"station": [false, 50, 4],
		"check_in_max_gap_hours": 24,
	},
	"camping": {
		"alternate": true,
		"shared_ends_km": 5,
		"hospital": [true, 150, 2],
		"shelter": [false, 100, 4],
		"station": [false, 100, 4],
		"check_in_max_gap_hours": 12,
	},
	"event": {
		"alternate": true,
		"shared_ends_km": 5,
		"hospital": [true, 30, 2],
		"shelter": [false, 30, 4],
		"station": [false, 15, 4],
		"check_in_max_gap_hours": 12,
	},
	"mission": {
		"alternate": true,
		"shared_ends_km": 5,
		"hospital": [true, 150, 2],
		"shelter": [false, 100, 4],
		"station": [false, 100, 4],
		"check_in_max_gap_hours": 6,
	},
	"emergency-response": {
		"alternate": true,
		"shared_ends_km": 5,
		"hospital": [true, 150, 2],
		"shelter": [false, 100, 4],
		"station": [false, 100, 4],
		"check_in_max_gap_hours": 4,
	},
}

test_each_emergency_cell_is_as_expected[note] if {
	some profile, cells in expected_emergency
	some cell, expected in cells
	note := sprintf("%s/%s", [profile, cell])
	actual_emergency(profile)[cell] == expected
}

# A profile's emergency table, in the shape of the table above.
actual_emergency(profile) := {
	"alternate": table.egress.alternate,
	"shared_ends_km": table.egress.shared_ends_km,
	"hospital": facility_row(table.facilities.hospital),
	"shelter": facility_row(table.facilities.shelter),
	"station": facility_row(table.facilities.station),
	"check_in_max_gap_hours": table.check_in_max_gap_hours,
} if {
	table := profiles[profile].emergency
}

facility_row(row) := [row.required, row.max_distance_km, row.min_tier]

# ---- The tables and the registry agree --------------------------------------------
#
# These read the shipped tables. They hold whatever the values are.

# A kind that no source can supply with the authority its row asks for could
# never be found, and a required one would fail every plan.
test_every_kind_of_facility_has_a_source_that_can_supply_it[note] if {
	some profile, table in profiles
	some kind, row in table.emergency.facilities
	note := sprintf("%s/%s", [profile, kind])
	suppliers := {id |
		some id, entry in registry.sources
		kind in entry.facilities
		entry.link_only == false
		entry.tier <= row.min_tier
	}
	count(suppliers) > 0
}
