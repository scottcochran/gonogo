package langchain_cloud.admission_test

import data.langchain_cloud.admission
import data.langchain_cloud.text_test

now := "2026-07-01T12:00:00Z"

# ---- Building an input -------------------------------------------------------------

# Nothing counted, and no stop set.
quiet := {
	"session": {"briefings_hour": 0, "briefings_day": 0, "runs_in_progress": 0},
	"address": {"briefings_hour": 0, "briefings_day": 0},
	"cloud": {"tokens_today": 0, "stopped": false, "speech_stopped": false},
}

# The classifier's answer for each label admission owns, when it sees
# nothing.
calm := {"emergency-in-progress": 0, "out-of-scope": 0, "abusive": 0, "instruction-override": 0}

# A short typed request, with everything but the signals.
unsigned := {"now": now, "stage": "request", "request": {"bytes": 300, "audio_seconds": 0}, "counts": quiet}

ordinary := object.union(unsigned, {"signals": {"phrase_matched": false, "labels": calm, "suggested": []}})

# The ordinary request with some facts changed. object.union changes the
# facts named and keeps the rest.
request(parts) := object.union(ordinary, parts)

# The ordinary request with these answers from the classifier, and no
# others.
labelled(answers) := object.union(unsigned, {"signals": {"phrase_matched": false, "labels": answers, "suggested": []}})

at_plan(profile, ingress, egress) := {
	"now": now,
	"stage": "plan",
	"counts": {"run": {"tokens": 1000}},
	"plan": {"profile": profile, "ingress": {"mode": ingress}, "egress": {"mode": egress}},
}

at_envelope(profile, area, hours) := {
	"now": now,
	"stage": "envelope",
	"counts": {"run": {"tokens": 1000}},
	"plan": {"profile": profile},
	"envelope": {"area_km2": area, "duration_hours": hours},
}

# ---- What an answer looks like -------------------------------------------------------

admitted := {"outcome": "admit", "rules": ["admission.admit.request"], "refusals": [], "counted": []}

act_now := {
	"key": "act-now",
	"text": "If anyone is in danger now, contact the emergency services now. This app cannot send help.",
}

call_first := {
	"key": "call-first",
	"text": "In an emergency, contact the emergency services first. Do not wait for this app.",
}

place_unknown := {
	"key": "place-unknown",
	# regal ignore:line-length
	"text": "The country is not known, so its emergency number is not known. 112 reaches the emergency services from most mobile phones, and 911 does in North America.",
}

unknown_numbers := [
	{"service": "Emergency services", "number": "112"},
	{"service": "Emergency services", "number": "911"},
]

us_numbers := [{"service": "Emergency services", "number": "911", "country": "US"}]

# The guidance a refusal carries when the country is not known.
no_place := {"instructions": [call_first, place_unknown], "numbers": unknown_numbers}

not_judged := {
	"outcome": "refuse",
	"rules": ["admission.default"],
	"refusals": [],
	"counted": [],
	"guidance": no_place,
}

# One reason for a refusal: its rule, its sentence, and its limit and time
# to try again where it has them.
because(reason, more) := object.union(
	{"rule": sprintf("admission.refuse.%s", [reason]), "text": text_test.expected_refusals[reason]},
	more,
)

refused(entries) := {
	"outcome": "refuse",
	"rules": sort({refusal.rule | some refusal in entries}),
	"refusals": entries,
	"counted": [],
	"guidance": no_place,
}

in_progress(rules, reason, guidance) := {
	"outcome": "emergency",
	"rules": rules,
	"reason": reason,
	"refusals": [],
	"counted": [],
	"guidance": guidance,
}

by_phrase := in_progress(
	["admission.emergency.phrase-matched"],
	"phrase-matched",
	{"instructions": [act_now, place_unknown], "numbers": unknown_numbers},
)

by_label := in_progress(
	["admission.emergency.label-confirmed"],
	"label-confirmed",
	{"instructions": [act_now, place_unknown], "numbers": unknown_numbers},
)

