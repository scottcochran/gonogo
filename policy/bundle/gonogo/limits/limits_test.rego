package gonogo.limits_test

import data.gonogo.limits

# Every limit, written out a second time (ADR 0040), as "<part>/<key>". The
# tests do not take their expected values from the data, so a change to the
# table breaks them and must be made here in the same commit.
expected_limits := {
	"request/max_bytes": 4000,
	"request/max_audio_seconds": 60,
	"session/briefings_per_hour": 2,
	"session/briefings_per_day": 4,
	"session/runs_at_once": 1,
	"session/exports_per_day": 4,
	"address/briefings_per_hour": 10,
	"address/briefings_per_day": 30,
	"cloud/tokens_per_day": 200000,
	"run/tokens_per_run": 60000,
	"run/deadline_seconds": 120,
	"export/max_zoom": 15,
	"export/max_tiles": 2000,
	"summary/regenerations": 1,
	"retention/days": 7,
}

actual_limits[sprintf("%s/%s", [part, key])] := value if {
	some part, keys in limits
	some key, value in keys
}

test_each_limit_is_as_expected[cell] if {
	some cell, expected in expected_limits
	actual_limits[cell] == expected
}

# Many people share one network address, so its limits are the generous
# ones (ADR 0034).
test_an_address_is_allowed_more_than_a_session if {
	expected_limits["address/briefings_per_hour"] > expected_limits["session/briefings_per_hour"]
	expected_limits["address/briefings_per_day"] > expected_limits["session/briefings_per_day"]
}

# One run cannot spend the whole day's budget.
test_a_run_is_allowed_less_than_a_day if {
	expected_limits["run/tokens_per_run"] < expected_limits["cloud/tokens_per_day"]
}
