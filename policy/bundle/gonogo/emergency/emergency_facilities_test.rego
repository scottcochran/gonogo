package gonogo.emergency_test

import data.gonogo.emergency
import data.gonogo.profiles_test

# The builders, and the answers a plan is compared with, are in
# emergency_test.rego.

# ---- Facilities, over every row of the tables ------------------------------------------
#
# The rows come from the table typed out in emergency_tables_test.rego, never
# from the data.

kinds := ["hospital", "shelter", "station"]

others := {
	"hospital": [shelter, station],
	"shelter": [hospital, station],
	"station": [hospital, shelter],
}

# A source that lists the kind with the highest authority.
official := {
	"hospital": "us-usgs-structures",
	"shelter": "us-fema-open-shelters",
	"station": "us-usgs-structures",
}

facility_rows contains [profile, kind, row] if {
	some profile in profile_names
	some kind in kinds
	row := profiles_test.expected_emergency[profile][kind]
}

required_rows contains [profile, kind] if {
	some [profile, kind, row] in facility_rows
	row[0] == true
}

shown_rows contains [profile, kind] if {
	some [profile, kind, row] in facility_rows
	row[0] == false
}

# The rows above are picked out by a filter, so their counts are stated.
test_the_facility_rows_are_as_many_as_the_tables_hold if {
	count(facility_rows) == 15
	count(required_rows) == 5
	count(shown_rows) == 10
}

test_without_a_required_facility_the_plan_is_not_complete[note] if {
	some [profile, kind] in required_rows
	note := sprintf("%s/%s", [profile, kind])
	decision := emergency.decision with input as changed(profile, {"facilities": others[kind]})
	decision == incomplete([kind], [], false)
}

test_without_a_facility_that_is_not_required_it_is_shown_as_absent[note] if {
	some [profile, kind] in shown_rows
	note := sprintf("%s/%s", [profile, kind])
	decision := emergency.decision with input as changed(profile, {"facilities": others[kind]})
	decision == object.union(complete_plan, {"absent": [kind]})
}

# At the row's distance exactly a facility counts. One metre beyond, it
# does not.
test_a_facility_counts_up_to_its_rows_distance[note] if {
	some [profile, kind, row] in facility_rows
	note := sprintf("%s/%s", [profile, kind])
	metres := row[1] * 1000
	at := {"kind": kind, "distance_m": metres, "source": official[kind], "fetched": now}
	beyond := {"kind": kind, "distance_m": metres + 1, "source": official[kind], "fetched": now}

	near := emergency.decision with input as changed(profile, {"facilities": [at]})
	found_near := {kind} - ({part | some part in near.missing} | {part | some part in near.absent})
	found_near == {kind}

	far := emergency.decision with input as changed(profile, {"facilities": [beyond]})
	found_far := {kind} - ({part | some part in far.missing} | {part | some part in far.absent})
	found_far == set()
}

# For the travel profile a hospital may be 100 km away and must come from a
# list of tier 2 or better. A station may come from any tier.
hospital_cases := {
	"at 100 km": [{"kind": "hospital", "distance_m": 100000, "source": "us-usgs-structures", "fetched": now}, true],
	"at 100 km and a metre": [
		{"kind": "hospital", "distance_m": 100001, "source": "us-usgs-structures", "fetched": now},
		false,
	],
	"at no distance": [{"kind": "hospital", "distance_m": 0, "source": "us-usgs-structures", "fetched": now}, true],
	"a distance below nothing": [
		{"kind": "hospital", "distance_m": -1, "source": "us-usgs-structures", "fetched": now},
		false,
	],
	"a distance in words": [
		{"kind": "hospital", "distance_m": "near", "source": "us-usgs-structures", "fetched": now},
		false,
	],
	"a distance of null": [
		{"kind": "hospital", "distance_m": null, "source": "us-usgs-structures", "fetched": now},
		false,
	],
	"no distance": [{"kind": "hospital", "source": "us-usgs-structures", "fetched": now}, false],
	"a list 720 hours old": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-usgs-structures", "fetched": "2026-06-01T12:00:00Z"},
		true,
	],
	"a list 720 hours and a second old": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-usgs-structures", "fetched": "2026-06-01T11:59:59Z"},
		false,
	],
	"a list fetched a second after now": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-usgs-structures", "fetched": "2026-07-01T12:00:01Z"},
		false,
	],
	"a time that does not parse": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-usgs-structures", "fetched": "last month"},
		false,
	],
	"no time": [{"kind": "hospital", "distance_m": 10000, "source": "us-usgs-structures"}, false],
	"from the unofficial list": [
		{"kind": "hospital", "distance_m": 10000, "source": "osm-facilities", "fetched": now},
		false,
	],
	"from a source that lists no hospitals": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-fema-open-shelters", "fetched": now},
		false,
	],
	"from a source that lists no facilities": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-nws-alerts", "fetched": now},
		false,
	],
	"from a source the registry does not have": [
		{"kind": "hospital", "distance_m": 10000, "source": "us-made-up", "fetched": now},
		false,
	],
	"from no source": [{"kind": "hospital", "distance_m": 10000, "fetched": now}, false],
}

test_a_hospital_counts_only_when_every_fact_holds[note] if {
	some note, [facility, counts] in hospital_cases
	decision := emergency.decision with input as changed("travel", {"facilities": [facility, shelter, station]})
	decision.complete == counts
	decision.missing == missing_when[counts]
}

missing_when := {
	true: [],
	false: ["hospital"],
}

# A second hospital that counts makes up for one that does not.
test_one_facility_of_a_kind_that_counts_is_enough if {
	too_far := {"kind": "hospital", "distance_m": 900000, "source": "us-usgs-structures", "fetched": now}
	decision := emergency.decision with input as changed("travel", {"facilities": [too_far, hospital, shelter, station]})
	decision == complete_plan
}

# The unofficial list counts where the row allows any tier. An open shelter
# list is stale after six hours.
test_authority_and_age_are_those_of_the_row_and_the_source[note] if {
	some note, [facility, absent] in {
		"a station from the unofficial list": [
			{"kind": "station", "distance_m": 2000, "source": "osm-facilities", "fetched": now},
			["shelter"],
		],
		"a shelter list six hours old": [
			{"kind": "shelter", "distance_m": 5000, "source": "us-fema-open-shelters", "fetched": "2026-07-01T06:00:00Z"},
			["station"],
		],
		"a shelter list six hours and a second old": [
			{"kind": "shelter", "distance_m": 5000, "source": "us-fema-open-shelters", "fetched": "2026-07-01T05:59:59Z"},
			["shelter", "station"],
		],
		"a kind this policy does not know": [
			{"kind": "pharmacy", "distance_m": 100, "source": "osm-facilities", "fetched": now},
			["shelter", "station"],
		],
	}
	decision := emergency.decision with input as changed("travel", {"facilities": [hospital, facility]})
	decision == object.union(complete_plan, {"absent": absent})
}

test_facilities_that_are_missing_or_not_a_list_count_for_nothing[note] if {
	some note, facilities in {
		"none": [],
		"a word": "the county hospital",
		"null": null,
	}
	decision := emergency.decision with input as changed("travel", {"facilities": facilities})
	decision == incomplete(["hospital"], ["shelter", "station"], false)
}
