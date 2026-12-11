package langchain_cloud.release_test

import data.langchain_cloud.release

# ---- A briefing to be released -------------------------------------------------------

# Every check of the parts no model wrote, passed.
good := {"notices": true, "emergency-plan": true, "triggers": true, "links": true}

# Every check of the summary, passed.
fine := {"complete": true, "verdict": true, "cited": true, "citations": true, "links": true}

# The classifier's answer for each label release owns, when it sees
# nothing.
calm := {"claims-safety": 0, "unmarked-background": 0}

# A briefing whose first summary passed everything.
clean := asked(0, good, fine, calm)

asked(regenerations, briefing, summary, answers) := {
	"counts": {"regenerations": regenerations},
	"checks": {"briefing": briefing, "summary": summary},
	"signals": {"labels": answers, "suggested": []},
}

# The clean briefing with some facts changed. object.union changes the
# facts named and keeps the rest.
with_facts(parts) := object.union(clean, parts)

# ---- What an answer looks like -------------------------------------------------------

released := {"outcome": "release", "rules": ["release.passed"], "notices": []}

not_judged := {"outcome": "withhold", "rules": ["release.default"], "notices": []}

withheld(checks) := {
	"outcome": "withhold",
	"rules": [sprintf("release.withhold.%s", [check]) | some check in checks],
	"notices": [],
}

again(reasons) := {
	"outcome": "regenerate",
	"rules": [sprintf("release.summary.%s", [reason]) | some reason in reasons],
	"notices": [],
}

left_out(reasons) := {
	"outcome": "release-without-summary",
	"rules": [sprintf("release.summary.%s", [reason]) | some reason in reasons],
	"notices": [{
		"key": "summary-withheld",
		# regal ignore:line-length
		"text": "No summary is shown, because the one written did not pass its checks. The verdict, the findings and the emergency plan are complete without it.",
	}],
}

# ---- Golden cases ------------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.release) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.release
	decision := release.decision with input as fixture.input
	decision == fixture.decision
}

# ---- The plain cases ------------------------------------------------------------------

test_a_briefing_that_passed_everything_is_released if {
	decision := release.decision with input as clean
	decision == released
}

# It is released the same after a second summary.
test_a_second_summary_that_passes_is_released[note] if {
	some note, regenerations in {"once": 1, "twice": 2}
	decision := release.decision with input as with_facts({"counts": {"regenerations": regenerations}})
	decision == released
}

# ---- The default --------------------------------------------------------------------

# Withhold (ADR 0026). A check that was not reported, or is not a yes or a
# no, is never read as passed.
test_an_input_that_cannot_be_judged_is_withheld[note] if {
	some note, given in {
		"nothing": {},
		"no checks": {"counts": {"regenerations": 0}, "signals": {"labels": calm, "suggested": []}},
		"checks that are a word": with_facts({"checks": "passed"}),
		"no checks of the briefing": asked(0, {}, fine, calm),
		"checks of the briefing that are a list": asked(0, [true, true, true, true], fine, calm),
		"a check of the briefing not reported": asked(0, {"notices": true, "triggers": true, "links": true}, fine, calm),
		"a check of the briefing that is nothing": with_facts({"checks": {"briefing": {"links": null}}}),
		"a check of the briefing that is a word": with_facts({"checks": {"briefing": {"links": "yes"}}}),
		"a check of the briefing that is a number": with_facts({"checks": {"briefing": {"notices": 1}}}),
		"no checks of the summary": asked(0, good, {}, calm),
		"a check of the summary not reported": asked(
			0, good,
			{"complete": true, "verdict": true, "cited": true, "links": true},
			calm,
		),
		"a check of the summary that is a word": with_facts({"checks": {"summary": {"cited": "yes"}}}),
		"no word on whether the summary is whole": asked(
			0, good,
			{"verdict": true, "cited": true, "citations": true, "links": true},
			calm,
		),
	}
	decision := release.decision with input as given
	decision == not_judged
}

