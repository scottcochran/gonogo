package langchain_cloud.emergency_test

import data.langchain_cloud.emergency
import data.langchain_cloud.numbers_test

now := "2026-07-01T12:00:00Z"

# A window of one day, opening a day from now.
window := {"start": "2026-07-02T12:00:00Z", "end": "2026-07-03T12:00:00Z"}

profile_names := ["travel", "camping", "event", "mission", "emergency-response"]

not_judged := {
	"complete": false,
	"rules": ["emergency.default"],
	"egress_lost": false,
	"missing": [],
	"absent": [],
	"numbers": [],
	"instructions": [],
}

us_numbers := [{"service": "Emergency services", "number": "911", "country": "US"}]

unknown_numbers := [
	{"service": "Emergency services", "number": "112"},
	{"service": "Emergency services", "number": "911"},
]

call_first := {
	"key": "call-first",
	"text": "In an emergency, contact the emergency services first. Do not wait for this app.",
}

place_unknown := {
	"key": "place-unknown",
	# regal ignore:line-length
	"text": "The country is not known, so its emergency number is not known. 112 reaches the emergency services from most mobile phones, and 911 does in North America.",
}

coverage_gaps := {
	"key": "coverage-gaps",
	"text": "A source reports places on this plan with no phone coverage. They are shown on the map.",
}

coverage_unknown := {
	"key": "coverage-unknown",
	"text": "Phone coverage on this plan is not known. Do not count on a phone working.",
}

tell_someone := {
	"key": "tell-someone",
	# regal ignore:line-length
	"text": "Tell someone who is not going where you will be and when you will check in. Agree what they will do if you do not.",
}

# ---- Building an input -------------------------------------------------------------

primary := {"role": "primary", "lost": false}

alternate := {"role": "alternate", "lost": false, "independent": true}

hospital := {"kind": "hospital", "distance_m": 10000, "source": "us-cms-hospitals", "fetched": now}

shelter := {"kind": "shelter", "distance_m": 5000, "source": "us-fema-open-shelters", "fetched": now}

station := {"kind": "station", "distance_m": 2000, "source": "us-usgs-structures", "fetched": now}

# A check-in every four hours, the shortest gap any profile allows, with the
# last at the window's end.
every_four_hours := [
	"2026-07-02T16:00:00Z",
	"2026-07-02T20:00:00Z",
	"2026-07-03T00:00:00Z",
	"2026-07-03T04:00:00Z",
	"2026-07-03T08:00:00Z",
	"2026-07-03T12:00:00Z",
]

# Every part of a plan but its profile and its place, all in order.
parts_in_order := {
	"now": now,
	"envelope": {"window": window},
	"routes": {"egress": [primary, alternate]},
	"facilities": [hospital, shelter, station],
	"communications": {"gaps_reported": false},
	"check_ins": every_four_hours,
}

# A plan in the United States with every part in place.
good(profile) := good_at(profile, {"country": "US"})

# The same plan, somewhere else.
good_at(profile, place) := object.union(parts_in_order, {"profile": profile, "place": place})

# The same, with some parts replaced. A list is replaced whole. An object is
# merged with the one it replaces, so this cannot take a key away: good_at
# does that for the place.
changed(profile, parts) := object.union(good(profile), parts)

complete_plan := {
	"complete": true,
	"rules": ["emergency.complete"],
	"egress_lost": false,
	"missing": [],
	"absent": [],
	"numbers": us_numbers,
	"instructions": [call_first, coverage_unknown, tell_someone],
}

# What an incomplete plan in the United States answers.
incomplete(missing, absent, egress_lost) := object.union(complete_plan, {
	"complete": false,
	"rules": ["emergency.incomplete"],
	"egress_lost": egress_lost,
	"missing": missing,
	"absent": absent,
})

# ---- Golden cases ------------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.emergency) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.emergency
	decision := emergency.decision with input as fixture.input
	decision == fixture.decision
}

# ---- Not judged --------------------------------------------------------------------

test_an_input_that_cannot_be_judged_is_not_complete[note] if {
	some note, given in {
		"nothing": {},
		"a profile the table does not have": changed("holiday", {}),
		"a profile that is not a word": changed(7, {}),
		"a time with no zone": changed("travel", {"now": "2026-07-01T12:00:00"}),
		"a time that is not text": changed("travel", {"now": 1782907200}),
	}
	decision := emergency.decision with input as given
	decision == not_judged
}

test_with_no_parts_to_check_nothing_is_complete if {
	decision := emergency.decision with input as good("travel")
		with data.langchain_cloud.vocabulary.emergency_elements as []
	decision == not_judged
}

# ---- A complete plan ----------------------------------------------------------------

test_a_plan_with_every_part_is_complete[profile] if {
	some profile in profile_names
	decision := emergency.decision with input as good(profile)
	decision == complete_plan
}

# ---- The ways out -------------------------------------------------------------------

