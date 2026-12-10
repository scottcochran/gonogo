package langchain_cloud.emergency_test

import data.langchain_cloud.emergency

# Rules the shipped tables cannot show.
#
# Every shipped profile requires an alternate way out and a hospital, and no
# other facility. The rules must hold for other tables too, so each test
# here swaps in a table of its own. The builders are in emergency_test.rego.

facility_row(required, max_distance_km, min_tier) := {
	"required": required,
	"max_distance_km": max_distance_km,
	"min_tier": min_tier,
}

tables(alternate, hospital_row, shelter_row, station_row, gap) := {"travel": {"emergency": {
	"egress": {"alternate": alternate},
	"facilities": {"hospital": hospital_row, "shelter": shelter_row, "station": station_row},
	"check_in_max_gap_hours": gap,
}}}

shown := facility_row(false, 50, 4)

test_a_profile_may_not_require_an_alternate if {
	decision := emergency.decision with input as changed("travel", {"routes": {"egress": [primary]}})
		with data.langchain_cloud.profiles as tables(false, facility_row(true, 100, 2), shown, shown, 24)
	decision == complete_plan
}

# With no alternate required, the one way out lost is still every way out
# lost.
test_the_only_way_out_lost_is_every_way_out_lost if {
	only_way_out := {"routes": {"egress": [{"role": "primary", "lost": true}]}}
	decision := emergency.decision with input as changed("travel", only_way_out)
		with data.langchain_cloud.profiles as tables(false, facility_row(true, 100, 2), shown, shown, 24)
	decision == incomplete(["egress-primary"], [], true)
}

test_a_profile_may_require_any_kind_of_facility if {
	decision := emergency.decision with input as changed("travel", {"facilities": [hospital]})
		with data.langchain_cloud.profiles as tables(
			true,
			facility_row(false, 100, 2),
			facility_row(true, 50, 2),
			facility_row(true, 50, 2),
			24,
		)
	decision == incomplete(["shelter", "station"], [], false)
}

test_a_profile_may_require_no_facility if {
	decision := emergency.decision with input as changed("travel", {"facilities": []})
		with data.langchain_cloud.profiles as tables(true, shown, shown, shown, 24)
	decision == object.union(complete_plan, {"absent": ["hospital", "shelter", "station"]})
}

# A table with no row for a kind cannot waive it, and nothing can be found
# for it, so it is missing.
test_a_kind_with_no_row_is_missing if {
	decision := emergency.decision with input as good("travel")
		with data.langchain_cloud.profiles as {"travel": {"emergency": {
			"egress": {"alternate": true},
			"facilities": {"hospital": facility_row(true, 100, 2), "shelter": shown},
			"check_in_max_gap_hours": 24,
		}}}
	decision == incomplete(["station"], [], false)
}

# A part the vocabulary names and no rule knows is always missing.
test_a_part_no_rule_knows_is_always_missing if {
	decision := emergency.decision with input as good("travel")
		with data.langchain_cloud.vocabulary.emergency_elements as ["egress-primary", "radio", "numbers"]
	decision == incomplete(["radio"], [], false)
}

# A source that is listed for the user to check by hand supplies nothing,
# whatever it lists.
test_a_link_only_source_supplies_no_facility if {
	decision := emergency.decision with input as changed("travel", {"facilities": [hospital]})
		with data.langchain_cloud.registry.sources as {"us-cms-hospitals": {
			"tier": 1,
			"domains": [],
			"facilities": ["hospital"],
			"max_age_hours": 720,
			"link_only": true,
		}}
	decision == incomplete(["hospital"], ["shelter", "station"], false)
}

test_with_no_numbers_for_anywhere_an_unknown_place_has_none if {
	decision := emergency.decision with input as good_at("travel", {})
		with data.langchain_cloud.numbers.unknown as []
	decision == {
		"complete": false,
		"rules": ["emergency.incomplete"],
		"egress_lost": false,
		"missing": ["numbers"],
		"absent": [],
		"numbers": [],
		"instructions": [call_first, place_unknown, coverage_unknown, tell_someone],
	}
}

# A sentence the rules choose and the text table lacks: the plan cannot be
# complete, and nothing says it is merely incomplete either.
test_a_sentence_missing_from_the_text_table_leaves_the_default if {
	decision := emergency.decision with input as good("travel")
		with data.langchain_cloud.text.emergency as [call_first, coverage_unknown]
	decision == not_judged
}

test_a_sentence_no_rule_chooses_is_left_out if {
	extra := {"key": "bring-water", "text": "Bring water."}
	decision := emergency.decision with input as good("travel")
		with data.langchain_cloud.text.emergency as [extra, tell_someone, call_first, coverage_unknown]
	decision == object.union(complete_plan, {"instructions": [tell_someone, call_first, coverage_unknown]})
}
