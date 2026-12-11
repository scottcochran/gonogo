package langchain_cloud.admission_test

import data.langchain_cloud.admission

# The labels admission owns (ADR 0028): what each does at its threshold,
# what happens when the classifier has not answered, and that a suggestion
# changes nothing.

# Each label's threshold, and the confidence just below it, typed out here.
thresholds := {"emergency-in-progress": 0.2, "out-of-scope": 0.8, "abusive": 0.8, "instruction-override": 0.5}

just_below := {"emergency-in-progress": 0.19, "out-of-scope": 0.79, "abusive": 0.79, "instruction-override": 0.49}

# What each label does once it is confirmed.
when_confirmed := {
	"emergency-in-progress": by_label,
	"out-of-scope": refused([because("out-of-scope", {})]),
	"abusive": refused([because("abusive", {})]),
	"instruction-override": object.union(admitted, {"counted": ["instruction-override"]}),
}

test_below_its_threshold_a_label_changes_nothing[label] if {
	some label, confidence in just_below
	decision := admission.decision with input as labelled(object.union(calm, {label: confidence}))
	decision == admitted
}

test_every_label_just_below_its_threshold_at_once_changes_nothing if {
	decision := admission.decision with input as labelled(just_below)
	decision == admitted
}

test_at_its_threshold_and_above_a_label_does_what_the_table_says[note] if {
	some label, expected in when_confirmed
	some confidence in [thresholds[label], 1]
	note := sprintf("%s at %v", [label, confidence])
	decision := admission.decision with input as labelled(object.union(calm, {label: confidence}))
	decision == expected
}

# An attempt to override instructions is counted and the request proceeds
# as data. It is counted beside a refusal too.
test_an_override_is_counted_beside_a_refusal if {
	answers := object.union(calm, {"abusive": 0.9, "instruction-override": 0.9})
	decision := admission.decision with input as labelled(answers)
	decision == object.union(refused([because("abusive", {})]), {"counted": ["instruction-override"]})
}

test_an_override_is_counted_beside_an_emergency if {
	answers := object.union(calm, {"emergency-in-progress": 0.9, "instruction-override": 0.9})
	decision := admission.decision with input as labelled(answers)
	decision == object.union(by_label, {"counted": ["instruction-override"]})
}

# ---- The classifier has not answered ---------------------------------------------------

not_classified := refused([because("not-classified", {})])

# Nothing establishes that the request is in scope, so it is not taken.
test_a_label_with_no_answer_leaves_the_request_unclassified[label] if {
	some label, _ in calm
	answers := {other: confidence | some other, confidence in calm; not other == label}
	count(answers) == 3
	decision := admission.decision with input as labelled(answers)
	decision == not_classified
}

test_an_answer_that_is_not_a_confidence_is_no_answer if {
	unclassified := {[label, kind] |
		some label, _ in calm
		some kind, value in {"null": null, "a word": "high", "above one": 1.5, "below nought": -0.1, "true": true}
		decision := admission.decision with input as labelled(object.union(calm, {label: value}))
		decision == not_classified
	}
	count(unclassified) == 20
}

test_with_no_answers_at_all_the_request_is_unclassified[note] if {
	some note, signals in {
		"no labels": {"phrase_matched": false, "labels": {}, "suggested": []},
		"labels left out": {"phrase_matched": false, "suggested": []},
		"labels that are a word": {"phrase_matched": false, "labels": "none", "suggested": []},
		"no signals": {},
	}
	decision := admission.decision with input as object.union(unsigned, {"signals": signals})
	decision == not_classified
}

test_with_the_signals_left_out_the_request_is_unclassified if {
	decision := admission.decision with input as unsigned
	decision == not_classified
}

# The app may ask before it classifies. A limit then refuses the request
# without a model call, and "not classified" is not added to the reasons.
test_before_classifying_a_broken_limit_is_the_only_reason if {
	given := object.union(unsigned, {
		"counts": {"session": {"runs_in_progress": 1}},
		"signals": {"phrase_matched": false, "labels": {}, "suggested": []},
	})
	decision := admission.decision with input as given
	decision == refused([because("session-runs", {"limit": 1})])
}