# A summary that failed is written again only so many times, so the count
# must be a number. Without one, nothing says which answer applies.
test_a_poor_summary_without_a_usable_count_is_withheld[note] if {
	some note, counts in {
		"no counts": null,
		"no count": {},
		"nothing": {"regenerations": null},
		"a word": {"regenerations": "once"},
		"a list": {"regenerations": [1]},
		"true": {"regenerations": true},
		"below nought": {"regenerations": -1},
	}
	given := {
		"counts": counts,
		"checks": {"briefing": good, "summary": object.union(fine, {"cited": false})},
		"signals": {"labels": calm, "suggested": []},
	}
	decision := release.decision with input as given
	decision == not_judged
}

# A check of the briefing that was not reported leaves it unsound: nothing
# establishes that the parts no model wrote are whole. Its summary is then
# neither written again nor left out. Nothing is shown.
test_an_unsound_briefing_is_withheld_whatever_its_summary[note] if {
	unsound := {"notices": true, "triggers": true, "links": true}
	some note, [regenerations, summary, answers] in {
		"a poor summary": [0, object.union(fine, {"cited": false}), calm],
		"a poor summary, twice": [1, object.union(fine, {"cited": false}), calm],
		"a summary that claims safety": [0, fine, {"claims-safety": 1, "unmarked-background": 0}],
		"a summary that claims safety, twice": [1, fine, {"claims-safety": 1, "unmarked-background": 0}],
		"a summary cut short": [0, {"complete": false}, {}],
		"a summary cut short, twice": [1, {"complete": false}, {}],
		"a summary not classified": [0, fine, {}],
		"a summary that passed": [0, fine, calm],
	}
	decision := release.decision with input as asked(regenerations, unsound, summary, answers)
	decision == not_judged
}

# ---- The parts no model wrote (ADR 0028) -----------------------------------------------

# A failure there withholds the briefing. Writing the summary again cannot
# mend it.
test_each_failed_check_of_the_briefing_withholds_it[check] if {
	some check in ["notices", "emergency-plan", "triggers", "links"]
	decision := release.decision with input as with_facts({"checks": {"briefing": {check: false}}})
	decision == withheld([check])
}

test_every_failed_check_is_named_in_one_order if {
	nothing := {"notices": false, "emergency-plan": false, "triggers": false, "links": false}
	decision := release.decision with input as asked(0, nothing, fine, calm)
	decision == withheld(["notices", "emergency-plan", "triggers", "links"])
}

# It is withheld whatever the summary is like, and however often it was
# written.
test_a_failed_check_of_the_briefing_comes_before_the_summary[note] if {
	some note, given in {
		"a poor summary": asked(0, object.union(good, {"triggers": false}), object.union(fine, {"cited": false}), calm),
		"a poor summary, twice": asked(1, object.union(good, {"triggers": false}), {"complete": false}, {}),
		"a summary that claims safety": asked(0, object.union(good, {"triggers": false}), fine, {"claims-safety": 1}),
		"another check not reported": asked(0, {"triggers": false}, fine, calm),
		"no count": object.union(asked(0, object.union(good, {"triggers": false}), fine, calm), {"counts": null}),
	}
	decision := release.decision with input as given
	decision == withheld(["triggers"])
}

# ---- The summary (ADR 0028) -------------------------------------------------------------

# A summary that failed is written again, once.
test_each_failed_check_of_the_summary_has_it_written_again[check] if {
	some check in ["complete", "verdict", "cited", "citations", "links"]
	decision := release.decision with input as with_facts({"checks": {"summary": {check: false}}})
	decision == again([check])
}

# After that the briefing is shown without it, and says so.
test_each_failed_check_of_a_second_summary_leaves_it_out[check] if {
	some check in ["complete", "verdict", "cited", "citations", "links"]
	given := with_facts({"counts": {"regenerations": 1}, "checks": {"summary": {check: false}}})
	decision := release.decision with input as given
	decision == left_out([check])
}

