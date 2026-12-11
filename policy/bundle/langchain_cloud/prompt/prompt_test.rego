package langchain_cloud.prompt_test

import data.langchain_cloud.prompt
import data.langchain_cloud.prompts
import data.langchain_cloud.vocabulary

# The wording of the prompts is a draft, judged by the model suite against
# a real model (ADR 0040). These tests are of the selection and the joining:
# which parts a role and a profile get, in which order, and that nothing is
# added. The golden cases hold every part's wording a second time, so a
# word cannot change without a case changing in the same commit.

no_prompt := {"ok": false, "rules": ["prompt.default"], "parts": []}

# ---- Golden cases ------------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.prompt) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.prompt
	decision := prompt.decision with input as fixture.input
	decision == fixture.decision
}

# Between them the golden cases use every part of the table.
test_the_golden_cases_use_every_part if {
	used := {part |
		some fixture in data.fixtures.prompt
		some part in fixture.decision.parts
	}
	used == {
		"system",
		"roles.intake",
		"roles.extract",
		"roles.classify",
		"roles.narrate",
		"additions.camping.extract",
		"additions.camping.narrate",
		"additions.event.narrate",
		"additions.mission.narrate",
		"additions.emergency-response.narrate",
	}
}

# ---- The default --------------------------------------------------------------------

# No prompt, and the step fails (ADR 0026). A model is never called with a
# prompt that is short of a part.
test_an_input_that_names_no_prompt_gets_none[note] if {
	some note, given in {
		"nothing": {},
		"no role": {"profile": "travel"},
		"a role that is not one": {"role": "decide"},
		"a role that is nothing": {"role": null},
		"a role that is a list": {"role": ["narrate"]},
		"a profile that is not one": {"role": "narrate", "profile": "holiday"},
		"a profile that is nothing": {"role": "intake", "profile": null},
		"a profile that is a number": {"role": "intake", "profile": 1},
		"a profile that is a list": {"role": "narrate", "profile": ["camping"]},
	}
	decision := prompt.decision with input as given
	decision == no_prompt
}

# ---- Which parts, in which order ------------------------------------------------------

# The additions the table has, by profile and then by role, typed out. The
# completeness check compares these with the table, both ways.
expected_additions := {
	"travel": set(),
	"camping": {"extract", "narrate"},
	"event": {"narrate"},
	"mission": {"narrate"},
	"emergency-response": {"narrate"},
}

expected_roles := {"intake", "extract", "classify", "narrate"}

# Without a profile a role gets the shared part and its own, in that order.
test_a_role_without_a_profile_gets_two_parts[role] if {
	some role in expected_roles
	decision := prompt.decision with input as {"role": role}
	decision.ok == true
	decision.rules == ["prompt.assembled"]
	decision.parts == ["system", sprintf("roles.%s", [role])]
}

# With a profile it gets the profile's addition for that role, last, where
# there is one. All twenty pairs, with the parts typed out above.
test_a_role_with_a_profile_gets_the_addition_where_there_is_one if {
	agree := [[profile, role] |
		some profile, with_addition in expected_additions
		some role in expected_roles
		decision := prompt.decision with input as {"role": role, "profile": profile}
		decision.ok == true
		decision.parts == wanted_parts(profile, role, with_addition)
	]
	count(agree) == 20
}

wanted_parts(profile, role, with_addition) := [
	"system",
	sprintf("roles.%s", [role]),
	sprintf("additions.%s.%s", [profile, role]),
] if {
	role in with_addition
} else := ["system", sprintf("roles.%s", [role])]

# The count of pairs that get an addition, stated: a filter can come to
# none.
test_five_pairs_get_an_addition if {
	with_three := [1 |
		some profile, _ in expected_additions
		some role in expected_roles
		decision := prompt.decision with input as {"role": role, "profile": profile}
		count(decision.parts) == 3
	]
	count(with_three) == 5
}

# ---- The joining, on a table of this file's own -------------------------------------------

# The shipped wording is long. The joining is shown on a short table: the
# parts in order, a blank line between, and not a character more.
short := {
	"system": "Shared.",
	"roles": {"intake": "Take in.", "extract": "Extract.", "classify": "Classify.", "narrate": "Narrate.\nIn two lines."},
	"additions": {
		"travel": {},
		"camping": {"narrate": "Outdoors."},
		"event": {},
		"mission": {},
		"emergency-response": {},
	},
}

test_the_parts_are_joined_by_a_blank_line[note] if {
	some note, [given, parts, words] in {
		"two parts": [
			{"role": "intake"},
			["system", "roles.intake"],
			"Shared.\n\nTake in.",
		],
		"two parts, with a profile that adds nothing": [
			{"role": "narrate", "profile": "travel"},
			["system", "roles.narrate"],
			"Shared.\n\nNarrate.\nIn two lines.",
		],
		"three parts": [
			{"role": "narrate", "profile": "camping"},
			["system", "roles.narrate", "additions.camping.narrate"],
			"Shared.\n\nNarrate.\nIn two lines.\n\nOutdoors.",
		],
		"an addition for another role is not used": [
			{"role": "extract", "profile": "camping"},
			["system", "roles.extract"],
			"Shared.\n\nExtract.",
		],
	}
	decision := prompt.decision with input as given with prompts as short
	decision == {"ok": true, "rules": ["prompt.assembled"], "parts": parts, "prompt": words}
}

# A table that is short of a part gives no prompt, never a shorter one.
test_a_table_short_of_a_part_gives_no_prompt[note] if {
	some note, table in {
		"no shared part": {"roles": short.roles, "additions": short.additions},
		"no part for the role": {"system": "Shared.", "roles": {"intake": "Take in."}, "additions": short.additions},
	}
	decision := prompt.decision with input as {"role": "narrate", "profile": "camping"} with prompts as table
	decision == no_prompt
}

# A role the vocabulary does not have gets no prompt, even where the table
# has words for it.
test_a_role_outside_the_vocabulary_gets_no_prompt if {
	table := object.union(short, {"roles": {"decide": "Decide."}})
	decision := prompt.decision with input as {"role": "decide"} with prompts as table
	decision == no_prompt
}

# ---- The shipped wording names the labels ---------------------------------------------------

# A role may suggest a label only from the fixed set (ADR 0028). The shared
# part tells every role the set, and the classifier's own part defines every
# label. A label added to the vocabulary and not to the wording fails here.
test_the_shared_part_names_every_label_a_role_may_suggest if {
	named := [label | some label in vocabulary.suggestible_labels; contains(prompts.system, label)]
	count(named) == 5
	count(named) == count(vocabulary.suggestible_labels)
}

test_the_shared_part_does_not_offer_the_label_no_role_may_suggest if {
	offered := [label | some label in vocabulary.labels; contains(prompts.system, label)]
	count(offered) == 5
}

test_the_classifiers_part_names_every_label if {
	named := [label | some label in vocabulary.labels; contains(prompts.roles.classify, label)]
	count(named) == 6
	count(named) == count(vocabulary.labels)
}
