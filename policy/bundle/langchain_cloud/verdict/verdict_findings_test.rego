package langchain_cloud.verdict_test

import data.langchain_cloud.verdict

# Findings whose facts do not add up, and the edges of "current".
#
# A finding blocks, or is a condition, only by a positive test. One that no
# test places is unsettled, and the verdict cannot be positive. The schema
# rejects most of these inputs; the policy must still not read them as
# harmless.

test_a_finding_that_cannot_be_placed_is_unsettled[note] if {
	some note, fields in {
		"severity Unknown": {"severity": "Unknown"},
		"certainty Unknown": {"certainty": "Unknown"},
		"both Unknown": {"severity": "Unknown", "certainty": "Unknown"},
		"a severity in lower case": {"severity": "severe"},
		"a severity that is null": {"severity": null},
		"a certainty that is a number": {"certainty": 3},
		"a tier that is a word": {"source": {"id": "us-nws-alerts", "tier": "1"}},
		"a tier of nought": {"source": {"id": "us-nws-alerts", "tier": 0}},
		"a tier of five": {"source": {"id": "us-nws-alerts", "tier": 5}},
		"a source that is a word": {"source": "us-nws-alerts"},
		"a relation that is not one": {"relation": "nearby"},
		"a method that is not one": {"method": "guessed"},
		"a kind that is not one": {"kind": "rumour"},
		"an expiry that is not a time": {"expires": "soon"},
		"an expiry that is null": {"expires": null},
	}
	decision := verdict.decision with input as plan("travel", [finding("odd", fields)])
	decision == short(["verdict.short.unsettled"], [{"rule": "verdict.short.unsettled", "finding": "odd"}], [])
}

# A field left out is not read as low, or as absent. Each of these is the
# warning with one field removed.
test_a_finding_with_a_field_left_out_is_unsettled[field] if {
	some field in ["source", "kind", "severity", "certainty", "method", "relation"]
	f := {key: value |
		some key, value in warning
		key in ({"id", "source", "kind", "severity", "certainty", "response", "method", "relation", "meets"} - {field})
	}
	count(f) == 8
	decision := verdict.decision with input as plan("travel", [f])
	decision == short(["verdict.short.unsettled"], [{"rule": "verdict.short.unsettled", "finding": "warning"}], [])
}

# The response and the parts of the plan are read only by the rows of what
# always blocks. Without them the warning still blocks by its levels.
test_a_warning_with_no_response_still_blocks_by_its_levels[field] if {
	some field in ["response", "meets"]
	f := {key: value |
		some key, value in warning
		key in ({"id", "source", "kind", "severity", "certainty", "response", "method", "relation", "meets"} - {field})
	}
	count(f) == 8
	decision := verdict.decision with input as plan("travel", [f])
	decision.blockers == [{"rule": "verdict.blocks.threshold", "finding": "warning"}]
}

# A finding that could not block at any level is a condition even when its
# levels are Unknown: there is nothing left to settle.
test_a_finding_that_cannot_block_is_a_condition_whatever_its_levels[note] if {
	unknown := {"severity": "Unknown", "certainty": "Unknown"}
	some note, [fields, rule] in {
		"in the margin": [{"relation": "in-margin"}, "verdict.condition.in-margin"],
		"from a low authority": [{"source": {"id": "us-nws-alerts", "tier": 4}}, "verdict.condition.low-tier"],
		"about past years": [{"kind": "baseline"}, "verdict.condition.baseline"],
		"expired": [{"expires": "2026-07-01T11:59:59Z"}, "verdict.condition.expired"],
	}
	decision := verdict.decision with input as plan("travel", [finding("odd", object.union(fields, unknown))])
	decision == proceed([{"finding": "odd", "rule": rule}])
}

# The first reason that applies names the condition.
test_the_first_reason_names_the_condition[note] if {
	some note, [fields, rule] in {
		"expired, and in the margin": [
			{"expires": "2026-07-01T11:00:00Z", "relation": "in-margin"},
			"verdict.condition.expired",
		],
		"in the margin, and about past years": [
			{"relation": "in-margin", "kind": "baseline"},
			"verdict.condition.in-margin",
		],
		"about past years, and from a low authority": [
			{"kind": "baseline", "source": {"id": "us-nws-alerts", "tier": 3}},
			"verdict.condition.baseline",
		],
		"from a low authority, and minor": [
			{"source": {"id": "us-nws-alerts", "tier": 3}, "severity": "Minor"},
			"verdict.condition.low-tier",
		],
		"minor, and unlikely": [
			{"severity": "Minor", "certainty": "Unlikely"},
			"verdict.condition.below-severity",
		],
		"severe, and unlikely": [{"certainty": "Unlikely"}, "verdict.condition.below-certainty"],
	}
	decision := verdict.decision with input as plan("travel", [finding("odd", fields)])
	decision == proceed([{"finding": "odd", "rule": rule}])
}

# ---- Current, or expired ---------------------------------------------------------------
#
# The time of the decision is 12:00:00. A finding that ends at that second
# has ended.

test_a_finding_is_current_until_the_second_it_expires[note] if {
	some note, [expires, until, expected] in {
		"an hour ago": ["2026-07-01T11:00:00Z", in_an_hour, "condition"],
		"this second": ["2026-07-01T12:00:00Z", in_an_hour, "condition"],
		"in one second": ["2026-07-01T12:00:01Z", "2026-07-01T12:00:01Z", "blocker"],
		"tomorrow": ["2026-07-02T12:00:00Z", in_an_hour, "blocker"],
	}
	decision := verdict.decision with input as plan("travel", [finding("dated", {"expires": expires})])
	decision == {
		"condition": proceed([{"finding": "dated", "rule": "verdict.condition.expired"}]),
		"blocker": object.union(
			blocked(["verdict.blocks.threshold"], [{"rule": "verdict.blocks.threshold", "finding": "dated"}], [], []),
			{"valid_until": until},
		),
	}[expected]
}

# ---- A finding with no id ------------------------------------------------------------------
#
# A blocker and a shortfall may stand without the id. A condition is cited
# by it, so a finding with no id is not made a condition: it is unsettled.

test_a_blocking_finding_with_no_id_still_blocks[note] if {
	some note, id in {"a number": 7, "empty": "", "null": null, "a list": ["a"]}
	decision := verdict.decision with input as plan("travel", [object.union(warning, {"id": id})])
	decision == blocked(["verdict.blocks.threshold"], [{"rule": "verdict.blocks.threshold"}], [], [])
}

test_a_would_be_condition_with_no_id_is_unsettled[note] if {
	some note, id in {"a number": 7, "empty": "", "null": null, "a list": ["a"]}
	f := object.union(warning, {"id": id, "relation": "in-margin"})
	decision := verdict.decision with input as plan("travel", [f])
	decision == short(["verdict.short.unsettled"], [{"rule": "verdict.short.unsettled"}], [])
}

# A finding that is not a record at all.
test_a_finding_that_is_a_word_is_unsettled if {
	decision := verdict.decision with input as plan("travel", ["a warning", warning])
	decision == blocked(
		["verdict.blocks.threshold"],
		[{"rule": "verdict.blocks.threshold", "finding": "warning"}],
		[{"rule": "verdict.short.unsettled"}],
		[],
	)
}

# Two findings with one id are both listed.
test_two_findings_with_one_id_are_both_listed if {
	decision := verdict.decision with input as plan("travel", [warning, warning])
	decision.blockers == [
		{"rule": "verdict.blocks.threshold", "finding": "warning"},
		{"rule": "verdict.blocks.threshold", "finding": "warning"},
	]
}
