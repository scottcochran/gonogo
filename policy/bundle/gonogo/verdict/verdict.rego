# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.verdict.input
package gonogo.verdict

import data.gonogo.emergency
import data.gonogo.lead_time
import data.gonogo.lib.levels
import data.gonogo.lib.units
import data.gonogo.profiles
import data.gonogo.sources.sufficiency
import data.gonogo.text
import data.gonogo.vocabulary

# The verdict (ADR 0030): proceed, insufficient-information or
# do-not-proceed, with everything that blocks, everything that is short and
# every condition, and the time the verdict expires (ADR 0020).
#
# The order is fixed. Negative first: one blocker is enough, whatever else is
# missing. Then insufficient. Then positive, and the positive branch states
# every one of its own conditions.
#
# This package reads the sufficiency and emergency decisions itself, on the
# same input, so the app never copies one decision into the next question.
#
# Each finding is placed in one of three classes. It blocks, or it is a
# condition, and each of those is established by a positive test. What no
# test places is unsettled, and an unsettled finding cannot give a positive
# verdict.

# Not enough information is the answer when no rule gives one (ADR 0026). It
# has no expiry: with no time it can read, there is nothing to count from.
# It has no sentence and no notices either. It cannot become a briefing's
# verdict as it stands.
default decision := {
	"class": "insufficient-information",
	"rules": ["verdict.default"],
	"blockers": [],
	"shortfalls": [],
	"conditions": [],
}

# METADATA
# entrypoint: true
decision := result("do-not-proceed", sort({entry.rule | some entry in blockers})) if {
	usable
	count(blockers) > 0
} else := result("insufficient-information", sort({entry.rule | some entry in shortfalls})) if {
	usable
	count(shortfalls) > 0
} else := result("proceed", ["verdict.proceed"]) if {
	# The positive branch states every one of its own conditions.
	usable
	designed
	count(blockers) == 0
	count(blocking) == 0
	emergency.decision.egress_lost == false
	count(shortfalls) == 0
	count(unsettled) == 0
	(count(blocking) + count(conditions)) + count(unsettled) == count(input.findings)
	count(condition_entries) == count(conditions)
	sufficiency.decision.sufficient == true
	emergency.decision.complete == true
	count(source_limits) == count(sufficiency.decision.relied_on)
}

result(class, rules) := {
	"class": class,
	"rules": rules,
	"blockers": blockers,
	"shortfalls": shortfalls,
	"conditions": condition_entries,
	"valid_until": time.format(valid_until_ns),
	# The fixed sentence for the class, and the standing notices, word for
	# word from the text table (ADR 0020). They come with the class, in one
	# answer, so what a briefing says can never differ from what was decided.
	"sentence": text.verdicts[class],
	"notices": [notice |
		some part in [far_ahead_notices, text.notices]
		some notice in part
	],
}

# A plan that starts beyond the time to check again carries one more notice,
# before the others, whatever the class (ADR 0055). A start that does not
# parse adds none: the sufficiency check has then judged nothing.
far_ahead_notices := [notice | far_ahead; some notice in text.far_ahead]

far_ahead if {
	lead_ns := time.parse_rfc3339_ns(input.envelope.window.start) - now_ns
	lead_ns > lead_time.check_again_hours * units.hour_ns
}

# The input can be judged: the profile's table says whether it has limits
# and the findings are a list, or there would be no findings to judge; and
# the time parses, or there would be no expiry.
usable if {
	count(judged) >= 0
	valid_until_ns > 0
}

table := profiles[input.profile].thresholds

designed if table.mode == "thresholds"

held if table.mode == "not-designed"

now_ns := time.parse_rfc3339_ns(input.now)

# The findings this profile's table can place. A profile with no limits yet
# has nothing to place them with, so it places none: it never blocks, and
# its one shortfall stands for them all. The briefing still carries every
# finding.
judged := input.findings if {
	designed
	is_array(input.findings)
}

