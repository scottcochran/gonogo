package langchain_cloud.verdict_test

import data.langchain_cloud.profiles
import data.langchain_cloud.verdict

# Rules the shipped tables cannot show, and proof that each cell is live.
#
# Every shipped profile with limits lets an extracted finding block and
# bars a baseline, and the three share their rows of what always blocks.
# The rules must hold for other tables too. Each test here gives the travel
# profile a thresholds table of its own, typed out below, and keeps its
# shipped requirements and emergency tables, which the verdict also reads.
#
# Moving a cell must change an outcome (ADR 0040): each test names the cell
# it moves and shows the same finding placed differently.

limits := {
	"mode": "thresholds",
	"severity": "Severe",
	"certainty": "Likely",
	"min_tier": 2,
	"extracted_may_block": true,
	"baseline_may_block": false,
	"valid_for_hours": 24,
	"always": [],
}

closure_first := [
	row("closure", ["Evacuate", "None"], 2),
	row("evacuation", ["Evacuate"], 2),
]

evacuation_first := [closure_first[1], closure_first[0]]

# A row that matches a closure of the destination.
row(name, responses, min_tier) := {
	"name": name,
	"kinds": ["closure"],
	"responses": responses,
	"meets": ["destination"],
	"min_tier": min_tier,
}

# The travel profile with this thresholds table.
with_limits(table) := {"travel": {
	"requirements": profiles.travel.requirements,
	"emergency": profiles.travel.emergency,
	"thresholds": table,
}}

blocks_by_levels(id) := blocked(
	["verdict.blocks.threshold"],
	[{"rule": "verdict.blocks.threshold", "finding": id}],
	[],
	[],
)

is_condition(id, rule) := proceed([{"finding": id, "rule": rule}])

# The table above places the warning as the shipped travel table does.
test_the_table_of_this_file_blocks_the_warning if {
	decision := verdict.decision with input as plan("travel", [warning])
		with profiles as with_limits(limits)
	decision == blocks_by_levels("warning")
}

# ---- Each cell is live -------------------------------------------------------------------

test_moving_the_severity_moves_a_finding[note] if {
	some note, [level, severity, expected] in {
		"up a level, a severe finding is a condition": [
			"Extreme", "Severe",
			is_condition("moved", "verdict.condition.below-severity"),
		],
		"up a level, an extreme finding blocks": ["Extreme", "Extreme", blocks_by_levels("moved")],
		"down a level, a moderate finding blocks": ["Moderate", "Moderate", blocks_by_levels("moved")],
		"down a level, a minor finding is a condition": [
			"Moderate", "Minor",
			is_condition("moved", "verdict.condition.below-severity"),
		],
		"at the lowest, a minor finding blocks": ["Minor", "Minor", blocks_by_levels("moved")],
	}
	decision := verdict.decision with input as plan("travel", [finding("moved", {"severity": severity})])
		with profiles as with_limits(object.union(limits, {"severity": level}))
	decision == expected
}

test_moving_the_certainty_moves_a_finding[note] if {
	some note, [level, certainty, expected] in {
		"up a level, a likely finding is a condition": [
			"Observed", "Likely",
			is_condition("moved", "verdict.condition.below-certainty"),
		],
		"up a level, an observed finding blocks": ["Observed", "Observed", blocks_by_levels("moved")],
		"down a level, a possible finding blocks": ["Possible", "Possible", blocks_by_levels("moved")],
		"down a level, an unlikely finding is a condition": [
			"Possible", "Unlikely",
			is_condition("moved", "verdict.condition.below-certainty"),
		],
		"at the lowest, an unlikely finding blocks": ["Unlikely", "Unlikely", blocks_by_levels("moved")],
	}
	decision := verdict.decision with input as plan("travel", [finding("moved", {"certainty": certainty})])
		with profiles as with_limits(object.union(limits, {"certainty": level}))
	decision == expected
}

