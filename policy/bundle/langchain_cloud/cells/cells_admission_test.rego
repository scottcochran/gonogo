package langchain_cloud.cells_test

import data.langchain_cloud.labels
import data.langchain_cloud.labels_test
import data.langchain_cloud.limits
import data.langchain_cloud.limits_test
import data.langchain_cloud.profiles
import data.langchain_cloud.profiles_test
import data.langchain_cloud.vocabulary

# The completeness check (ADR 0040), for the tables admission reads: each
# profile's margins and limits, the quotas, and the labels. cells_test.rego
# says why these checks exist, and holds the list of tables each profile
# has.

# ---- Margins and the envelope's limits (ADR 0017, 0034) ----------------------------

# The cells of a profile's margins table: the three widths of the whole
# envelope, and a row for each travel mode.
margin_cells_in_data contains [profile, key] if {
	some profile, tables in profiles
	some key, _ in tables.margins
	key in {"destination_radius_km", "slack_before_hours", "slack_after_hours"}
}

margin_cells_in_data contains [profile, mode] if {
	some profile, tables in profiles
	some mode, _ in tables.margins.modes
}

test_every_margin_cell_is_tested_and_the_reverse if {
	count(margin_cells_in_data) > 0
	tested := {[profile, cell] |
		some profile, cells in profiles_test.expected_margins
		some cell, _ in cells
	}
	count(tested) > 0
	margin_cells_in_data - tested == set()
	tested - margin_cells_in_data == set()
}

# A profile or a travel mode added to the vocabulary needs its cells.
test_there_is_a_margin_cell_for_every_profile_and_mode if {
	widths := {"destination_radius_km", "slack_before_hours", "slack_after_hours"}
	wanted := {[profile, cell] |
		some profile in vocabulary.profiles
		some cell in (widths | {mode | some mode in vocabulary.modes})
	}
	count(wanted) == 30
	margin_cells_in_data == wanted
}

# The parts of a margins table are these, and no others: a new part needs
# its cells above. Each mode's row has the two margins of a leg.
test_each_margins_table_has_exactly_these_parts[profile] if {
	some profile in vocabulary.profiles
	table := profiles[profile].margins
	object.keys(table) == {"destination_radius_km", "slack_before_hours", "slack_after_hours", "modes"}
	every _, row in table.modes {
		object.keys(row) == {"corridor_width_km", "delay_hours"}
	}
}

envelope_limit_cells_in_data contains [profile, key] if {
	some profile, tables in profiles
	some key, _ in tables.limits.envelope
}

test_every_envelope_limit_is_tested_and_the_reverse if {
	count(envelope_limit_cells_in_data) > 0
	tested := {[profile, cell] |
		some profile, cells in profiles_test.expected_envelope_limits
		some cell, _ in cells
	}
	count(tested) > 0
	envelope_limit_cells_in_data - tested == set()
	tested - envelope_limit_cells_in_data == set()
}

test_there_is_an_envelope_limit_for_every_profile if {
	wanted := {[profile, cell] |
		some profile in vocabulary.profiles
		some cell in {"max_area_km2", "max_duration_hours"}
	}
	count(wanted) == 10
	envelope_limit_cells_in_data == wanted
}

test_each_profiles_limits_table_has_exactly_this_part[profile] if {
	some profile in vocabulary.profiles
	object.keys(profiles[profile].limits) == {"envelope"}
}

# ---- The quotas (ADR 0034) -----------------------------------------------------------

test_every_limit_is_tested_and_the_reverse if {
	in_data := {sprintf("%s/%s", [part, key]) |
		some part, keys in limits
		some key, _ in keys
	}
	count(in_data) > 0
	tested := object.keys(limits_test.expected_limits)
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

test_the_limits_table_has_exactly_these_parts if {
	object.keys(limits) == {"request", "session", "address", "cloud", "run", "summary"}
}

# ---- The labels (ADR 0028) ------------------------------------------------------------

test_every_label_is_tested_and_the_reverse if {
	in_data := object.keys(labels)
	count(in_data) > 0
	tested := object.keys(labels_test.expected_labels)
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

# The table has a row for every label in the vocabulary, and no other. Each
# row has the four columns.
test_the_labels_table_is_the_vocabularys if {
	object.keys(labels) == {label | some label in vocabulary.labels}
	every _, row in labels {
		object.keys(row) == {"owner", "threshold", "outcome", "suggestible"}
	}
}

# The table and the vocabulary say the same about what a role may suggest.
# The schemas read the vocabulary's list.
test_the_table_and_the_vocabulary_agree_on_what_may_be_suggested if {
	in_table := {label | some label, row in labels; row.suggestible == true}
	count(in_table) == 5
	in_table == {label | some label in vocabulary.suggestible_labels}
}

# Every row names a decision point and an outcome the vocabulary has.
test_each_label_names_a_decision_point_and_an_outcome[label] if {
	some label, row in labels
	row.owner in vocabulary.decision_points
	row.outcome in vocabulary.label_outcomes
}

# Admission acts on three outcomes. A label it owns has one of them, or no
# request could be admitted: a confirmed label with an outcome admission
# does not know is never cleared.
test_admission_knows_the_outcome_of_every_label_it_owns if {
	own := {label | some label, row in labels; row.owner == "admission"}
	count(own) == 4
	every label in own {
		labels[label].outcome in {"emergency", "refuse", "count"}
	}
}

# A label that refuses is a reason for refusal under its own name, so it
# has a place in the order and a sentence.
test_every_label_that_refuses_is_a_reason_for_refusal if {
	refusing := {label | some label, row in labels; row.owner == "admission"; row.outcome == "refuse"}
	count(refusing) == 2
	refusing - {reason | some reason in vocabulary.refusals} == set()
}
