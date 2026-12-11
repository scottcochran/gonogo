package langchain_cloud.verdict_test

import data.langchain_cloud.emergency_test
import data.langchain_cloud.sources.sufficiency_test
import data.langchain_cloud.text_test
import data.langchain_cloud.verdict

# The time of every decision here is 2026-07-01T12:00:00Z, as in the tests
# of the two decisions the verdict reads. The plan's window opens a day
# later and lasts a day.

civilian := ["travel", "camping", "event"]

responders := ["mission", "emergency-response"]

not_judged := {
	"class": "insufficient-information",
	"rules": ["verdict.default"],
	"blockers": [],
	"shortfalls": [],
	"conditions": [],
}

# ---- Building an input -------------------------------------------------------------
#
# The emergency plan comes from the builders in emergency_test.rego, with
# every part in place. The sources come from sufficiency_test.rego: every
# source that can be asked answered just now.

every_source_answers := sufficiency_test.reports({})

# A plan with every source answering, every part of the emergency plan in
# place, and these findings.
plan(profile, findings) := object.union(
	emergency_test.good(profile),
	{"sources": every_source_answers, "findings": findings},
)

# The same, with some parts replaced. A list is replaced whole.
changed(profile, findings, parts) := object.union(plan(profile, findings), parts)

# A warning from the weather service that blocks every civilian profile by
# its levels, and matches no row of what always blocks.
warning := {
	"id": "warning",
	"source": {"id": "us-nws-alerts", "tier": 1},
	"kind": "alert",
	"severity": "Severe",
	"certainty": "Likely",
	"response": "Monitor",
	"method": "mapped",
	"relation": "on-plan",
	"meets": ["destination"],
}

# The warning with some fields replaced.
finding(id, fields) := object.union(warning, object.union(fields, {"id": id}))

# ---- What a verdict looks like ----------------------------------------------------------
#
# The most recent source relied on has a maximum age of one hour, and every
# source was fetched at the time of the decision. So a verdict here expires
# an hour later, unless a test says otherwise.

in_an_hour := "2026-07-01T13:00:00Z"

# Every verdict carries the sentence for its class and the standing notices
# (ADR 0020). The words are typed out once, in text_test.rego, and read from
# there: not from the table the verdict reads.
standing := [{"key": key, "text": words} | some [key, words] in text_test.expected_notices]

# What every answer for a class ends with.
ending[class] := {"valid_until": in_an_hour, "sentence": sentence, "notices": standing} if {
	some class, sentence in text_test.expected_verdicts
}

proceed(conditions) := object.union(
	{
		"class": "proceed",
		"rules": ["verdict.proceed"],
		"blockers": [],
		"shortfalls": [],
		"conditions": conditions,
	},
	ending.proceed,
)

blocked(rules, blockers, shortfalls, conditions) := object.union(
	{
		"class": "do-not-proceed",
		"rules": rules,
		"blockers": blockers,
		"shortfalls": shortfalls,
		"conditions": conditions,
	},
	ending["do-not-proceed"],
)

short(rules, shortfalls, conditions) := object.union(
	{
		"class": "insufficient-information",
		"rules": rules,
		"blockers": [],
		"shortfalls": shortfalls,
		"conditions": conditions,
	},
	ending["insufficient-information"],
)

no_limits := {"rule": "verdict.short.profile-limits-not-defined"}

# ---- Golden cases ------------------------------------------------------------------

test_there_are_golden_cases if {
	count(data.fixtures.verdict) > 0
}

test_golden_case[name] if {
	some name, fixture in data.fixtures.verdict
	decision := verdict.decision with input as fixture.input
	decision == fixture.decision
}

# ---- The default --------------------------------------------------------------------

test_an_input_that_cannot_be_judged_gets_the_default[note] if {
	some note, given in {
		"nothing": {},
		"a profile that is not one": changed("holiday", [], {}),
		"a profile that is a number": changed("travel", [], {"profile": 7}),
		"no time": changed("travel", [], {"now": null}),
		"a time that is not one": changed("travel", [], {"now": "noon"}),
		"findings that are a word": changed("travel", [], {"findings": "none"}),
		"findings that are null": changed("travel", [], {"findings": null}),
		"findings that are an empty word": changed("travel", [], {"findings": ""}),
		"findings that are an empty record": changed("travel", [], {"findings": {}}),
		"a responder with findings that are an empty record": changed("mission", [], {"findings": {}}),
		"a responder with findings that are a word": changed("mission", [], {"findings": "none"}),
	}
	decision := verdict.decision with input as given
	decision == not_judged
}

