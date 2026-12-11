package langchain_cloud.release_test

import data.langchain_cloud.labels_test
import data.langchain_cloud.release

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

poor := asked(0, good, object.union(fine, {"cited": false}), calm)

# ---- How often a summary is written again ------------------------------------------------

test_the_number_of_regenerations_is_read_from_the_table[note] if {
	some note, [limit, regenerations, expected] in {
		"never, first summary": [0, 0, left_out(["cited"])],
		"twice, first summary": [2, 0, again(["cited"])],
		"twice, second summary": [2, 1, again(["cited"])],
		"twice, third summary": [2, 2, left_out(["cited"])],
	}
	decision := release.decision with input as object.union(poor, {"counts": {"regenerations": regenerations}})
		with data.langchain_cloud.limits as {"summary": {"regenerations": limit}}
	decision == expected
}

# With no limit in the table, nothing says which answer applies.
test_without_a_limit_a_poor_summary_is_withheld[note] if {
	some note, table in {"no part": {}, "no limit": {"summary": {}}}
	decision := release.decision with input as poor with data.langchain_cloud.limits as table
	decision == not_judged
}

# A briefing that passed everything does not need the limit.
test_a_clean_briefing_is_released_whatever_the_limit if {
	decision := release.decision with input as clean with data.langchain_cloud.limits as {}
	decision == released
}

# ---- The labels are read from the table -----------------------------------------------------

test_a_threshold_moves_with_the_table[note] if {
	rows := with_rows({"claims-safety": {"threshold": 0.6}})
	some note, [confidence, expected] in {
		"below": [0.59, released],
		"at": [0.6, again(["claims-safety"])],
	}
	answers := {"claims-safety": confidence, "unmarked-background": 0}
	decision := release.decision with input as asked(0, good, fine, answers)
		with data.langchain_cloud.labels as rows
	decision == expected
}

# A label moved to release is one release needs an answer for, and one
# moved away is one it ignores.
test_ownership_is_read_from_the_table[note] if {
	some note, [rows, answers, expected] in {
		"a third label, not answered": [
			with_rows({"abusive": {"owner": "release", "outcome": "withhold-summary"}}),
			calm,
			again(["not-classified"]),
		],
		"a third label, confirmed": [
			with_rows({"abusive": {"owner": "release", "outcome": "withhold-summary"}}),
			object.union(calm, {"abusive": 0.8}),
			again(["abusive"]),
		],
		"a label moved away, confirmed": [
			with_rows({"claims-safety": {"owner": "admission"}}),
			{"claims-safety": 1, "unmarked-background": 0},
			released,
		],
		"a label moved away, not answered": [
			with_rows({"claims-safety": {"owner": "admission"}}),
			{"unmarked-background": 0},
			released,
		],
	}
	decision := release.decision with input as asked(0, good, fine, answers)
		with data.langchain_cloud.labels as rows
	decision == expected
}

# A confirmed label whose outcome release does not know is not a reason and
# is not cleared. The briefing is neither regenerated nor released: the
# table is wrong, and the default answers. cells_test keeps the shipped
# table from being so.
test_a_confirmed_label_with_an_outcome_release_does_not_know_is_withheld[note] if {
	rows := with_rows({"claims-safety": {"outcome": "refuse"}})
	some note, confidence in {"at its threshold": 0.3, "certain": 1}
	answers := {"claims-safety": confidence, "unmarked-background": 0}
	decision := release.decision with input as asked(0, good, fine, answers)
		with data.langchain_cloud.labels as rows
	decision == not_judged
}

# Cleared, the same label is no obstacle.
test_a_cleared_label_with_an_outcome_release_does_not_know_changes_nothing if {
	rows := with_rows({"claims-safety": {"outcome": "refuse"}})
	decision := release.decision with input as asked(0, good, fine, {"claims-safety": 0.29, "unmarked-background": 0})
		with data.langchain_cloud.labels as rows
	decision == released
}

# With no label of its own, release has nothing to ask the classifier.
test_with_no_label_of_its_own_release_needs_no_answer if {
	rows := with_rows({"claims-safety": {"owner": "admission"}, "unmarked-background": {"owner": "admission"}})
	decision := release.decision with input as asked(0, good, fine, {}) with data.langchain_cloud.labels as rows
	decision == released
}

# ---- The checks are the vocabulary's --------------------------------------------------------

# A check added to the vocabulary is one a briefing must pass. The shipped
# inputs do not report it, so nothing is released until they do.
test_a_check_added_to_the_vocabulary_must_be_reported[note] if {
	some note, lists in {
		"of the briefing": {"briefing_checks": ["notices", "emergency-plan", "triggers", "links", "map"]},
		"of the summary": {"summary_checks": ["complete", "verdict", "cited", "citations", "links", "tone"]},
	}
	decision := release.decision with input as clean
		with data.langchain_cloud.vocabulary as object.union(data.langchain_cloud.vocabulary, lists)
	decision == not_judged
}

test_a_check_added_to_the_vocabulary_is_named_when_it_fails if {
	lists := {"briefing_checks": ["notices", "emergency-plan", "triggers", "links", "map"]}
	decision := release.decision with input as object.union(clean, {"checks": {"briefing": {"map": false}}})
		with data.langchain_cloud.vocabulary as object.union(data.langchain_cloud.vocabulary, lists)
	decision == withheld(["map"])
}

# With no checks of the briefing listed, nothing establishes that it is
# sound.
test_with_no_checks_listed_nothing_is_released if {
	decision := release.decision with input as clean
		with data.langchain_cloud.vocabulary as object.union(data.langchain_cloud.vocabulary, {"briefing_checks": []})
	decision == not_judged
}

# ---- The sentence a briefing without its summary carries --------------------------------------

# Without the sentence the briefing cannot say that its summary was left
# out, so it is not shown that way.
test_without_its_sentence_a_briefing_is_not_shown_without_its_summary if {
	given := object.union(poor, {"counts": {"regenerations": 1}})
	decision := release.decision with input as given
		with data.langchain_cloud.text as {"release": [{"key": "another", "text": "Another."}]}
	decision == not_judged
}

test_the_sentence_is_read_from_the_table if {
	given := object.union(poor, {"counts": {"regenerations": 1}})
	words := {"release": [{"key": "another", "text": "Another."}, {"key": "summary-withheld", "text": "Left out."}]}
	decision := release.decision with input as given with data.langchain_cloud.text as words
	decision == {
		"outcome": "release-without-summary",
		"rules": ["release.summary.cited"],
		"notices": [{"key": "summary-withheld", "text": "Left out."}],
	}
}
