package langchain_cloud.lib.units_test

import data.langchain_cloud.lib.units

# One hour after midnight, by the clock OPA parses times with.
test_an_hour_is_an_hour_of_parsed_time if {
	time.parse_rfc3339_ns("2026-07-01T01:00:00Z") - time.parse_rfc3339_ns("2026-07-01T00:00:00Z") == units.hour_ns
	units.hour_ns == 3600000000000
}

# Midnight to midnight.
test_a_day_is_a_day_of_parsed_time if {
	time.parse_rfc3339_ns("2026-07-02T00:00:00Z") - time.parse_rfc3339_ns("2026-07-01T00:00:00Z") == units.day_ns
	units.day_ns == 86400000000000
}

test_a_kilometre_is_a_thousand_metres if {
	units.km_m == 1000
}
