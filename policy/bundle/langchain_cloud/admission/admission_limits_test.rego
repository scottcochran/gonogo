package langchain_cloud.admission_test

import data.langchain_cloud.admission

# The quotas and sizes checked on the request (ADR 0034), each at its edge.
#
# For each: the largest fact that is kept, the smallest that is refused,
# and what the refusal says beside its sentence. The numbers are typed out
# here, not read from the limits table.
limit_cases := {
	"stopped": {
		"kept": {"counts": {"cloud": {"stopped": false}}},
		"broken": {"counts": {"cloud": {"stopped": true}}},
		"says": {},
	},
	"daily-budget": {
		"kept": {"counts": {"cloud": {"tokens_today": 199999}}},
		"broken": {"counts": {"cloud": {"tokens_today": 200000}}},
		"says": {"limit": 200000, "retry_at": "2026-07-02T00:00:00Z"},
	},
	"request-size": {
		"kept": {"request": {"bytes": 4000}},
		"broken": {"request": {"bytes": 4001}},
		"says": {"limit": 4000},
	},
	"audio-length": {
		"kept": {"request": {"audio_seconds": 60}},
		"broken": {"request": {"audio_seconds": 61}},
		"says": {"limit": 60},
	},
	# Speech being stopped refuses only a request that has a recording.
	"speech-stopped": {
		"kept": {"counts": {"cloud": {"speech_stopped": true}}, "request": {"audio_seconds": 0}},
		"broken": {"counts": {"cloud": {"speech_stopped": true}}, "request": {"audio_seconds": 1}},
		"says": {},
	},
	"session-briefings-hour": {
		"kept": {"counts": {"session": {"briefings_hour": 1}}},
		"broken": {"counts": {"session": {"briefings_hour": 2}}},
		"says": {"limit": 2, "retry_at": "2026-07-01T13:00:00Z"},
	},
	"session-briefings-day": {
		"kept": {"counts": {"session": {"briefings_day": 3}}},
		"broken": {"counts": {"session": {"briefings_day": 4}}},
		"says": {"limit": 4, "retry_at": "2026-07-02T12:00:00Z"},
	},
	"session-runs": {
		"kept": {"counts": {"session": {"runs_in_progress": 0}}},
		"broken": {"counts": {"session": {"runs_in_progress": 1}}},
		"says": {"limit": 1},
	},
	"address-briefings-hour": {
		"kept": {"counts": {"address": {"briefings_hour": 9}}},
		"broken": {"counts": {"address": {"briefings_hour": 10}}},
		"says": {"limit": 10, "retry_at": "2026-07-01T13:00:00Z"},
	},
	"address-briefings-day": {
		"kept": {"counts": {"address": {"briefings_day": 29}}},
		"broken": {"counts": {"address": {"briefings_day": 30}}},
		"says": {"limit": 30, "retry_at": "2026-07-02T12:00:00Z"},
	},
}

test_there_are_ten_checks_on_a_request if {
	count(limit_cases) == 10
}

test_at_each_limit_the_request_is_admitted[reason] if {
	some reason, case in limit_cases
	decision := admission.decision with input as request(case.kept)
	decision == admitted
}

test_past_each_limit_the_request_is_refused_for_that_reason_alone[reason] if {
	some reason, case in limit_cases
	decision := admission.decision with input as request(case.broken)
	decision == refused([because(reason, case.says)])
}

# Every limit kept at once, each at its edge.
test_every_limit_at_its_edge_at_once_is_admitted if {
	given := request({
		"request": {"bytes": 4000, "audio_seconds": 60},
		"counts": {
			"session": {"briefings_hour": 1, "briefings_day": 3, "runs_in_progress": 0},
			"address": {"briefings_hour": 9, "briefings_day": 29},
			"cloud": {"tokens_today": 199999, "stopped": false, "speech_stopped": false},
		},
	})
	decision := admission.decision with input as given
	decision == admitted
}

# Every reason at once: each is given, in the vocabulary's order, which is
# typed out here. The two labels that refuse are confirmed too.
test_every_reason_is_given_in_one_order if {
	loud := {"signals": {"labels": {"out-of-scope": 0.8, "abusive": 0.8}}}
	given := request(object.union(everything_broken, loud))
	decision := admission.decision with input as given
	decision.outcome == "refuse"
	[refusal.rule | some refusal in decision.refusals] == [
		"admission.refuse.stopped",
		"admission.refuse.daily-budget",
		"admission.refuse.request-size",
		"admission.refuse.audio-length",
		"admission.refuse.speech-stopped",
		"admission.refuse.session-briefings-hour",
		"admission.refuse.session-briefings-day",
		"admission.refuse.session-runs",
		"admission.refuse.address-briefings-hour",
		"admission.refuse.address-briefings-day",
		"admission.refuse.out-of-scope",
		"admission.refuse.abusive",
	]
	decision.rules == sort([refusal.rule | some refusal in decision.refusals])
	decision.guidance == no_place
}