test_moving_the_tier_moves_a_finding[note] if {
	some note, [min_tier, tier, expected] in {
		"only the highest: the highest blocks": [1, 1, blocks_by_levels("moved")],
		"only the highest: the second is a condition": [1, 2, is_condition("moved", "verdict.condition.low-tier")],
		"down to the third: the third blocks": [3, 3, blocks_by_levels("moved")],
		"down to the third: the fourth is a condition": [3, 4, is_condition("moved", "verdict.condition.low-tier")],
		"every tier: the fourth blocks": [4, 4, blocks_by_levels("moved")],
	}
	f := finding("moved", {"source": {"id": "us-nws-alerts", "tier": tier}})
	decision := verdict.decision with input as plan("travel", [f])
		with profiles as with_limits(object.union(limits, {"min_tier": min_tier}))
	decision == expected
}

# Where a finding read from prose may not block, it is a condition, by a row
# and by its levels alike, and whatever its levels.
test_a_profile_may_bar_extracted_findings[note] if {
	some note, [fields, always] in {
		"by its levels": [{}, []],
		"at the highest levels": [{"severity": "Extreme", "certainty": "Observed"}, []],
		"with levels Unknown": [{"severity": "Unknown", "certainty": "Unknown"}, []],
		"by a row": [{"kind": "closure", "response": "None"}, closure_first],
	}
	f := finding("read-from-prose", object.union(fields, {"method": "extracted"}))
	decision := verdict.decision with input as plan("travel", [f])
		with profiles as with_limits(object.union(
			limits,
			{"extracted_may_block": false, "always": always},
		))
	decision == is_condition("read-from-prose", "verdict.condition.extracted")
}

# The bar is on extracted findings only: a mapped one still blocks.
test_a_profile_that_bars_extracted_findings_still_blocks_on_mapped_ones if {
	decision := verdict.decision with input as plan("travel", [warning])
		with profiles as with_limits(object.union(limits, {"extracted_may_block": false}))
	decision == blocks_by_levels("warning")
}

# A flag that is neither true nor false allows nothing and bars nothing: the
# finding is unsettled.
test_a_flag_that_is_not_a_flag_settles_nothing[flag] if {
	some flag, f in {
		"extracted_may_block": finding("odd", {"method": "extracted"}),
		"baseline_may_block": finding("odd", {"kind": "baseline"}),
	}
	decision := verdict.decision with input as plan("travel", [f])
		with profiles as with_limits(object.union(limits, {flag: "sometimes"}))
	decision == short(["verdict.short.unsettled"], [{"rule": "verdict.short.unsettled", "finding": "odd"}], [])
}

# A baseline blocks only where the profile says so (ADR 0025).
test_a_profile_may_let_a_baseline_block[note] if {
	some note, [flag, fields, expected] in {
		"barred, it is a condition": [false, {}, is_condition("past-years", "verdict.condition.baseline")],
		"allowed, it blocks by its levels": [true, {}, blocks_by_levels("past-years")],
		"allowed, and below a level, it is a condition": [
			true, {"certainty": "Possible"},
			is_condition("past-years", "verdict.condition.below-certainty"),
		],
	}
	f := finding("past-years", object.union(fields, {"kind": "baseline"}))
	decision := verdict.decision with input as plan("travel", [f])
		with profiles as with_limits(object.union(limits, {"baseline_may_block": flag}))
	decision == expected
}

test_moving_the_cap_moves_the_expiry[note] if {
	some note, [hours, expected] in {
		"two hours": [2, "2026-07-01T14:00:00Z"],
		"a week": [168, "2026-07-08T12:00:00Z"],
	}
	decision := verdict.decision with input as changed("travel", [], {"sources": []})
		with profiles as with_limits(object.union(limits, {"valid_for_hours": hours}))
	decision.valid_until == expected
}

# A cap that is not a number of hours gives no expiry, and so no verdict.
test_a_cap_that_is_not_a_number_gets_the_default[note] if {
	some note, hours in {"nought": 0, "a word": "a day", "null": null}
	decision := verdict.decision with input as plan("travel", [])
		with profiles as with_limits(object.union(limits, {"valid_for_hours": hours}))
	decision == not_judged
}

# ---- What always blocks is a table -------------------------------------------------------

closed := finding("closed", {"kind": "closure", "response": "Evacuate", "severity": "Minor"})