test_with_no_findings_key_the_answer_is_the_default[profile] if {
	some profile in ["travel", "mission"]
	given := object.union(emergency_test.good(profile), {"sources": every_source_answers})
	decision := verdict.decision with input as given
	decision == not_judged
}

# ---- Positive: every condition of its own ------------------------------------------------

test_nothing_found_and_everything_in_place_is_proceed[profile] if {
	some profile in civilian
	decision := verdict.decision with input as plan(profile, [])
	decision == proceed([])
}

test_every_source_reporting_nothing_is_proceed[profile] if {
	some profile in civilian
	decision := verdict.decision with input as changed(profile, [], {"sources": sufficiency_test.all_nothing})
	decision == proceed([])
}

# A positive verdict carries its conditions, and is still positive.
test_proceed_carries_its_conditions[profile] if {
	findings := [
		finding("in-the-margin", {"relation": "in-margin", "severity": "Extreme", "certainty": "Observed"}),
		finding("past-years", {"kind": "baseline", "certainty": "Possible"}),
		finding("minor", {"severity": "Minor"}),
	]
	some profile in civilian
	decision := verdict.decision with input as plan(profile, findings)
	decision == proceed([
		{"finding": "in-the-margin", "rule": "verdict.condition.in-margin"},
		{"finding": "past-years", "rule": "verdict.condition.baseline"},
		{"finding": "minor", "rule": "verdict.condition.below-severity"},
	])
}

# ---- Negative first ------------------------------------------------------------------------

test_one_blocking_finding_is_do_not_proceed[profile] if {
	some profile in civilian
	decision := verdict.decision with input as plan(profile, [warning])
	decision == blocked(
		["verdict.blocks.threshold"],
		[{"rule": "verdict.blocks.threshold", "finding": "warning"}],
		[],
		[],
	)
}

both_lost := [{"role": "primary", "lost": true}, {"role": "alternate", "lost": true, "independent": true}]

no_way_out := [
	{"rule": "verdict.short.emergency", "element": "egress-primary"},
	{"rule": "verdict.short.emergency", "element": "egress-alternate"},
]

test_every_way_out_lost_is_do_not_proceed[profile] if {
	some profile in civilian
	decision := verdict.decision with input as changed(profile, [], {"routes": {"egress": both_lost}})
	decision == blocked(["verdict.blocks.egress-lost"], [{"rule": "verdict.blocks.egress-lost"}], no_way_out, [])
}

# One blocker is enough, even with sources missing. The verdict still lists
# what was short, what is unsettled and every condition (ADR 0030).
test_a_negative_verdict_lists_everything_else_too[profile] if {
	findings := [
		finding("in-the-margin", {"relation": "in-margin"}),
		warning,
		finding("unknown", {"severity": "Unknown"}),
		finding("closed", {"kind": "closure", "severity": "Minor"}),
	]
	some profile in civilian
	given := changed(profile, findings, {
		"sources": sufficiency_test.without({"us-nws-alerts"}),
		"routes": {"egress": both_lost},
	})
	decision := verdict.decision with input as given
	decision == blocked(
		["verdict.blocks.closure", "verdict.blocks.egress-lost", "verdict.blocks.threshold"],
		[
			{"rule": "verdict.blocks.egress-lost"},
			{"rule": "verdict.blocks.threshold", "finding": "warning"},
			{"rule": "verdict.blocks.closure", "finding": "closed"},
		],
		[
			{"rule": "verdict.short.domain", "domain": "weather", "sources": ["us-nws-alerts"]},
			{"rule": "verdict.short.emergency", "element": "egress-primary"},
			{"rule": "verdict.short.emergency", "element": "egress-alternate"},
			{"rule": "verdict.short.unsettled", "finding": "unknown"},
		],
		[{"finding": "in-the-margin", "rule": "verdict.condition.in-margin"}],
	)
}

# ---- Then insufficient -----------------------------------------------------------------------

test_a_required_source_that_did_not_answer_is_insufficient[profile] if {
	some profile in civilian
	given := changed(profile, [], {"sources": sufficiency_test.without({"us-nws-alerts"})})
	decision := verdict.decision with input as given
	decision == short(
		["verdict.short.domain"],
		[{"rule": "verdict.short.domain", "domain": "weather", "sources": ["us-nws-alerts"]}],
		[],
	)
}

test_a_missing_part_of_the_emergency_plan_is_insufficient[profile] if {
	some profile in civilian
	given := changed(profile, [], {"routes": {"egress": [emergency_test.primary]}, "facilities": []})
	decision := verdict.decision with input as given
	decision == short(
		["verdict.short.emergency"],
		[
			{"rule": "verdict.short.emergency", "element": "egress-alternate"},
			{"rule": "verdict.short.emergency", "element": "hospital"},
		],
		[],
	)
}