# Well past a limit is refused the same as just past it.
test_far_past_a_limit_is_refused[reason] if {
	some reason, given in {
		"request-size": {"request": {"bytes": 4000000}},
		"session-briefings-hour": {"counts": {"session": {"briefings_hour": 500}}},
		"daily-budget": {"counts": {"cloud": {"tokens_today": 9000000}}},
	}
	decision := admission.decision with input as request(given)
	[refusal.rule | some refusal in decision.refusals] == [sprintf("admission.refuse.%s", [reason])]
}

# ---- The time to try again -------------------------------------------------------------

# The daily budget starts again at the next midnight, by UTC. An hour's
# count has emptied an hour from now, and a day's a day from now.
test_the_time_to_try_again_follows_the_time_of_the_decision[moment] if {
	some moment, expected in {
		"2026-07-01T00:00:00Z": ["2026-07-02T00:00:00Z", "2026-07-01T01:00:00Z", "2026-07-02T00:00:00Z"],
		"2026-07-01T23:59:59Z": ["2026-07-02T00:00:00Z", "2026-07-02T00:59:59Z", "2026-07-02T23:59:59Z"],
		"2026-12-31T18:30:00Z": ["2027-01-01T00:00:00Z", "2026-12-31T19:30:00Z", "2027-01-01T18:30:00Z"],
	}
	given := request({
		"now": moment,
		"counts": {
			"cloud": {"tokens_today": 200000},
			"session": {"briefings_hour": 2},
			"address": {"briefings_day": 30},
		},
	})
	decision := admission.decision with input as given
	[refusal.retry_at | some refusal in decision.refusals] == expected
}

# A reason with no limit and no time says neither.
test_a_reason_with_no_limit_and_no_time_says_neither if {
	decision := admission.decision with input as request({"counts": {"cloud": {"stopped": true}}})
	decision.refusals == [{
		"rule": "admission.refuse.stopped",
		"text": "This service is not taking new requests at the moment.",
	}]
}

# ---- A fact that is not a number -----------------------------------------------------------

# In Rego a word sorts above every number and null below. A count that is
# not a number is neither kept nor broken, so the request is neither
# admitted nor refused for that reason: the default answers.
numeric_facts := {
	"bytes": ["request", "bytes"],
	"audio seconds": ["request", "audio_seconds"],
	"the session's hour": ["counts", "session", "briefings_hour"],
	"the session's day": ["counts", "session", "briefings_day"],
	"the session's runs": ["counts", "session", "runs_in_progress"],
	"the address's hour": ["counts", "address", "briefings_hour"],
	"the address's day": ["counts", "address", "briefings_day"],
	"the cloud's tokens": ["counts", "cloud", "tokens_today"],
}

not_numbers := {"null": null, "a word": "many", "a negative": -1, "true": true, "a list": [1]}

# The fact at a path, alone in the shape of an input.
alone(path, value) := {path[0]: {path[1]: value}} if count(path) == 2

alone(path, value) := {path[0]: {path[1]: {path[2]: value}}} if count(path) == 3

test_a_count_that_is_not_a_number_gets_the_default if {
	defaulted := {[fact, kind] |
		some fact, path in numeric_facts
		some kind, value in not_numbers
		decision := admission.decision with input as request(alone(path, value))
		decision == not_judged
	}
	count(defaulted) == 40
}

# A broken limit beside it is still a named refusal.
test_a_broken_limit_is_named_beside_a_count_that_is_not_a_number if {
	given := request({"request": {"bytes": 4001}, "counts": {"session": {"briefings_hour": "many"}}})
	decision := admission.decision with input as given
	decision == refused([because("request-size", {"limit": 4000})])
}

# A recording of a length that is not a number is not read as "no
# recording" when speech is stopped.
test_speech_stopped_and_a_length_that_is_not_a_number_gets_the_default[kind] if {
	some kind, value in not_numbers
	given := request({"counts": {"cloud": {"speech_stopped": true}}, "request": {"audio_seconds": value}})
	decision := admission.decision with input as given
	decision == not_judged
}

# ---- The stages do not read each other's facts ----------------------------------------------

# The app keeps one set of facts that grows. The request stage does not
# check the run's tokens, and the later stages do not check the request's
# limits again: each limit is checked at the first stage that knows it.
test_the_request_stage_does_not_check_the_runs_tokens if {
	decision := admission.decision with input as request({"counts": {"run": {"tokens": 9000000}}})
	decision == admitted
}

test_the_later_stages_do_not_check_the_requests_limits_again[stage] if {
	some stage, given in {
		"plan": at_plan("travel", "drive", "drive"),
		"envelope": at_envelope("travel", 10, 10),
	}
	grown := object.union(given, everything_broken)
	with_them := admission.decision with input as grown
	without := admission.decision with input as given
	with_them == without
	without.outcome == "admit"
}