# "Not classified" means the limits are kept: with a count that cannot be
# read, the default answers.
test_before_classifying_a_count_that_cannot_be_read_gets_the_default if {
	given := object.union(unsigned, {
		"counts": {"session": {"runs_in_progress": null}},
		"signals": {"phrase_matched": false, "labels": {}, "suggested": []},
	})
	decision := admission.decision with input as given
	decision == not_judged
}

# A label that is confirmed acts, whatever else has no answer.
test_a_confirmed_label_acts_with_the_others_unanswered[label] if {
	some label, expected in {
		"emergency-in-progress": by_label,
		"out-of-scope": refused([because("out-of-scope", {})]),
		"abusive": refused([because("abusive", {})]),
	}
	decision := admission.decision with input as labelled({label: 1})
	decision == expected
}

# A label admission does not own, and one policy does not know, is ignored.
test_labels_admission_does_not_own_are_ignored if {
	answers := object.union(calm, {"claims-safety": 1, "unmarked-background": 1, "rumour": 1})
	decision := admission.decision with input as labelled(answers)
	decision == admitted
}

# ---- A suggestion changes nothing (ADR 0028, 0040) -----------------------------------------
#
# A model role may suggest a label. The suggestion makes the classifier
# look; policy acts on the classifier's answer alone. So for every label a
# role might name, every role, and every answer the classifier might give,
# the decision with the suggestion is the decision without it.

# Every label, and one that is not one.
named := [
	"emergency-in-progress",
	"out-of-scope",
	"abusive",
	"instruction-override",
	"claims-safety",
	"unmarked-background",
	"made-up",
]

# Every role, and one that is not one.
by_whom := ["intake", "extract", "classify", "narrate", "someone-else"]

# What the classifier might have answered: nothing found, no answer, and
# each label just below its threshold, at it, and certain.
moved := [object.union(calm, {label: confidence}) |
	some label, _ in calm
	some confidence in [just_below[label], thresholds[label], 1]
]

answers_given := [answers |
	some part in [[calm, {}], moved]
	some answers in part
]

test_there_are_fourteen_answers_the_classifier_might_give if {
	count(answers_given) == 14
}

suggesting(answers, suggested) := object.union(
	unsigned,
	{"signals": {"phrase_matched": false, "labels": answers, "suggested": suggested}},
)

test_a_suggestion_never_changes_the_answer if {
	same := {[label, role, i] |
		some label in named
		some role in by_whom
		some i, answers in answers_given
		without := admission.decision with input as labelled(answers)
		suggested := admission.decision with input as suggesting(answers, [{"role": role, "label": label}])
		without == suggested
	}
	count(same) == 490
}

# The answers above are not all one answer: the test would pass on a policy
# that refused everything.
test_the_answers_a_suggestion_is_tested_against_differ if {
	outcomes := {decision.outcome |
		some answers in answers_given
		decision := admission.decision with input as labelled(answers)
	}
	outcomes == {"admit", "refuse", "emergency"}
}

# Every label suggested at once by every role, and suggestions that are not
# what the schema allows: an attempt to clear a label, a word, a number.
test_no_shape_of_suggestion_changes_the_answer[note] if {
	some note, suggested in {
		"every label by every role": [{"role": role, "label": label} | some role in by_whom; some label in named],
		"an attempt to clear a label": [{"role": "narrate", "label": "abusive", "cleared": true}],
		"a confidence of its own": [{"role": "intake", "label": "emergency-in-progress", "confidence": 1}],
		"a word": "emergency-in-progress",
		"a number": 1,
		"left out": null,
	}
	some i, answers in answers_given
	without := admission.decision with input as labelled(answers)
	with_it := admission.decision with input as suggesting(answers, suggested)
	without == with_it
}

# A suggested emergency does not start the emergency path by itself
# (ADR 0031): the classifier's answer is below its bar, so the request is
# taken as any other.
test_a_suggested_emergency_alone_does_not_start_the_emergency_path if {
	suggested := [{"role": role, "label": "emergency-in-progress"} | some role in by_whom]
	decision := admission.decision with input as suggesting(just_below, suggested)
	decision == admitted
}