test_with_no_rows_nothing_always_blocks if {
	decision := verdict.decision with input as plan("travel", [closed])
		with profiles as with_limits(limits)
	decision == is_condition("closed", "verdict.condition.below-severity")
}

test_the_order_of_the_rows_names_the_rule[note] if {
	some note, [always, rule] in {
		"closure first": [closure_first, "verdict.blocks.closure"],
		"evacuation first": [evacuation_first, "verdict.blocks.evacuation"],
	}
	decision := verdict.decision with input as plan("travel", [closed])
		with profiles as with_limits(object.union(limits, {"always": always}))
	decision == blocked([rule], [{"rule": rule, "finding": "closed"}], [], [])
}

# A row has its own tier. It may accept an authority the levels do not.
test_a_row_may_accept_a_lower_authority_than_the_levels_do if {
	always := [row("any-closure", ["Evacuate"], 4)]
	f := object.union(closed, {"source": {"id": "us-nws-alerts", "tier": 4}})
	decision := verdict.decision with input as plan("travel", [f])
		with profiles as with_limits(object.union(limits, {"always": always}))
	decision == blocked(
		["verdict.blocks.any-closure"],
		[{"rule": "verdict.blocks.any-closure", "finding": "closed"}],
		[],
		[],
	)
}

# A row may name a baseline, and then it blocks whatever the flag says.
test_a_row_may_name_a_baseline if {
	always := [object.union(row("history", ["Monitor"], 2), {"kinds": ["baseline"]})]
	decision := verdict.decision with input as plan("travel", [finding("past-years", {"kind": "baseline"})])
		with profiles as with_limits(object.union(limits, {"always": always}))
	decision == blocked(
		["verdict.blocks.history"],
		[{"rule": "verdict.blocks.history", "finding": "past-years"}],
		[],
		[],
	)
}

# ---- A table that says nothing usable ---------------------------------------------------------

test_a_mode_that_is_not_one_gets_the_default[note] if {
	some note, table in {
		"a mode this policy does not know": object.union(limits, {"mode": "someday"}),
		"no mode": {"valid_for_hours": 24},
		"an empty table": {},
	}
	decision := verdict.decision with input as plan("travel", [warning])
		with profiles as with_limits(table)
	decision == not_judged
}

test_a_profile_with_no_thresholds_table_gets_the_default if {
	decision := verdict.decision with input as plan("travel", [warning])
		with profiles as {"travel": {
			"requirements": profiles.travel.requirements,
			"emergency": profiles.travel.emergency,
		}}
	decision == not_judged
}

# A profile may be held whatever else its table says: nothing is placed.
test_any_profile_may_be_held if {
	decision := verdict.decision with input as plan("travel", [warning])
		with profiles as with_limits({"mode": "not-designed", "valid_for_hours": 24})
	decision == short(["verdict.short.profile-limits-not-defined"], [no_limits], [])
}

# ---- The two decisions the verdict reads ---------------------------------------------------------

# With no emergency table the emergency check gives its own default. That is
# named, and it is never a pass.
test_an_emergency_check_that_was_not_made_is_named if {
	decision := verdict.decision with input as plan("travel", [])
		with profiles as {"travel": {
			"requirements": profiles.travel.requirements,
			"thresholds": limits,
		}}
	decision == short(["verdict.short.emergency-not-judged"], [{"rule": "verdict.short.emergency-not-judged"}], [])
}

# A row with a requirement the sufficiency check does not know fails its
# domain and names no source. The shortfall then names none either.
test_a_domain_that_is_short_of_no_named_source_is_still_short if {
	row := {"requirement": "preferred", "sources": ["us-nws-alerts"], "min_tier": 1, "max_age_hours": 1}
	requirements := object.union(profiles.travel.requirements, {"weather": {"near": [row]}})
	decision := verdict.decision with input as plan("travel", [])
		with profiles as {"travel": {
			"requirements": requirements,
			"emergency": profiles.travel.emergency,
			"thresholds": limits,
		}}
	decision == short(["verdict.short.domain"], [{"rule": "verdict.short.domain", "domain": "weather"}], [])
}
