package langchain_cloud.release_test

import data.langchain_cloud.release

# The labels release owns (ADR 0028): each at its threshold and just below,
# what happens when the classifier has not answered, and that a suggestion
# changes nothing.

# Each label's threshold, and the confidence just below it, typed out here.
thresholds := {"claims-safety": 0.3, "unmarked-background": 0.5}

just_below := {"claims-safety": 0.29, "unmarked-background": 0.49}

labelled(regenerations, answers) := asked(regenerations, good, fine, answers)

test_below_its_threshold_a_label_changes_nothing[label] if {
	some label, confidence in just_below
	decision := release.decision with input as labelled(0, object.union(calm, {label: confidence}))
	decision == released
}

test_both_labels_just_below_their_thresholds_change_nothing if {
	decision := release.decision with input as labelled(0, just_below)
	decision == released
}

# A confirmed label withholds the summary: it is written again, once, and
# then left out.
test_at_its_threshold_and_above_a_label_has_the_summary_written_again[note] if {
	some label, threshold in thresholds
	some confidence in [threshold, 1]
	note := sprintf("%s at %v", [label, confidence])
	decision := release.decision with input as labelled(0, object.union(calm, {label: confidence}))
	decision == again([label])
}

test_a_label_confirmed_on_a_second_summary_leaves_it_out[label] if {
	some label, threshold in thresholds
	decision := release.decision with input as labelled(1, object.union(calm, {label: threshold}))
	decision == left_out([label])
}

test_a_label_is_named_beside_a_failed_check if {
	given := asked(0, good, object.union(fine, {"links": false}), {"claims-safety": 0.9, "unmarked-background": 0})
	decision := release.decision with input as given
	decision == again(["links", "claims-safety"])
}

# ---- The classifier has not answered ---------------------------------------------------

# Nothing establishes that the summary may be shown, so it is not.
test_a_label_with_no_answer_leaves_the_summary_unclassified[label] if {
	some label, _ in calm
	answers := {other: confidence | some other, confidence in calm; not other == label}
	count(answers) == 1
	first := release.decision with input as labelled(0, answers)
	first == again(["not-classified"])
	second := release.decision with input as labelled(1, answers)
	second == left_out(["not-classified"])
}

test_an_answer_that_is_not_a_confidence_is_no_answer if {
	unclassified := {[label, kind] |
		some label, _ in calm
		some kind, value in {"null": null, "a word": "high", "above one": 1.5, "below nought": -0.1, "true": true}
		decision := release.decision with input as labelled(0, object.union(calm, {label: value}))
		decision == again(["not-classified"])
	}
	count(unclassified) == 10
}

test_with_no_answers_at_all_the_summary_is_unclassified[note] if {
	some note, signals in {
		"no labels": {"labels": {}, "suggested": []},
		"labels left out": {"suggested": []},
		"labels that are a word": {"labels": "none", "suggested": []},
		"labels that are a list": {"labels": [0, 0], "suggested": []},
		"no signals": null,
	}
	given := {"counts": {"regenerations": 0}, "checks": {"briefing": good, "summary": fine}, "signals": signals}
	decision := release.decision with input as given
	decision == again(["not-classified"])
}

# It is said only when every check of the summary passed. The app need not
# spend a classifier call on a summary that has already failed a check.
test_a_failed_check_is_the_reason_whether_or_not_the_classifier_answered[note] if {
	some note, answers in {"answered": calm, "half answered": {"claims-safety": 0}, "not answered": {}}
	decision := release.decision with input as asked(0, good, object.union(fine, {"verdict": false}), answers)
	decision == again(["verdict"])
}

# A confirmed label is a reason where the other label has no answer, and
# the missing answer is named beside it.
test_a_confirmed_label_is_named_beside_a_missing_answer if {
	decision := release.decision with input as labelled(0, {"unmarked-background": 0.5})
	decision == again(["unmarked-background", "not-classified"])
}

# ---- Labels release does not own ---------------------------------------------------------

