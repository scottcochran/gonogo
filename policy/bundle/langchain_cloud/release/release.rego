# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.release.input
package langchain_cloud.release

import data.langchain_cloud.labels
import data.langchain_cloud.limits
import data.langchain_cloud.text
import data.langchain_cloud.vocabulary

# Release (ADR 0028): may this briefing be shown? It is asked once a
# briefing with a verdict is finished and its summary written, and again
# after a summary is written a second time.
#
# Policy reads no text. Code checks the briefing and reports each check as
# passed or failed. The classifier turns the summary into labels with a
# confidence. This package reads those facts.
#
#   withhold                   a part no model wrote has failed a check.
#                              Writing the summary again cannot mend it
#   regenerate                 the summary failed, and may be written again
#   release-without-summary    the summary failed, and has been written as
#                              often as it may be. The verdict, the findings
#                              and the emergency plan involve no model
#   release                    every check passed
#
# A label a model role suggested is in the input to be recorded, and no
# rule here reads it: a suggestion cannot change the answer.

# Withhold is the answer when no rule gives one (ADR 0026).
default decision := {"outcome": "withhold", "rules": ["release.default"], "notices": []}

# METADATA
# entrypoint: true
decision := answer("withhold", withheld, []) if {
	count(withheld) > 0
} else := answer("regenerate", reasons, []) if {
	sound
	count(reasons) > 0
	written >= 0
	written < limits.summary.regenerations
} else := answer("release-without-summary", reasons, without_summary) if {
	sound
	count(reasons) > 0
	is_number(written)
	written >= limits.summary.regenerations
	count(without_summary) > 0
} else := answer("release", ["release.passed"], []) if {
	# The positive branch states every one of its own conditions.
	count(withheld) == 0
	sound
	count(reasons) == 0
	passed.summary == checks.summary
	count(cleared) == count(own)
}

answer(outcome, rules, notices) := {"outcome": outcome, "rules": rules, "notices": notices}

# ---- The checks code makes -----------------------------------------------------------
#
# Each check is passed (true), failed (false) or neither. One that is
# neither was not reported, or is not a yes or a no. It is never read as
# passed.

checks := {
	"briefing": {check | some check in vocabulary.briefing_checks},
	"summary": {check | some check in vocabulary.summary_checks},
}

passed[part] contains check if {
	some part, names in checks
	some check in names
	input.checks[part][check] == true
}

failed[part] contains check if {
	some part, names in checks
	some check in names
	input.checks[part][check] == false
}

# The parts no model wrote all passed: the notices, the emergency plan, a
# turn-back trigger for every condition, and the links.
sound if {
	count(checks.briefing) > 0
	passed.briefing == checks.briefing
}

# A failure there withholds the briefing, each under its own name.
withheld := [sprintf("release.withhold.%s", [check]) |
	some check in vocabulary.briefing_checks
	check in failed.briefing
]

# How many times the summary has been written again already.
written := input.counts.regenerations

# ---- The labels ------------------------------------------------------------------------
#
# The classifier's answer for each label release owns: a confidence from 0
# to 1 (ADR 0028). A label with no answer, or with one that is not such a
# number, is unclassified. A label policy does not know, and one another
# decision point owns, is ignored.

own contains label if {
	some label, row in labels
	row.owner == "release"
}

classified[label] := confidence if {
	some label, confidence in input.signals.labels
	label in own
	confidence >= 0
	confidence <= 1
}

unclassified := own - object.keys(classified)

# Confirmed: the confidence is at or above the label's threshold.
confirmed contains label if {
	some label, confidence in classified
	confidence >= labels[label].threshold
}

cleared contains label if {
	some label, confidence in classified
	confidence < labels[label].threshold
}

# ---- Why a summary is not shown ----------------------------------------------------------

# A check of the summary that failed. A model that refused, or stopped part
# way, did not write a complete summary, and that is a failure like any
# other (ADR 0028).
unfit contains check if {
	some check in failed.summary
}

# A confirmed label that withholds the summary: it claims safety, or gives
# background that is not marked as unverified.
unfit contains label if {
	some label in confirmed
	labels[label].outcome == "withhold-summary"
}

# Every check of the summary passed and the classifier has not answered for
# every label. Nothing establishes that the summary may be shown, so it is
# not. This is named only when every check passed: the app need not spend
# a classifier call on a summary that has already failed one.
unfit contains "not-classified" if {
	passed.summary == checks.summary
	count(unclassified) > 0
}

# The reasons, in one order: the checks, then the labels, then the last.
reasons := [sprintf("release.summary.%s", [name]) |
	some name in order
	name in unfit
]

order := [name |
	some list in [vocabulary.summary_checks, vocabulary.labels, ["not-classified"]]
	some name in list
]

# What a briefing shown without its summary says in its place.
without_summary := [sentence |
	some sentence in text.release
	sentence.key == "summary-withheld"
]
