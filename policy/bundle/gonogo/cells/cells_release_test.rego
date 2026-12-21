package gonogo.cells_test

import data.gonogo.baselines
import data.gonogo.baselines_test
import data.gonogo.contract
import data.gonogo.labels
import data.gonogo.lead_time
import data.gonogo.limits
import data.gonogo.numbers
import data.gonogo.profiles
import data.gonogo.prompt_test
import data.gonogo.prompts
import data.gonogo.registry
import data.gonogo.scales
import data.gonogo.text
import data.gonogo.text_test
import data.gonogo.vocabulary

# The completeness check (ADR 0040), for the tables the prompt and release
# decisions read, for the fixed text the verdict returns, and for the numbers
# the record of past years is counted with. cells_test.rego
# says why these checks exist. The last test here names every table of the
# bundle.

# ---- The prompts (ADR 0028) -----------------------------------------------------------

test_the_prompts_table_has_exactly_these_parts if {
	object.keys(prompts) == {"system", "roles", "additions"}
}

# One prompt for each model role, and no other.
test_every_role_has_a_prompt_and_the_reverse if {
	roles := {role | some role in vocabulary.roles}
	count(roles) == 4
	object.keys(prompts.roles) == roles
	prompt_test.expected_roles == roles
}

# Every profile is listed among the additions, so that one with nothing to
# add says so.
test_every_profile_is_listed_among_the_additions if {
	profiles_named := {profile | some profile in vocabulary.profiles}
	object.keys(prompts.additions) == profiles_named
	object.keys(prompt_test.expected_additions) == profiles_named
}

addition_cells_in_data contains [profile, role] if {
	some profile, by_role in prompts.additions
	some role, _ in by_role
}

test_every_addition_is_tested_and_the_reverse if {
	count(addition_cells_in_data) > 0
	tested := {[profile, role] |
		some profile, roles in prompt_test.expected_additions
		some role in roles
	}
	count(tested) == 5
	addition_cells_in_data - tested == set()
	tested - addition_cells_in_data == set()
}

# An addition is for a role the vocabulary has.
test_every_addition_is_for_a_role if {
	every cell in addition_cells_in_data {
		cell[1] in vocabulary.roles
	}
}

# ---- The fixed text of a verdict and of a release (ADR 0020, 0028) ----------------------

# Every class of verdict has a sentence, and every sentence a class.
test_every_verdict_has_a_sentence_and_the_reverse if {
	classes := {class | some class in vocabulary.verdicts}
	count(classes) == 3
	object.keys(text.verdicts) == classes
	object.keys(text_test.expected_verdicts) == classes
}

test_every_notice_is_tested_and_the_reverse[part] if {
	some part, expected in {"notices": text_test.expected_notices, "release": text_test.expected_release}
	in_data := {entry.key | some entry in text[part]}
	count(in_data) > 0
	tested := {entry[0] | some entry in expected}
	count(tested) > 0
	in_data - tested == set()
	tested - in_data == set()
}

# A briefing shown without its summary says so. Release gives no such answer
# without the sentence.
test_the_sentence_for_a_summary_left_out_is_there if {
	"summary-withheld" in {entry.key | some entry in text.release}
}

# ---- The labels release owns (ADR 0028) ---------------------------------------------------

# Release acts on one outcome. A label it owns has that one, or no briefing
# could be released: a confirmed label with an outcome release does not
# know is never cleared.
test_release_knows_the_outcome_of_every_label_it_owns if {
	outcomes := {row.outcome | some row in labels; row.owner == "release"}
	outcomes == {"withhold-summary"}
}

# Every label has an owner that acts on labels.
test_every_label_is_owned_by_admission_or_release if {
	owners := {row.owner | some row in labels}
	owners == {"admission", "release"}
}

# ---- The checks release is told of (ADR 0028) ------------------------------------------------

# A reason the summary is not shown is named by a check, by a label or by
# "not-classified". No name means two things.
test_no_reason_for_withholding_a_summary_has_two_meanings if {
	checks := {check | some check in vocabulary.summary_checks}
	count(checks) == 5
	named := {label | some label in vocabulary.labels}
	checks & named == set()
	count((checks | named) & {"not-classified"}) == 0
}

# ---- The numbers for the record of past years (ADR 0025) ----------------------------------------

# The cells of the baselines table: each number of a row, and each band
# under the least years it takes.
baseline_cells_in_data contains [category, key] if {
	some category, row in baselines
	some key in (object.keys(row) - {"bands"})
}

baseline_cells_in_data contains [category, sprintf("bands/%d", [band.min_years])] if {
	some category, row in baselines
	some band in row.bands
}

test_every_baseline_cell_is_tested_and_the_reverse if {
	numbers_tested := {[category, key] |
		some category, row in baselines_test.expected_baselines
		some key, _ in row.numbers
	}
	count(numbers_tested) == 8
	bands_tested := {[category, sprintf("bands/%d", [band[0]])] |
		some category, row in baselines_test.expected_baselines
		some band in row.bands
	}
	count(bands_tested) == 9
	baseline_cells_in_data == numbers_tested | bands_tested
}

# ---- Every table of the bundle ----------------------------------------------------------------

# The tables of the bundle, each with the file that holds its check. The
# data schema allows no other key beside these, so a table that is not
# named here does not build. A table named here and gone fails this test.
tables := {
	"baselines": baselines,
	"contract": contract,
	"labels": labels,
	"lead_time": lead_time,
	"limits": limits,
	"numbers": numbers,
	"profiles": profiles,
	"prompts": prompts,
	"registry": registry,
	"scales": scales,
	"text": text,
	"vocabulary": vocabulary,
}

test_the_bundle_has_these_twelve_tables[name] if {
	some name in [
		"baselines",
		"contract",
		"labels",
		"lead_time",
		"limits",
		"numbers",
		"profiles",
		"prompts",
		"registry",
		"scales",
		"text",
		"vocabulary",
	]
	count(tables[name]) > 0
}
