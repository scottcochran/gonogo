package langchain_cloud.lib.requirements_test

import data.langchain_cloud.lib.requirements

now := "2026-07-01T00:00:00Z"

# For each domain, the start that is at its horizon exactly, and the start one
# second beyond, counted by hand from "now" above: 72 hours is 4 July,
# 168 hours is 8 July, 336 hours is 15 July, 720 hours is 31 July.
edges := {
	"advisories": ["2026-07-31T00:00:00Z", "2026-07-31T00:00:01Z"],
	"weather": ["2026-07-08T00:00:00Z", "2026-07-08T00:00:01Z"],
	"hazards": ["2026-07-04T00:00:00Z", "2026-07-04T00:00:01Z"],
	"access-and-traffic": ["2026-07-04T00:00:00Z", "2026-07-04T00:00:01Z"],
	"health": ["2026-07-15T00:00:00Z", "2026-07-15T00:00:01Z"],
	"security": ["2026-07-15T00:00:00Z", "2026-07-15T00:00:01Z"],
	"seasonal-and-historical": ["2026-07-08T00:00:00Z", "2026-07-08T00:00:01Z"],
}

test_at_its_horizon_a_domain_is_near[domain] if {
	some domain, starts in edges
	requirements.bands(now, starts[0])[domain] == "near"
}

test_one_second_beyond_its_horizon_a_domain_is_far[domain] if {
	some domain, starts in edges
	requirements.bands(now, starts[1])[domain] == "far"
}

test_a_window_that_has_opened_is_near_for_every_domain if {
	requirements.bands(now, "2026-06-30T00:00:00Z") == {
		"advisories": "near",
		"weather": "near",
		"hazards": "near",
		"access-and-traffic": "near",
		"health": "near",
		"security": "near",
		"seasonal-and-historical": "near",
	}
}

test_a_plan_a_year_ahead_is_far_for_every_domain if {
	requirements.bands(now, "2027-07-01T00:00:00Z") == {
		"advisories": "far",
		"weather": "far",
		"hazards": "far",
		"access-and-traffic": "far",
		"health": "far",
		"security": "far",
		"seasonal-and-historical": "far",
	}
}

# Five days ahead: past the horizon of hazards and roads, inside the rest.
test_lead_times_differ_by_domain if {
	requirements.bands(now, "2026-07-06T00:00:00Z") == {
		"advisories": "near",
		"weather": "near",
		"hazards": "far",
		"access-and-traffic": "far",
		"health": "near",
		"security": "near",
		"seasonal-and-historical": "near",
	}
}

# A time written with an offset is the same instant, so the same answer.
test_an_offset_names_the_same_instant if {
	requirements.bands("2026-06-30T18:00:00-06:00", "2026-07-04T00:00:00Z").hazards == "near"
	requirements.bands("2026-06-30T18:00:00-06:00", "2026-07-04T00:00:01Z").hazards == "far"
}

test_a_time_that_does_not_parse_gives_no_bands[note] if {
	some note, times in {
		"now is a word": ["yesterday", now],
		"start is empty": [now, ""],
		"now is a date": ["2026-07-01", now],
		"start is a number": [now, 1782864000],
		"start is null": [now, null],
	}
	count(requirements.bands(times[0], times[1])) == 0
}

test_a_domain_with_no_horizon_is_left_out if {
	bands := requirements.bands(now, now) with data.langchain_cloud.lead_time.horizon_hours as {"weather": 168}
	bands == {"weather": "near"}
}

test_cells_are_the_rows_at_each_domains_lead_time if {
	cells := requirements.cells("travel", {"weather": "near", "seasonal-and-historical": "far"})
	object.keys(cells) == {"weather", "seasonal-and-historical"}
	[row.sources | some row in cells.weather] == [["us-nws-alerts"], ["us-nws-forecast"], ["us-nhc-outlooks"]]
	[row.requirement | some row in cells["seasonal-and-historical"]] == ["required", "one-of"]
}

test_a_profile_or_a_lead_time_the_table_does_not_have_gives_no_cell if {
	count(requirements.cells("holiday", {"weather": "near"})) == 0
	count(requirements.cells("travel", {"weather": "soon"})) == 0
	count(requirements.cells("travel", {"tides": "near"})) == 0
}