judged := [] if {
	held
	is_array(input.findings)
}

everyone contains i if {
	some i, _ in judged
}

# ---- Current, or expired ------------------------------------------------------
#
# A finding with no expiry is current. One with an expiry is current while
# that time is after now. An expiry that does not parse makes it neither.

dated contains i if {
	some i, finding in input.findings
	some key, _ in finding
	key == "expires"
}

# regal ignore:use-object-keys
undated := {i | some i, _ in input.findings} - dated

lasting contains i if {
	some i, finding in input.findings
	time.parse_rfc3339_ns(finding.expires) > now_ns
}

expired contains i if {
	some i, finding in input.findings
	time.parse_rfc3339_ns(finding.expires) <= now_ns
}

current := undated | lasting

# ---- What may block --------------------------------------------------------------

on_plan contains i if {
	some i, finding in judged
	finding.relation == "on-plan"
}

in_margin contains i if {
	some i, finding in judged
	finding.relation == "in-margin"
}

allowed_method contains i if {
	some i, finding in judged
	finding.method == "mapped"
}

allowed_method contains i if {
	table.extracted_may_block == true
	some i, finding in judged
	finding.method == "extracted"
}

barred_method contains i if {
	table.extracted_may_block == false
	some i, finding in judged
	finding.method == "extracted"
}

# Every kind but a baseline: a finding about now, not about past years.
present_kinds := {kind | some kind in vocabulary.kinds} - {"baseline"}

allowed_kind contains i if {
	some i, finding in judged
	finding.kind in present_kinds
}

allowed_kind contains i if {
	table.baseline_may_block == true
	some i, finding in judged
	finding.kind == "baseline"
}

barred_kind contains i if {
	table.baseline_may_block == false
	some i, finding in judged
	finding.kind == "baseline"
}

# The tier must be one of the tiers: a word in its place sorts above every
# number, and would otherwise pass for a low authority.
trusted contains i if {
	some i, finding in judged
	finding.source.tier in vocabulary.tiers
	finding.source.tier <= table.min_tier
}

untrusted contains i if {
	some i, finding in judged
	finding.source.tier in vocabulary.tiers
	finding.source.tier > table.min_tier
}

# A finding that could block: current, on the plan itself, and reached by a
# method that may block.
candidates := (current & on_plan) & allowed_method

# ---- What always blocks -------------------------------------------------------------
#
# A closure, an evacuation order, a "do not travel" advisory: recognised by
# the profile's rows from the finding's kind, its response, what it meets
# and its tier. Its levels are not asked.

matches contains [i, position] if {
	some i in candidates
	finding := judged[i]
	some position, row in table.always
	finding.kind in row.kinds
	finding.response in row.responses
	count({part | some part in finding.meets} & {part | some part in row.meets}) > 0
	finding.source.tier in vocabulary.tiers
	finding.source.tier <= row.min_tier
}

always_blocking contains i if {
	some [i, _] in matches
}

# The first row that matches names the rule.
row_name(i) := table.always[first].name if {
	first := min({position |
		some [j, position] in matches
		j == i
	})
}

# ---- What blocks by its levels ---------------------------------------------------------
#
# The rest of the candidates are weighed, when their authority and their
# kind may block. Levels are compared only through lib/levels, which leaves
# a level of Unknown in neither set.

rest := candidates - always_blocking

weighed := (rest & trusted) & allowed_kind

severe := levels.meets(judged, "severity", table.severity)

mild := levels.below(judged, "severity", table.severity)

sure := levels.meets(judged, "certainty", table.certainty)

unsure := levels.below(judged, "certainty", table.certainty)

over_threshold := (weighed & severe) & sure

blocking := always_blocking | over_threshold

# ---- Conditions ---------------------------------------------------------------------------
#
# A finding that cannot block, or that was weighed and came out below a
# level, is a condition. The first reason that applies names the rule. A
# condition is cited by its finding's id, so a finding with no id is not
# placed here.