test_however_often_it_has_been_written_it_is_left_out[note] if {
	some note, regenerations in {"twice": 2, "five times": 5, "one and a half times": 1.5}
	given := with_facts({"counts": {"regenerations": regenerations}, "checks": {"summary": {"cited": false}}})
	decision := release.decision with input as given
	decision == left_out(["cited"])
}

# A model that refused or stopped part way wrote no summary. There is
# nothing else to check, and the app reports nothing else.
test_a_summary_that_was_not_finished_needs_no_other_check[note] if {
	some note, [regenerations, expected] in {
		"first": [0, again(["complete"])],
		"second": [1, left_out(["complete"])],
	}
	decision := release.decision with input as asked(regenerations, good, {"complete": false}, {})
	decision == expected
}

test_every_reason_is_named_in_one_order if {
	nothing := {"complete": false, "verdict": false, "cited": false, "citations": false, "links": false}
	answers := {"unmarked-background": 1, "claims-safety": 1}
	expected := [
		"complete",
		"verdict",
		"cited",
		"citations",
		"links",
		"claims-safety",
		"unmarked-background",
	]
	first := release.decision with input as asked(0, good, nothing, answers)
	first == again(expected)
	second := release.decision with input as asked(1, good, nothing, answers)
	second == left_out(expected)
}

# A failed check beside one that was not reported still has the summary
# written again: the failure is established.
test_a_failed_check_beside_one_not_reported_has_it_written_again if {
	decision := release.decision with input as asked(0, good, {"complete": true, "cited": false}, calm)
	decision == again(["cited"])
}

# ---- Every combination of the nine checks --------------------------------------------------

# Each check passed or failed, and the summary on its first or its second
# writing: 2 x 16 x 32 = 1024 briefings, the classifier calm. The outcome
# expected is worked out here from the counts of failures alone.
flags := [true, false]

briefings := [{"notices": a, "emergency-plan": b, "triggers": c, "links": d} |
	some a in flags
	some b in flags
	some c in flags
	some d in flags
]

summaries := [{"complete": a, "verdict": b, "cited": c, "citations": d, "links": e} |
	some a in flags
	some b in flags
	some c in flags
	some d in flags
	some e in flags
]

failures(reported) := count([1 | some value in reported; value == false])

expected_outcome(briefing, _, _) := "withhold" if failures(briefing) > 0

expected_outcome(briefing, summary, _) := "release" if {
	failures(briefing) == 0
	failures(summary) == 0
}

expected_outcome(briefing, summary, 0) := "regenerate" if {
	failures(briefing) == 0
	failures(summary) > 0
}

expected_outcome(briefing, summary, 1) := "release-without-summary" if {
	failures(briefing) == 0
	failures(summary) > 0
}

# One rule for each failure of the briefing; or, where it has none, one for
# each failure of the summary; or the one rule of a release.
expected_rules(briefing, summary) := failures(briefing) if {
	failures(briefing) > 0
} else := failures(summary) if {
	failures(summary) > 0
} else := 1

# Worked out by hand: 15 of the 16 briefings have a failure, with each of 32
# summaries, twice: 960. The one sound briefing has one summary with no
# failure, twice: 2. Its other 31 summaries are written again the first
# time, 31, and left out the second, 31.
test_every_combination_of_checks_gives_the_outcome_expected if {
	count(briefings) == 16
	count(summaries) == 32
	agree := [decision.outcome |
		some regenerations in [0, 1]
		some briefing in briefings
		some summary in summaries
		decision := release.decision with input as asked(regenerations, briefing, summary, calm)
		decision.outcome == expected_outcome(briefing, summary, regenerations)
		count(decision.rules) == expected_rules(briefing, summary)
	]
	count(agree) == 1024
	tally := {outcome: count([1 | some given in agree; given == outcome]) | some outcome in agree}
	tally == {"withhold": 960, "release": 2, "regenerate": 31, "release-without-summary": 31}
}
