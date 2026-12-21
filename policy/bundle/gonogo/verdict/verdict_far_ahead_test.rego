package gonogo.verdict_test

import data.gonogo.text_test
import data.gonogo.verdict

# A plan more than two weeks away says so first, and says to check again
# (ADR 0055). Every decision here is made at 2026-07-01T12:00:00Z.

early_then_standing := [notice |
	early := [{"key": key, "text": words} | some [key, words] in text_test.expected_far_ahead]
	some part in [early, standing]
	some notice in part
]

starting(start) := {"envelope": {"window": {"start": start, "end": "2026-09-02T12:00:00Z"}}}

test_one_second_beyond_two_weeks_the_notice_comes_first[profile] if {
	some profile in ["travel", "camping", "event", "mission", "emergency-response"]
	decision := verdict.decision with input as changed(profile, [], starting("2026-07-15T12:00:01Z"))
	decision.notices == early_then_standing
}

test_at_two_weeks_or_less_there_is_none[start] if {
	some start in ["2026-07-15T12:00:00Z", "2026-07-08T12:00:00Z", "2026-07-02T12:00:00Z", "2026-06-30T12:00:00Z"]
	decision := verdict.decision with input as changed("travel", [], starting(start))
	decision.notices == standing
}

# It is said with a blocker too: what blocks today may be gone by then.
test_a_blocked_plan_far_ahead_carries_it_too if {
	decision := verdict.decision with input as changed("travel", [warning], starting("2026-08-01T12:00:00Z"))
	decision.class == "do-not-proceed"
	decision.notices == early_then_standing
}

test_a_start_that_is_not_a_time_adds_none_and_gives_no_proceed if {
	decision := verdict.decision with input as changed("travel", [], starting("in August"))
	decision.class == "insufficient-information"
	decision.notices == standing
}
