package gonogo.admission_test

import data.gonogo.admission
import data.gonogo.labels_test

# Rules the shipped tables cannot show, tested with tables of their own
# (policy/README.md). Moving a cell must move an answer: the tests of the
# shipped tables pin each cell, and these show the rules read the tables
# and are not written around today's numbers.

# The shipped labels table, rebuilt from the rows typed in its test, with
# some rows changed.
with_rows(changes) := object.union(
	{label: {"owner": row[0], "threshold": row[1], "outcome": row[2], "suggestible": row[3]} |
		some label, row in labels_test.expected_labels
	},
	changes,
)

a_limits_table := {
	"request": {"max_bytes": 100, "max_audio_seconds": 5},
	"session": {"briefings_per_hour": 7, "briefings_per_day": 9, "runs_at_once": 3},
	"address": {"briefings_per_hour": 50, "briefings_per_day": 90},
	"cloud": {"tokens_per_day": 1000},
	"run": {"tokens_per_run": 500, "deadline_seconds": 30},
}

# ---- The limits are read from the table ---------------------------------------------------

test_with_other_limits_the_ordinary_request_is_too_long if {
	decision := admission.decision with input as ordinary
		with data.gonogo.limits as a_limits_table
	decision == refused([because("request-size", {"limit": 100})])
}

test_each_limit_moves_with_the_table[reason] if {
	some reason, case in {
		"request-size": {"kept": {"request": {"bytes": 100}}, "broken": {"request": {"bytes": 101}}, "limit": 100},
		"audio-length": {
			"kept": {"request": {"bytes": 1, "audio_seconds": 5}},
			"broken": {"request": {"bytes": 1, "audio_seconds": 6}},
			"limit": 5,
		},
		"session-briefings-hour": {
			"kept": {"request": {"bytes": 1}, "counts": {"session": {"briefings_hour": 6}}},
			"broken": {"request": {"bytes": 1}, "counts": {"session": {"briefings_hour": 7}}},
			"limit": 7,
		},
		"session-briefings-day": {
			"kept": {"request": {"bytes": 1}, "counts": {"session": {"briefings_day": 8}}},
			"broken": {"request": {"bytes": 1}, "counts": {"session": {"briefings_day": 9}}},
			"limit": 9,
		},
		"session-runs": {
			"kept": {"request": {"bytes": 1}, "counts": {"session": {"runs_in_progress": 2}}},
			"broken": {"request": {"bytes": 1}, "counts": {"session": {"runs_in_progress": 3}}},
			"limit": 3,
		},
		"address-briefings-hour": {
			"kept": {"request": {"bytes": 1}, "counts": {"address": {"briefings_hour": 49}}},
			"broken": {"request": {"bytes": 1}, "counts": {"address": {"briefings_hour": 50}}},
			"limit": 50,
		},
		"address-briefings-day": {
			"kept": {"request": {"bytes": 1}, "counts": {"address": {"briefings_day": 89}}},
			"broken": {"request": {"bytes": 1}, "counts": {"address": {"briefings_day": 90}}},
			"limit": 90,
		},
		"daily-budget": {
			"kept": {"request": {"bytes": 1}, "counts": {"cloud": {"tokens_today": 999}}},
			"broken": {"request": {"bytes": 1}, "counts": {"cloud": {"tokens_today": 1000}}},
			"limit": 1000,
		},
	}
	kept := admission.decision with input as request(object.union({"request": {"bytes": 1}}, case.kept))
		with data.gonogo.limits as a_limits_table
	kept == admitted
	broken := admission.decision with input as request(object.union({"request": {"bytes": 1}}, case.broken))
		with data.gonogo.limits as a_limits_table
	[[refusal.rule, refusal.limit] | some refusal in broken.refusals] == [[
		sprintf("admission.refuse.%s", [reason]),
		case.limit,
	]]
}

test_the_runs_limits_move_with_the_table if {
	given := object.union(at_plan("travel", "drive", "drive"), {"counts": {"run": {"tokens": 500}}})
	decision := admission.decision with input as given
		with data.gonogo.limits as a_limits_table
	decision == refused([because("run-tokens", {"limit": 500})])
	kept := admission.decision with input as at_plan("travel", "drive", "drive")
		with data.gonogo.limits as object.union(a_limits_table, {"run": {"tokens_per_run": 1001}})
	kept.limits.run == {"tokens_per_run": 1001, "deadline_seconds": 30}
	later := admission.decision with input as at_plan("travel", "drive", "drive")
		with data.gonogo.limits as object.union(a_limits_table, {"run": {"tokens_per_run": 1001, "deadline_seconds": 45}})
	later.limits.run == {"tokens_per_run": 1001, "deadline_seconds": 45}
}

