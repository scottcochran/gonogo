package langchain_cloud.verdict_test

import data.langchain_cloud.sources.sufficiency_test
import data.langchain_cloud.verdict

# When a verdict expires (ADR 0020): the earliest of the first expiry among
# the current findings, the time each source relied on stops being fresh,
# and the time of the decision plus the profile's cap.
#
# The time of the decision is 12:00. Every source was fetched then, unless a
# test says otherwise. The shortest maximum age among the sources a plan for
# tomorrow relies on is one hour: the weather alerts and the earthquake feed
# (typed out in profiles_test.rego and registry_test.rego).

# With no source reported, nothing is relied on and no finding expires. What
# is left is the cap, for every profile.
test_with_nothing_else_the_cap_decides[profile] if {
	some profile, expected in {
		"travel": "2026-07-02T12:00:00Z",
		"camping": "2026-07-02T00:00:00Z",
		"event": "2026-07-02T00:00:00Z",
		"mission": "2026-07-01T18:00:00Z",
		"emergency-response": "2026-07-01T18:00:00Z",
	}
	decision := verdict.decision with input as changed(profile, [], {"sources": []})
	decision.valid_until == expected
}

test_a_source_relied_on_decides_when_it_goes_stale_first[profile] if {
	some profile in ["travel", "camping", "event", "mission", "emergency-response"]
	decision := verdict.decision with input as plan(profile, [])
	decision.valid_until == "2026-07-01T13:00:00Z"
}

# The weather alerts were fetched half an hour before the decision. They are
# good for an hour, so the verdict has half an hour left.
test_an_older_result_brings_the_time_forward if {
	older := {"us-nws-alerts": [sufficiency_test.fetched("us-nws-alerts", "2026-07-01T11:30:00Z")]}
	decision := verdict.decision with input as changed("travel", [], {"sources": sufficiency_test.reports(older)})
	decision == object.union(proceed([]), {"valid_until": "2026-07-01T12:30:00Z"})
}

# A source that is asked and not relied on does not count: the hurricane
# outlooks are only expected of a trip.
test_a_source_not_relied_on_does_not_count if {
	older := {"us-nhc-outlooks": [sufficiency_test.fetched("us-nhc-outlooks", "2026-07-01T06:30:00Z")]}
	decision := verdict.decision with input as changed("travel", [], {"sources": sufficiency_test.reports(older)})
	decision == proceed([])
}

# A stale result is not relied on, so it sets no time. Its domain is short.
test_a_stale_result_sets_no_time if {
	stale := {
		"us-nws-alerts": [sufficiency_test.fetched("us-nws-alerts", "2026-07-01T10:59:59Z")],
		"us-usgs-earthquakes": [sufficiency_test.fetched("us-usgs-earthquakes", "2026-07-01T10:59:59Z")],
	}
	decision := verdict.decision with input as changed("travel", [], {"sources": sufficiency_test.reports(stale)})
	decision.class == "insufficient-information"

	# The next to go stale are those good for six hours.
	decision.valid_until == "2026-07-01T18:00:00Z"
}

test_the_first_expiry_among_current_findings_decides[note] if {
	some note, [findings, expected] in {
		"a finding that ends in twenty minutes": [
			[finding("brief", {"expires": "2026-07-01T12:20:00Z"})],
			"2026-07-01T12:20:00Z",
		],
		"one in the margin that ends in twenty minutes": [
			[finding("brief", {"expires": "2026-07-01T12:20:00Z", "relation": "in-margin"})],
			"2026-07-01T12:20:00Z",
		],
		"one from a low authority that ends in twenty minutes": [
			[finding("brief", {"expires": "2026-07-01T12:20:00Z", "source": {"id": "us-nws-alerts", "tier": 4}})],
			"2026-07-01T12:20:00Z",
		],
		"the earlier of two": [
			[
				finding("later", {"expires": "2026-07-01T12:40:00Z"}),
				finding("sooner", {"expires": "2026-07-01T12:10:00Z"}),
			],
			"2026-07-01T12:10:00Z",
		],
		"a finding that ends after the sources go stale": [
			[finding("long", {"expires": "2026-07-01T14:00:00Z"})],
			"2026-07-01T13:00:00Z",
		],
		"a finding that has already ended": [
			[finding("over", {"expires": "2026-07-01T11:00:00Z"})],
			"2026-07-01T13:00:00Z",
		],
		"a finding with no expiry": [[warning], "2026-07-01T13:00:00Z"],
		"an expiry that is not a time": [[finding("odd", {"expires": "soon"})], "2026-07-01T13:00:00Z"],
	}
	decision := verdict.decision with input as plan("travel", findings)
	decision.valid_until == expected
}

# A responder's findings are not placed, and their expiries still count: the
# time is about the evidence, not the limits.
test_a_responders_verdict_expires_with_its_findings[profile] if {
	findings := [finding("brief", {"expires": "2026-07-01T12:20:00Z"})]
	some profile in responders
	decision := verdict.decision with input as plan(profile, findings)
	decision == object.union(
		short(["verdict.short.profile-limits-not-defined"], [no_limits], []),
		{"valid_until": "2026-07-01T12:20:00Z"},
	)
}

# The cap decides when it comes before everything else: an event's verdict
# holds 12 hours, and a plan two months ahead relies only on sources that
# are good for longer.
test_far_ahead_the_cap_comes_first[profile] if {
	window := {"start": "2026-09-01T12:00:00Z", "end": "2026-09-02T12:00:00Z"}
	some profile, expected in {
		"camping": "2026-07-02T00:00:00Z",
		"event": "2026-07-02T00:00:00Z",
	}
	decision := verdict.decision with input as changed(profile, [], {"envelope": {"window": window}})
	decision.valid_until == expected
}