egress_cases := {
	"no way out found": [[], ["egress-primary", "egress-alternate"], false],
	"only the primary": [[primary], ["egress-alternate"], false],
	"only an alternate": [[alternate], ["egress-primary"], false],
	"the primary is lost": [[{"role": "primary", "lost": true}, alternate], ["egress-primary"], false],
	"the alternate is lost": [
		[primary, {"role": "alternate", "lost": true, "independent": true}],
		["egress-alternate"], false,
	],
	"every way out is lost": [
		[{"role": "primary", "lost": true}, {"role": "alternate", "lost": true, "independent": true}],
		["egress-primary", "egress-alternate"], true,
	],
	"the only way out is lost": [[{"role": "primary", "lost": true}], ["egress-primary", "egress-alternate"], true],
	"three ways out, all lost": [
		[
			{"role": "primary", "lost": true},
			{"role": "alternate", "lost": true, "independent": true},
			{"role": "alternate", "lost": true, "independent": false},
		],
		["egress-primary", "egress-alternate"], true,
	],
	"three ways out, one alternate open": [
		[
			{"role": "primary", "lost": true},
			{"role": "alternate", "lost": true, "independent": true},
			alternate,
		],
		["egress-primary"], false,
	],
	"the alternate depends on the primary": [
		[primary, {"role": "alternate", "lost": false, "independent": false}],
		["egress-alternate"], false,
	],
	"the alternate is not marked": [[primary, {"role": "alternate", "lost": false}], ["egress-alternate"], false],
	"the mark is a word": [
		[primary, {"role": "alternate", "lost": false, "independent": "yes"}],
		["egress-alternate"], false,
	],
	"the primary is not said to be open": [[{"role": "primary"}, alternate], ["egress-primary"], false],
	"lost is a word": [[{"role": "primary", "lost": "no"}, alternate], ["egress-primary"], false],
	"a role this policy does not know": [
		[{"role": "main", "lost": false}, alternate],
		["egress-primary"], false,
	],
	"two primaries, one lost": [[primary, {"role": "primary", "lost": true}, alternate], [], false],
	"the routes are not a list": ["by road", ["egress-primary", "egress-alternate"], false],
}

test_the_ways_out_are_judged_from_what_code_reports[note] if {
	some note, [routes, missing, egress_lost] in egress_cases
	decision := emergency.decision with input as changed("camping", {"routes": {"egress": routes}})
	decision.missing == missing
	decision.egress_lost == egress_lost
	complete := count(missing) == 0
	decision.complete == complete
}

test_with_no_routes_at_all_both_ways_out_are_missing if {
	given := {
		"now": now,
		"profile": "travel",
		"place": {"country": "US"},
		"envelope": {"window": window},
		"facilities": [hospital, shelter, station],
		"communications": {"gaps_reported": false},
		"check_ins": every_four_hours,
	}
	decision := emergency.decision with input as given
	decision == incomplete(["egress-primary", "egress-alternate"], [], false)
}

both_lost := [{"role": "primary", "lost": true}, {"role": "alternate", "lost": true, "independent": true}]

# Every way out lost is never a complete plan, for any profile.
test_a_plan_with_every_way_out_lost_is_never_complete[profile] if {
	some profile in profile_names
	decision := emergency.decision with input as changed(profile, {"routes": {"egress": both_lost}})
	decision == incomplete(["egress-primary", "egress-alternate"], [], true)
}

# ---- Numbers and fixed text --------------------------------------------------------------

# The expected numbers come from the table typed out in numbers_test.rego.
test_the_numbers_are_those_of_the_places_country[country] if {
	some country, expected in numbers_test.expected_countries
	decision := emergency.decision with input as changed("travel", {"place": {"country": country}})
	decision.numbers == [entry |
		some [service, number] in expected
		entry := {"service": service, "number": number, "country": country}
	]
	decision.instructions == [call_first, coverage_unknown, tell_someone]
	decision.complete == true
}

# A place that is not known still gets numbers, and is told why they are
# not the country's own. The plan is still complete.
test_an_unknown_place_gets_the_numbers_for_anywhere[note] if {
	some note, place in {
		"no country": {},
		"a country that is not listed": {"country": "FR"},
		"lower case": {"country": "us"},
		"a number": {"country": 840},
		"null": {"country": null},
	}
	decision := emergency.decision with input as good_at("travel", place)
	decision == object.union(complete_plan, {
		"numbers": unknown_numbers,
		"instructions": [call_first, place_unknown, coverage_unknown, tell_someone],
	})
}

test_with_no_place_at_all_the_numbers_are_those_for_anywhere if {
	given := {
		"now": now,
		"profile": "travel",
		"envelope": {"window": window},
		"routes": {"egress": [primary, alternate]},
		"facilities": [hospital, shelter, station],
		"communications": {"gaps_reported": false},
		"check_ins": every_four_hours,
	}
	decision := emergency.decision with input as given
	decision.numbers == unknown_numbers
	decision.complete == true
}

test_coverage_is_unknown_unless_a_source_reports_gaps[note] if {
	some note, [communications, sentence] in {
		"gaps reported": [{"gaps_reported": true}, coverage_gaps],
		"none reported": [{"gaps_reported": false}, coverage_unknown],
		"not said": [{"gaps_reported": null}, coverage_unknown],
		"a word": [{"gaps_reported": "yes"}, coverage_unknown],
		"null": [null, coverage_unknown],
	}
	decision := emergency.decision with input as changed("travel", {"communications": communications})
	decision == object.union(complete_plan, {"instructions": [call_first, sentence, tell_someone]})
}

# An incomplete plan carries its numbers and sentences all the same: the
# plan is delivered whatever the verdict (ADR 0031).
test_an_incomplete_plan_still_carries_numbers_and_sentences if {
	decision := emergency.decision with input as {"now": now, "profile": "travel"}
	decision == {
		"complete": false,
		"rules": ["emergency.incomplete"],
		"egress_lost": false,
		"missing": ["egress-primary", "egress-alternate", "hospital", "check-ins"],
		"absent": ["shelter", "station"],
		"numbers": unknown_numbers,
		"instructions": [call_first, place_unknown, coverage_unknown, tell_someone],
	}
}