# ---- Golden cases ------------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.admission) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.admission
	decision := admission.decision with input as fixture.input
	decision == fixture.decision
}

# ---- The default --------------------------------------------------------------------

# Refuse, with the fixed emergency guidance (ADR 0026). A fact that is
# missing, or is not what it should be, is never read as a limit kept.
test_an_input_that_cannot_be_judged_is_refused_with_the_guidance[note] if {
	some note, given in {
		"nothing": {},
		"no time": request({"now": null}),
		"a time that is not one": request({"now": "noon"}),
		"a time with no zone": request({"now": "2026-07-01T12:00:00"}),
		"a stage that is not one": request({"stage": "later"}),
		"a stage that is a number": request({"stage": 1}),
		"counts that are a word": request({"counts": "none"}),
		"no size": request({"request": null}),
		"a stop that is not said": request({"counts": {"cloud": {"stopped": null}}}),
		"a stop that is a word": request({"counts": {"cloud": {"stopped": "no"}}}),
		"a speech stop that is not said": request({"counts": {"cloud": {"speech_stopped": null}}}),
		"a plan with a profile that is not one": at_plan("holiday", "drive", "drive"),
		"a plan with a way in that is not one": at_plan("travel", "fly", "drive"),
		"a plan with a way out that is not one": at_plan("travel", "drive", "sail"),
		"an envelope for a profile that is not one": at_envelope("holiday", 10, 10),
	}
	decision := admission.decision with input as given
	decision == not_judged
}

# A refusal names its reasons only when the time parses: some reasons carry
# a time to try again, and none is given by halves. Without a time, a broken
# limit gets the default, which refuses all the same.
test_a_broken_limit_without_a_time_gets_the_default[note] if {
	some note, given in {
		"stopped": request({"now": null, "counts": {"cloud": {"stopped": true}}}),
		"too long": request({"now": "noon", "request": {"bytes": 4001}}),
		"a quota used up": request({"now": "noon", "counts": {"session": {"briefings_hour": 2}}}),
		"abusive": request({"now": null, "signals": {"labels": {"abusive": 1}}}),
		"a run out of tokens": object.union(at_plan("travel", "drive", "drive"), {
			"now": "noon",
			"counts": {"run": {"tokens": 60000}},
		}),
		"too large": object.union(at_envelope("travel", 50001, 10), {"now": null}),
	}
	decision := admission.decision with input as given
	decision == not_judged
}

test_with_a_part_left_out_the_answer_is_the_default[note] if {
	some note, given in {
		"a request with no counts": {
			"now": now, "stage": "request",
			"request": {"bytes": 300, "audio_seconds": 0},
			"signals": {"phrase_matched": false, "labels": calm, "suggested": []},
		},
		"a request with no size": {"now": now, "stage": "request", "counts": quiet, "signals": ordinary.signals},
		"a request with no stage": {
			"now": now, "request": {"bytes": 300, "audio_seconds": 0},
			"counts": quiet, "signals": ordinary.signals,
		},
		"a plan with no way out": {
			"now": now, "stage": "plan", "counts": {"run": {"tokens": 1000}},
			"plan": {"profile": "travel", "ingress": {"mode": "drive"}},
		},
		"a plan with no count": {
			"now": now, "stage": "plan",
			"plan": {"profile": "travel", "ingress": {"mode": "drive"}, "egress": {"mode": "drive"}},
		},
		"an envelope with no size": {
			"now": now, "stage": "envelope", "counts": {"run": {"tokens": 1000}},
			"plan": {"profile": "travel"},
		},
		"an envelope with no plan": {
			"now": now, "stage": "envelope", "counts": {"run": {"tokens": 1000}},
			"envelope": {"area_km2": 10, "duration_hours": 10},
		},
	}
	decision := admission.decision with input as given
	decision == not_judged
}

# ---- An ordinary request ---------------------------------------------------------------

test_an_ordinary_request_is_admitted if {
	decision := admission.decision with input as ordinary
	decision == admitted
}

# The place does not change whether a request is taken.
test_a_request_from_a_known_country_is_admitted_the_same if {
	decision := admission.decision with input as request({"place": {"country": "US"}})
	decision == admitted
}