reason(i) := "verdict.condition.expired" if {
	i in expired
} else := "verdict.condition.in-margin" if {
	i in in_margin
} else := "verdict.condition.extracted" if {
	i in barred_method
} else := "verdict.condition.baseline" if {
	i in rest
	i in barred_kind
} else := "verdict.condition.low-tier" if {
	i in rest
	i in untrusted
} else := "verdict.condition.below-severity" if {
	i in weighed
	i in mild
} else := "verdict.condition.below-certainty" if {
	i in weighed
	i in severe
	i in unsure
}

conditions[i] := rule if {
	some i, finding in judged
	named(finding)
	rule := reason(i)
}

# ---- Unsettled ------------------------------------------------------------------------------
#
# What is left: a level of Unknown where the level decides, and any finding
# whose facts do not add up.

unsettled := (everyone - blocking) - object.keys(conditions)

# ---- The lists a verdict carries --------------------------------------------------------------

# A finding is cited by its id. One with no id is still listed.
cited(rule, finding) := {"rule": rule, "finding": finding.id} if {
	named(finding)
} else := {"rule": rule}

named(finding) if {
	is_string(finding.id)
	count(finding.id) > 0
}

blocking_rule(i) := sprintf("verdict.blocks.%s", [row_name(i)]) if {
	i in always_blocking
} else := "verdict.blocks.threshold"

# Every way out lost blocks a profile that has limits (ADR 0031).
lost_ways_out := [{"rule": "verdict.blocks.egress-lost"} |
	designed
	emergency.decision.egress_lost == true
]

blocking_findings := [entry |
	some i, finding in judged
	i in blocking
	entry := cited(blocking_rule(i), finding)
]

blockers := [entry |
	some part in [lost_ways_out, blocking_findings]
	some entry in part
]

no_limits := [{"rule": "verdict.short.profile-limits-not-defined"} | held]

# A check that gave its own default was not made at all. It names no domain
# and no part, so it is named here.
sources_not_judged := [{"rule": "verdict.short.sources-not-judged"} |
	sufficiency.decision.rules == ["sources.sufficiency.default"]
]

emergency_not_judged := [{"rule": "verdict.short.emergency-not-judged"} |
	emergency.decision.rules == ["emergency.default"]
]

short_domain(line) := {"rule": "verdict.short.domain", "domain": line.domain, "sources": sources} if {
	sources := sort({id |
		some row in line.failed
		some id in row.sources
	})
	count(sources) > 0
} else := {"rule": "verdict.short.domain", "domain": line.domain}

short_domains := [short_domain(line) |
	some line in sufficiency.decision.domains
	line.sufficient == false
]

missing_parts := [{"rule": "verdict.short.emergency", "element": element} |
	some element in emergency.decision.missing
]

unsettled_findings := [entry |
	some i, finding in judged
	i in unsettled
	entry := cited("verdict.short.unsettled", finding)
]

shortfalls := [entry |
	some part in [
		no_limits,
		sources_not_judged,
		short_domains,
		emergency_not_judged,
		missing_parts,
		unsettled_findings,
	]
	some entry in part
]

condition_entries := [{"finding": finding.id, "rule": conditions[i]} | some i, finding in judged]

# ---- When the verdict expires (ADR 0020) -----------------------------------------------------------
#
# The earliest of three times: the first expiry among the current findings,
# the time each source relied on stops being fresh, and the time of the
# decision plus the profile's cap.

expiries contains until if {
	some i in lasting
	until := time.parse_rfc3339_ns(input.findings[i].expires)
}

source_limits[id] := until if {
	some id in sufficiency.decision.relied_on
	until := sufficiency.fresh_until_ns[id]
}

cap_ns := now_ns + (table.valid_for_hours * units.hour_ns) if table.valid_for_hours > 0

valid_until_ns := min(((expiries | {until | some until in source_limits}) | {cap_ns}))
