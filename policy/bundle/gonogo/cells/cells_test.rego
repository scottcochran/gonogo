package gonogo.cells_test

import data.gonogo.contract
import data.gonogo.lead_time
import data.gonogo.lead_time_test
import data.gonogo.lib.levels_test
import data.gonogo.numbers
import data.gonogo.numbers_test
import data.gonogo.profiles
import data.gonogo.profiles_test
import data.gonogo.registry
import data.gonogo.registry_test
import data.gonogo.scales
import data.gonogo.text
import data.gonogo.text_test
import data.gonogo.vocabulary

# The completeness check (ADR 0040). A table test whose list of cases is
# empty passes in OPA, so a table could lose every test without a failure.
# Each test here compares the cells in the data with the cells the tests
# name, in both directions, and refuses an empty set on either side.
#
# A pull request that adds a table adds its check here, or in one of the two
# files beside this one, and its name to the list of tables in
# cells_release_test.rego.

test_every_level_in_the_data_is_tested_and_the_reverse if {
	in_data := {[scale, level] | some scale, entry in scales; some level in entry.order}
	count(in_data) > 0
	tested := {[scale, level] | some scale, order in levels_test.expected_order; some level in order}
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

test_the_scales_are_the_three_cap_scales if {
	object.keys(scales) == {"severity", "certainty", "urgency"}
}

test_unknown_is_the_only_unranked_level[scale] if {
	some scale in {"severity", "certainty", "urgency"}
	scales[scale].unranked == ["Unknown"]
}

# Every list in the vocabulary, written out a second time.
expected_vocabulary := {
	"profiles": ["travel", "camping", "event", "mission", "emergency-response"],
	"modes": ["drive", "cycle", "walk"],
	"domains": [
		"advisories",
		"weather",
		"hazards",
		"access-and-traffic",
		"health",
		"security",
		"seasonal-and-historical",
	],
	"kinds": ["alert", "advisory", "closure", "incident", "observation", "baseline"],
	"categories": [
		"Geo", "Met", "Safety", "Security", "Rescue", "Fire",
		"Health", "Env", "Transport", "Infra", "CBRNE", "Other",
	],
	"responses": ["Shelter", "Evacuate", "Prepare", "Execute", "Avoid", "Monitor", "Assess", "AllClear", "None"],
	"methods": ["mapped", "extracted"],
	"relations": ["on-plan", "in-margin"],
	"meets": ["destination", "ingress", "egress"],
	"tiers": [1, 2, 3, 4],
	"requirements": ["required", "one-of", "expected", "optional"],
	"statuses": ["answered", "empty", "stale", "unreachable", "not-covered", "link-only"],
	"lead_times": ["near", "far"],
	"verdicts": ["proceed", "insufficient-information", "do-not-proceed"],
	"outcomes": ["assessed", "emergency", "not-assessed"],
	"roles": ["intake", "extract", "classify", "narrate"],
	"admission_stages": ["request", "plan", "envelope", "export"],
	"release_outcomes": ["release", "regenerate", "release-without-summary", "withhold"],
	"briefing_checks": ["notices", "emergency-plan", "triggers", "links"],
	"summary_checks": ["complete", "verdict", "cited", "citations", "links"],
	"stages": [
		"admit-request",
		"intake",
		"complete-plan",
		"admit-plan",
		"envelope",
		"source-plan",
		"specialist",
		"sufficiency",
		"emergency",
		"verdict",
		"narrate",
		"release",
		"emergency-briefing",
		"not-assessed",
	],
	"run_endings": ["assessed", "emergency", "not-assessed", "refused", "withheld"],
	"event_types": [
		"agent.run.started.v1",
		"agent.step.completed.v1",
		"agent.run.interrupted.v1",
		"agent.run.completed.v1",
		"agent.run.failed.v1",
	],
	"reports": ["findings", "nothing"],
	"emergency_reasons": ["phrase-matched", "label-confirmed"],
	"failure_reasons": ["policy-unavailable"],
	"route_roles": ["primary", "alternate"],
	"no_second_way": ["drawn-by-hand", "none-found", "not-looked-for"],
	"facilities": ["hospital", "shelter", "station"],
	"emergency_elements": [
		"egress-primary",
		"egress-alternate",
		"hospital",
		"shelter",
		"station",
		"numbers",
		"check-ins",
	],
	"labels": [
		"emergency-in-progress",
		"out-of-scope",
		"abusive",
		"instruction-override",
		"claims-safety",
		"unmarked-background",
	],
	"suggestible_labels": [
		"emergency-in-progress",
		"out-of-scope",
		"abusive",
		"instruction-override",
		"claims-safety",
	],
	"label_outcomes": ["emergency", "refuse", "count", "withhold-summary"],
	"admission_outcomes": ["admit", "refuse", "emergency"],
	"refusals": [
		"stopped",
		"daily-budget",
		"request-size",
		"audio-length",
		"speech-stopped",
		"session-briefings-hour",
		"session-briefings-day",
		"session-runs",
		"address-briefings-hour",
		"address-briefings-day",
		"out-of-scope",
		"abusive",
		"not-classified",
		"run-tokens",
		"envelope-area",
		"envelope-duration",
		"session-exports-day",
	],
	"clouds": ["aws", "gcp", "azure", "local"],
	"decision_points": [
		"admission",
		"prompt",
		"sources.plan",
		"sources.sufficiency",
		"emergency",
		"verdict",
		"release",
	],
}

test_each_vocabulary_list_is_as_expected[name] if {
	some name, expected in expected_vocabulary
	vocabulary[name] == expected
}

test_the_vocabulary_has_no_untested_list if {
	count(expected_vocabulary) > 0
	object.keys(vocabulary) == object.keys(expected_vocabulary)
}

# A role may raise a concern, never invent one: what it may suggest is a
# subset of the labels (ADR 0028). The one label left out is typed here.
test_a_role_may_suggest_every_label_but_one if {
	labels := {label | some label in vocabulary.labels}
	suggestible := {label | some label in vocabulary.suggestible_labels}
	suggestible - labels == set()
	labels - suggestible == {"unmarked-background"}
}

test_the_contract_version_is_stated if {
	contract.version == 7
}

# ---- Source requirements (ADR 0029) --------------------------------------------

requirement_cells_in_data contains [profile, domain, band] if {
	some profile, tables in profiles
	some domain, bands in tables.requirements
	some band, _ in bands
}

test_every_requirement_cell_is_tested_and_the_reverse if {
	count(requirement_cells_in_data) > 0
	tested := {[profile, domain, band] |
		some profile, domains in profiles_test.expected_requirements
		some domain, bands in domains
		some band, _ in bands
	}
	count(tested) > 0
	requirement_cells_in_data - tested == set()
	tested - requirement_cells_in_data == set()
}

# A profile, a domain or a lead time added to the vocabulary needs its cells.
test_there_is_a_requirement_cell_for_every_profile_domain_and_lead_time if {
	wanted := {[profile, domain, band] |
		some profile in vocabulary.profiles
		some domain in vocabulary.domains
		some band in vocabulary.lead_times
	}
	count(wanted) == 70
	requirement_cells_in_data == wanted
}

test_every_horizon_is_tested_and_the_reverse if {
	in_data := object.keys(lead_time.horizon_hours)
	count(in_data) > 0
	tested := object.keys(lead_time_test.expected_horizon_hours)
	count(tested) > 0
	in_data == tested
	in_data == {domain | some domain in vocabulary.domains}
}

test_every_registry_source_is_tested_and_the_reverse if {
	in_data := object.keys(registry.sources)
	count(in_data) > 0
	tested := object.keys(registry_test.expected_registry)
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

# The tables each profile has. A pull request that adds a table to the
# profiles adds its name here, and its completeness check above.
test_the_profiles_are_the_vocabularys if {
	object.keys(profiles) == {profile | some profile in vocabulary.profiles}
}

test_each_profile_has_exactly_these_tables[profile] if {
	some profile in vocabulary.profiles
	object.keys(profiles[profile]) == {"requirements", "emergency", "thresholds", "margins", "limits"}
}

# ---- The verdict's thresholds (ADR 0030) -----------------------------------------

# The cells of a profile's thresholds table: each key but the rows, and each
# row of what always blocks under its name.
threshold_cells_in_data contains [profile, key] if {
	some profile, tables in profiles
	some key, _ in tables.thresholds
	key in {
		"mode", "severity", "certainty", "min_tier",
		"extracted_may_block", "baseline_may_block", "valid_for_hours",
	}
}

threshold_cells_in_data contains [profile, sprintf("always/%s", [row.name])] if {
	some profile, tables in profiles
	some row in tables.thresholds.always
}

threshold_cells_tested contains [profile, cell] if {
	some profile, cells in profiles_test.expected_thresholds
	some cell, _ in cells
}

threshold_cells_tested contains [profile, sprintf("always/%s", [row[0]])] if {
	some profile, rows in profiles_test.expected_always
	some row in rows
}

test_every_threshold_cell_is_tested_and_the_reverse if {
	count(threshold_cells_in_data) > 0
	count(threshold_cells_tested) > 0
	threshold_cells_in_data - threshold_cells_tested == set()
	threshold_cells_tested - threshold_cells_in_data == set()
}

# The keys of a thresholds table are these, and no others: a new key needs
# its cells above. A profile with no limits yet has the mode and the cap.
test_each_thresholds_table_has_exactly_these_keys[profile] if {
	some profile, keys in {
		"travel": civilian_threshold_keys,
		"camping": civilian_threshold_keys,
		"event": civilian_threshold_keys,
		"mission": {"mode", "valid_for_hours"},
		"emergency-response": {"mode", "valid_for_hours"},
	}
	object.keys(profiles[profile].thresholds) == keys
}

civilian_threshold_keys := {
	"mode", "severity", "certainty", "min_tier",
	"extracted_may_block", "baseline_may_block", "valid_for_hours", "always",
}

# A profile added to the vocabulary needs a thresholds table, and a place in
# the test above.
test_every_profile_says_whether_it_has_limits if {
	said := {profile |
		some profile, cells in profiles_test.expected_thresholds
		cells.mode in {"thresholds", "not-designed"}
	}
	count(said) == 5
	said == {profile | some profile in vocabulary.profiles}
}

# ---- The emergency plan (ADR 0031) ----------------------------------------------

# The cells of a profile's emergency table: whether an alternate way out is
# required and how much it may share, each kind of facility, and the check-in
# gap.
emergency_cells_in_data contains [profile, key] if {
	some profile, tables in profiles
	some key, _ in tables.emergency.egress
}

emergency_cells_in_data contains [profile, kind] if {
	some profile, tables in profiles
	some kind, _ in tables.emergency.facilities
}

emergency_cells_in_data contains [profile, key] if {
	some profile, tables in profiles
	some key, _ in tables.emergency
	key == "check_in_max_gap_hours"
}

test_every_emergency_cell_is_tested_and_the_reverse if {
	count(emergency_cells_in_data) > 0
	tested := {[profile, cell] |
		some profile, cells in profiles_test.expected_emergency
		some cell, _ in cells
	}
	count(tested) > 0
	emergency_cells_in_data - tested == set()
	tested - emergency_cells_in_data == set()
}

# A profile or a kind of facility added to the vocabulary needs its cells.
test_there_is_an_emergency_cell_for_every_profile_and_part if {
	wanted := {[profile, cell] |
		some profile in vocabulary.profiles
		some cell in ({"alternate", "shared_ends_km", "check_in_max_gap_hours"} | {kind | some kind in vocabulary.facilities})
	}
	count(wanted) == 30
	emergency_cells_in_data == wanted
}

# The parts of an emergency table are these, and no others: a new part needs
# its cells above.
test_each_emergency_table_has_exactly_these_parts[profile] if {
	some profile in vocabulary.profiles
	object.keys(profiles[profile].emergency) == {"egress", "facilities", "check_in_max_gap_hours"}
	object.keys(profiles[profile].emergency.egress) == {"alternate", "shared_ends_km"}
}

# Every facility is a part of the emergency plan, under the same name.
test_every_facility_is_a_part_of_the_emergency_plan if {
	kinds := {kind | some kind in vocabulary.facilities}
	count(kinds) > 0
	kinds - {element | some element in vocabulary.emergency_elements} == set()
}

test_every_countrys_numbers_are_tested_and_the_reverse if {
	in_data := object.keys(numbers.countries)
	count(in_data) > 0
	tested := object.keys(numbers_test.expected_countries)
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

test_the_numbers_table_has_exactly_these_parts if {
	object.keys(numbers) == {"unknown", "countries"}
}

test_every_fixed_sentence_is_tested_and_the_reverse if {
	in_data := {entry.key | some entry in text.emergency}
	count(in_data) > 0
	tested := {entry[0] | some entry in text_test.expected_emergency}
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

# Every reason for refusal has a sentence, and every sentence a reason.
test_every_refusal_has_a_sentence_and_the_reverse if {
	reasons := {reason | some reason in vocabulary.refusals}
	count(reasons) == 17
	object.keys(text.refusals) == reasons
	object.keys(text_test.expected_refusals) == reasons
}

test_the_text_table_has_exactly_these_parts if {
	object.keys(text) == {"emergency", "refusals", "verdicts", "far_ahead", "notices", "release"}
}