test_a_finding_that_cannot_be_settled_is_insufficient[profile] if {
	findings := [finding("unknown", {"severity": "Unknown"}), finding("minor", {"severity": "Minor"})]
	some profile in civilian
	decision := verdict.decision with input as plan(profile, findings)
	decision == short(
		["verdict.short.unsettled"],
		[{"rule": "verdict.short.unsettled", "finding": "unknown"}],
		[{"finding": "minor", "rule": "verdict.condition.below-severity"}],
	)
}

# With no source reported at all, every domain with a required row is short,
# and each is named with the sources it wanted. The rows are those typed out
# in profiles_test.rego for a trip that starts tomorrow: advisories and the
# baselines are only expected then, so they are not short. With no source
# relied on, the verdict holds for the profile's cap of 24 hours.
test_with_no_source_reported_the_short_domains_are_named if {
	decision := verdict.decision with input as changed("travel", [], {"sources": []})
	decision == object.union(
		short(
			["verdict.short.domain"],
			[
				{"rule": "verdict.short.domain", "domain": "weather", "sources": ["us-nws-alerts", "us-nws-forecast"]},
				{
					"rule": "verdict.short.domain",
					"domain": "hazards",
					"sources": ["us-nifc-wildfires", "us-usgs-earthquakes"],
				},
				{
					"rule": "verdict.short.domain",
					"domain": "access-and-traffic",
					"sources": ["us-dot-work-zones", "us-nps-alerts"],
				},
				{"rule": "verdict.short.domain", "domain": "health", "sources": ["us-cdc-health-alerts"]},
				{"rule": "verdict.short.domain", "domain": "security", "sources": ["us-dhs-ntas"]},
			],
			[],
		),
		{"valid_until": "2026-07-02T12:00:00Z"},
	)
}

# A window that opens in a year OPA cannot count to: the sufficiency check
# gives its own default. That is named, and it is never a pass.
test_a_sufficiency_check_that_was_not_made_is_named if {
	window := {"start": "9999-01-01T00:00:00Z", "end": "9999-01-02T00:00:00Z"}
	decision := verdict.decision with input as changed("travel", [], {"envelope": {"window": window}})
	decision.class == "insufficient-information"
	decision.rules == ["verdict.short.emergency", "verdict.short.sources-not-judged"]
	decision.shortfalls == [
		{"rule": "verdict.short.sources-not-judged"},
		{"rule": "verdict.short.emergency", "element": "check-ins"},
	]
	decision.valid_until == "2026-07-02T12:00:00Z"
}

# ---- The responder profiles are held (ADR 0030) --------------------------------------------------

test_a_responder_with_everything_in_place_is_still_insufficient[profile] if {
	some profile in responders
	decision := verdict.decision with input as plan(profile, [])
	decision == short(["verdict.short.profile-limits-not-defined"], [no_limits], [])
}

# Their findings are placed nowhere: nothing blocks, nothing is a condition,
# and the one shortfall stands for them all.
test_a_responders_findings_are_not_placed[profile] if {
	findings := [
		warning,
		finding("extreme", {"severity": "Extreme", "certainty": "Observed", "response": "Evacuate"}),
		finding("closed", {"kind": "closure"}),
		finding("unknown", {"severity": "Unknown"}),
		finding("in-the-margin", {"relation": "in-margin"}),
	]
	some profile in responders
	decision := verdict.decision with input as plan(profile, findings)
	decision == short(["verdict.short.profile-limits-not-defined"], [no_limits], [])
}

# Every way out lost does not make a responder's verdict negative. The parts
# of the emergency plan it leaves missing are still listed.
test_a_responder_with_every_way_out_lost_is_still_insufficient[profile] if {
	some profile in responders
	decision := verdict.decision with input as changed(profile, [warning], {"routes": {"egress": both_lost}})
	decision == short(
		["verdict.short.emergency", "verdict.short.profile-limits-not-defined"],
		[
			no_limits,
			{"rule": "verdict.short.emergency", "element": "egress-primary"},
			{"rule": "verdict.short.emergency", "element": "egress-alternate"},
		],
		[],
	)
}

test_a_responders_missing_sources_are_still_listed[profile] if {
	some profile in responders
	given := changed(profile, [], {"sources": sufficiency_test.without({"us-nws-alerts"})})
	decision := verdict.decision with input as given
	decision == short(
		["verdict.short.domain", "verdict.short.profile-limits-not-defined"],
		[no_limits, {"rule": "verdict.short.domain", "domain": "weather", "sources": ["us-nws-alerts"]}],
		[],
	)
}