# ---- The labels are read from the table ----------------------------------------------------

# A threshold that moves, moves the answer.
test_a_higher_bar_for_an_emergency_lets_the_same_answer_through if {
	table := with_rows({"emergency-in-progress": {"threshold": 0.9}})
	decision := admission.decision with input as labelled(object.union(calm, {"emergency-in-progress": 0.5}))
		with data.gonogo.labels as table
	decision == admitted
}

test_a_lower_bar_for_refusing_refuses_the_same_answer if {
	table := with_rows({"out-of-scope": {"threshold": 0.3}})
	decision := admission.decision with input as labelled(object.union(calm, {"out-of-scope": 0.3}))
		with data.gonogo.labels as table
	decision == refused([because("out-of-scope", {})])
}

# What a confirmed label does is the table's to say.
test_a_label_the_table_says_to_count_is_counted if {
	table := with_rows({"out-of-scope": {"outcome": "count"}})
	answers := object.union(calm, {"out-of-scope": 1, "instruction-override": 1})
	decision := admission.decision with input as labelled(answers)
		with data.gonogo.labels as table
	decision == object.union(admitted, {"counted": ["out-of-scope", "instruction-override"]})
}

test_a_label_the_table_says_starts_the_emergency_path_does if {
	table := with_rows({"abusive": {"outcome": "emergency"}})
	decision := admission.decision with input as labelled(object.union(calm, {"abusive": 1}))
		with data.gonogo.labels as table
	decision == by_label
}

# A label another decision point owns is not admission's to act on, and
# admission does not wait for an answer about it.
test_a_label_moved_to_another_decision_point_is_ignored if {
	table := with_rows({"abusive": {"owner": "release"}})
	decision := admission.decision with input as labelled(object.union(calm, {"abusive": 1}))
		with data.gonogo.labels as table
	decision == admitted
	unanswered := admission.decision with input as labelled({
		"emergency-in-progress": 0,
		"out-of-scope": 0,
		"instruction-override": 0,
	})
		with data.gonogo.labels as table
	unanswered == admitted
}

# A label admission owns and the classifier has not answered for is waited
# for, whichever label it is.
test_a_label_moved_to_admission_must_be_answered if {
	table := with_rows({"claims-safety": {"owner": "admission", "outcome": "count"}})
	decision := admission.decision with input as ordinary with data.gonogo.labels as table
	decision == not_classified
	answered := admission.decision with input as labelled(object.union(calm, {"claims-safety": 0}))
		with data.gonogo.labels as table
	answered == admitted
}

# A table that is wrong does not admit. A confirmed label whose outcome
# admission does not know is never cleared, and one that refuses under a
# name the vocabulary does not list has no sentence to refuse with. The
# default answers both. cells_admission_test.rego keeps the shipped table
# from being either.
test_a_confirmed_label_with_an_outcome_admission_does_not_know_gets_the_default[note] if {
	table := with_rows({"abusive": {"outcome": "withhold-summary"}})
	some note, confidence in {"at its threshold": 0.8, "certain": 1}
	decision := admission.decision with input as labelled(object.union(calm, {"abusive": confidence}))
		with data.gonogo.labels as table
	decision == not_judged
}

# Below its threshold the same label is cleared, as any other.
test_a_cleared_label_with_an_outcome_admission_does_not_know_changes_nothing if {
	table := with_rows({"abusive": {"outcome": "withhold-summary"}})
	decision := admission.decision with input as labelled(object.union(calm, {"abusive": 0.79}))
		with data.gonogo.labels as table
	decision == admitted
}

test_a_label_that_refuses_with_no_reason_to_give_gets_the_default if {
	table := with_rows({"instruction-override": {"outcome": "refuse"}})
	decision := admission.decision with input as labelled(object.union(calm, {"instruction-override": 1}))
		with data.gonogo.labels as table
	decision == not_judged
}