# Another decision point's labels, and a label policy does not know, are
# ignored (ADR 0028).
test_labels_release_does_not_own_are_ignored[note] if {
	some note, more in {
		"an emergency": {"emergency-in-progress": 1},
		"out of scope": {"out-of-scope": 1},
		"abusive": {"abusive": 1},
		"an override": {"instruction-override": 1},
		"a label nobody defined": {"made-up": 1},
		"one that is not a confidence": {"abusive": "very"},
	}
	decision := release.decision with input as labelled(0, object.union(calm, more))
	decision == released
}

# They do not stand in for an answer release needs either.
test_another_points_labels_do_not_classify_the_summary if {
	answers := {"emergency-in-progress": 0, "out-of-scope": 0, "abusive": 0, "instruction-override": 0}
	decision := release.decision with input as labelled(0, answers)
	decision == again(["not-classified"])
}

# ---- A suggestion changes nothing (ADR 0028, 0040) -----------------------------------------

# A model role may suggest a label. The suggestion makes the classifier
# look, and the input records it. No rule reads it: for every label, role
# and answer of the classifier, the decision with the suggestion is the
# decision without it.
roles := ["intake", "extract", "classify", "narrate", "a role nobody defined"]

suggestible := [
	"emergency-in-progress",
	"out-of-scope",
	"abusive",
	"instruction-override",
	"claims-safety",
	"unmarked-background",
	"a label nobody defined",
]

# What the classifier may have answered: nothing, each label cleared, each
# confirmed, both confirmed.
classifier_answers := [
	{},
	calm,
	just_below,
	{"claims-safety": 0.3, "unmarked-background": 0},
	{"claims-safety": 1, "unmarked-background": 0},
	{"claims-safety": 0, "unmarked-background": 0.5},
	{"claims-safety": 1, "unmarked-background": 1},
	{"claims-safety": 0.9},
]

suggesting(briefing, suggested) := object.union(briefing, {"signals": {"suggested": suggested}})

# The briefings a suggestion is added to: each answer of the classifier,
# on a first and a second summary, with every check passed and with one
# failed.
suggested_to := [given |
	some answers in classifier_answers
	some regenerations in [0, 1]
	some summary in [fine, object.union(fine, {"cited": false})]
	given := asked(regenerations, good, summary, answers)
]

test_a_suggestion_never_changes_the_decision if {
	count(suggested_to) == 32
	same := [1 |
		some given in suggested_to
		without := release.decision with input as given
		some role in roles
		some label in suggestible
		with_one := release.decision with input as suggesting(given, [{"role": role, "label": label}])
		with_one == without
	]
	count(same) == 1120
}

# The outcomes those briefings have between them, so the test above is not
# of one answer repeated.
test_the_briefings_suggested_to_have_every_outcome_but_withhold if {
	seen := {decision.outcome | some given in suggested_to; decision := release.decision with input as given}
	seen == {"release", "regenerate", "release-without-summary"}
}

# A suggestion does not stand in for the classifier: a label suggested and
# not classified is not confirmed and not cleared.
test_a_suggestion_does_not_classify if {
	suggested := [{"role": "narrate", "label": "claims-safety"}]
	decision := release.decision with input as suggesting(labelled(0, {"unmarked-background": 0}), suggested)
	decision == again(["not-classified"])
}

# Suggestions of any shape are passed over.
test_suggestions_of_any_shape_change_nothing[note] if {
	given := labelled(0, {"claims-safety": 1, "unmarked-background": 0})
	some note, suggested in {
		"none": [],
		"many": [{"role": "narrate", "label": "claims-safety"}, {"role": "extract", "label": "abusive"}],
		"a word": "claims-safety",
		"a record": {"claims-safety": 1},
		"nothing": null,
		"a try at clearing": [{"role": "narrate", "label": "claims-safety", "cleared": true}],
	}
	decision := release.decision with input as object.union(given, {"signals": {"suggested": suggested}})
	decision == again(["claims-safety"])
}