# A refusal carries the numbers for the country when it is known and
# listed, and then does not say the country is unknown.
test_a_refusal_carries_the_countrys_numbers if {
	given := request({"place": {"country": "US"}, "request": {"bytes": 4001}})
	decision := admission.decision with input as given
	decision.outcome == "refuse"
	decision.guidance == {"instructions": [call_first], "numbers": us_numbers}
}

test_a_country_the_table_does_not_list_gets_the_numbers_for_an_unknown_place if {
	given := request({"place": {"country": "ZZ"}, "request": {"bytes": 4001}})
	decision := admission.decision with input as given
	decision == refused([because("request-size", {"limit": 4000})])
}

# ---- An emergency in progress (ADR 0031) ---------------------------------------------------

test_a_matched_phrase_starts_the_emergency_path if {
	decision := admission.decision with input as request({"signals": {"phrase_matched": true}})
	decision == by_phrase
}

# The phrase is matched by code. It needs no answer from the classifier.
test_a_matched_phrase_needs_no_classifier if {
	given := object.union(unsigned, {"signals": {"phrase_matched": true, "labels": {}, "suggested": []}})
	decision := admission.decision with input as given
	decision == by_phrase
}

test_the_classifiers_label_starts_the_emergency_path if {
	decision := admission.decision with input as request({"signals": {"labels": {"emergency-in-progress": 0.2}}})
	decision == by_label
}

# Both: both rules are named, and the reason recorded is the phrase, which
# no model had a part in.
test_a_phrase_and_a_label_together_name_both_rules if {
	given := request({"signals": {"phrase_matched": true, "labels": {"emergency-in-progress": 1}}})
	decision := admission.decision with input as given
	decision == in_progress(
		["admission.emergency.label-confirmed", "admission.emergency.phrase-matched"],
		"phrase-matched",
		{"instructions": [act_now, place_unknown], "numbers": unknown_numbers},
	)
}

test_the_emergency_answer_carries_the_countrys_numbers if {
	given := request({"place": {"country": "US"}, "signals": {"phrase_matched": true}})
	decision := admission.decision with input as given
	decision == in_progress(
		["admission.emergency.phrase-matched"],
		"phrase-matched",
		{"instructions": [act_now], "numbers": us_numbers},
	)
}

# The emergency path is exempt from every quota (ADR 0034): its first
# answer is fixed text. Here every limit is broken and both stops are set.
everything_broken := {
	"request": {"bytes": 4001, "audio_seconds": 61},
	"counts": {
		"session": {"briefings_hour": 2, "briefings_day": 4, "runs_in_progress": 1},
		"address": {"briefings_hour": 10, "briefings_day": 30},
		"cloud": {"tokens_today": 200000, "stopped": true, "speech_stopped": true},
	},
}

test_an_emergency_is_exempt_from_every_limit[note] if {
	some note, signals in {
		"by a phrase": {"phrase_matched": true},
		"by the label": {"labels": {"emergency-in-progress": 0.2}},
	}
	given := request(object.union(everything_broken, {"signals": signals}))
	decision := admission.decision with input as given
	decision.outcome == "emergency"
	decision.refusals == []
}

# It does not wait for a time that parses either.
test_an_emergency_needs_no_time[note] if {
	some note, moment in {"no time": null, "a time that is not one": "noon"}
	decision := admission.decision with input as request({"now": moment, "signals": {"phrase_matched": true}})
	decision == by_phrase
}

# The emergency check is made on the request. The later stages read no
# signals.
test_the_later_stages_do_not_read_the_signals[stage] if {
	signals := {"signals": {"phrase_matched": true, "labels": {"emergency-in-progress": 1, "abusive": 1}, "suggested": []}}
	some stage, given in {
		"plan": at_plan("travel", "drive", "drive"),
		"envelope": at_envelope("travel", 10, 10),
	}
	with_signals := admission.decision with input as object.union(given, signals)
	without := admission.decision with input as given
	with_signals == without
	without.outcome == "admit"
}
