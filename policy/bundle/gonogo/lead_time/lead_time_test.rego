package gonogo.lead_time_test

import data.gonogo.lead_time

# Each domain's horizon in hours, written out a second time (ADR 0040).
# cells_test.rego checks that this table and the data name the same domains.
expected_horizon_hours := {
	"advisories": 720,
	"weather": 168,
	"hazards": 72,
	"access-and-traffic": 72,
	"health": 336,
	"security": 336,
	"seasonal-and-historical": 168,
}

test_each_horizon_is_as_expected[domain] if {
	some domain, hours in expected_horizon_hours
	lead_time.horizon_hours[domain] == hours
}

# Two weeks, as the sentence in text.far_ahead says (ADR 0055).
test_the_time_to_check_again_is_two_weeks if {
	lead_time.check_again_hours == 14 * 24
}
