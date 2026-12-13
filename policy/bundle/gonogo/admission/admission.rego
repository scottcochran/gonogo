# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.admission.input
package gonogo.admission

import data.gonogo.labels
import data.gonogo.lib.phone
import data.gonogo.lib.units
import data.gonogo.limits
import data.gonogo.profiles
import data.gonogo.text
import data.gonogo.vocabulary

# Admission (ADR 0026, 0028, 0034): is this request taken?
#
# It is asked up to three times in a run, and once for each download pack,
# and the input says which stage is being asked:
#
#   request    the emergency check, the quotas and sizes, scope and abuse
#   plan       returns the profile's margins and limits, once the plan's
#              profile and travel modes are known (ADR 0017)
#   envelope   the envelope's size, once it is built
#   export     a download pack the user asks for: the session's count of
#              packs, and how much map the pack may hold (ADR 0037)
#
# Each limit is checked at the first stage that knows the number. OPA keeps
# no state: the api counts and passes the counts in. A count is of what has
# already happened and does not include the request in hand, so the same
# question may be asked again part way through a run.
#
# The classifier turns text into labels with a confidence (ADR 0028). This
# package reads its answers and nothing else about the text. A label a
# model role suggested is in the input to be recorded, and no rule here
# reads it: a suggestion cannot change the answer.

# METADATA
# entrypoint: true
decision := emergency if {
	# An emergency in progress comes first, and is exempt from every quota:
	# its first answer is fixed text and costs no model call (ADR 0034). It
	# does not need the time either.
	input.stage == "request"
	count(emergency_reasons) > 0
} else := refused(refusals) if {
	usable
	count(refusals) > 0
} else := refused([entry("not-classified")]) if {
	# The limits are kept and the classifier has not answered for every
	# label. Nothing establishes that the request is in scope, so it is not
	# taken. The app may ask before it classifies, to learn whether a limit
	# refuses the request before it spends a model call.
	usable
	input.stage == "request"
	within == checks.request
	count(unclassified) > 0
} else := admitted("admission.admit.request", {}) if {
	# The positive branches state every one of their own conditions.
	usable
	input.stage == "request"
	count(emergency_reasons) == 0
	count(over) == 0
	within == checks.request
	count(cleared | counting) == count(own)
} else := admitted(sprintf("admission.admit.%s", [input.stage]), returns[input.stage]) if {
	# The later stages: each kept exactly its own checks, and returns what
	# it hands code.
	usable
	input.stage in {"plan", "envelope", "export"}
	count(over) == 0
	within == checks[input.stage]
} else := not_judged

# Refuse, with the fixed emergency guidance, is the answer when no rule
# gives one (ADR 0026). It carries sentences and numbers from the tables,
# so it is the last "else" above and not a "default": a default may read
# data only inside a comprehension, and OPA's coverage counts such a default
# as never run. The effect is the same. Every part of it is a list built by
# a comprehension, so it is defined whatever the input and the tables hold,
# and an answer always exists.
not_judged := {
	"outcome": "refuse",
	"rules": ["admission.default"],
	"refusals": [],
	"counted": [],
	"guidance": {
		"instructions": [sentence |
			some sentence in text.emergency
			sentence.key in {"call-first", "place-unknown"}
		],
		"numbers": [entry | some entry in phone.unknown],
	},
}

emergency := {
	"outcome": "emergency",
	"rules": sort({sprintf("admission.emergency.%s", [reason]) | some reason in emergency_reasons}),
	"reason": [reason | some reason in vocabulary.emergency_reasons; reason in emergency_reasons][0],
	"refusals": [],
	"counted": counted,
	"guidance": guidance("act-now"),
}

refused(entries) := {
	"outcome": "refuse",
	"rules": sort({refusal.rule | some refusal in entries}),
	"refusals": entries,
	"counted": counted,
	"guidance": guidance("call-first"),
}

admitted(rule, more) := object.union(
	{
		"outcome": "admit",
		"rules": [rule],
		"refusals": [],
		"counted": counted,
	},
	more,
)

# The time parses. Every answer but the emergency one needs it, for the time
# to try again.
usable if now_ns > 0

now_ns := time.parse_rfc3339_ns(input.now)

# ---- The limits ------------------------------------------------------------------
#
# Each check is kept (within), broken (over) or neither. One that is neither
# has a fact that is missing or is not a number, and the request is then
# neither refused for that reason nor admitted: the default answers.

# The checks each stage makes. A stage admits when it kept exactly these.
checks := {
	"request": {
		"stopped",
		"daily-budget",
		"request-size",
		"audio-length",
		"speech-stopped",
		"session-briefings-hour",
		"session-briefings-day",
		"session-runs",
		"address-briefings-hour",
		"address-briefings-day",
	},
	"plan": {"run-tokens"},
	"envelope": {"run-tokens", "envelope-area", "envelope-duration"},
	"export": {"session-exports-day"},
}

# A count of what has already happened, as [count, limit]. It is used up
# when the count reaches the limit.
used["daily-budget"] := [input.counts.cloud.tokens_today, limits.cloud.tokens_per_day] if {
	input.stage == "request"
}

used["session-briefings-hour"] := [input.counts.session.briefings_hour, limits.session.briefings_per_hour] if {
	input.stage == "request"
}

used["session-briefings-day"] := [input.counts.session.briefings_day, limits.session.briefings_per_day] if {
	input.stage == "request"
}

used["session-runs"] := [input.counts.session.runs_in_progress, limits.session.runs_at_once] if {
	input.stage == "request"
}

used["address-briefings-hour"] := [input.counts.address.briefings_hour, limits.address.briefings_per_hour] if {
	input.stage == "request"
}

used["address-briefings-day"] := [input.counts.address.briefings_day, limits.address.briefings_per_day] if {
	input.stage == "request"
}

used["session-exports-day"] := [input.counts.session.exports_day, limits.session.exports_per_day] if {
	input.stage == "export"
}

used["run-tokens"] := [input.counts.run.tokens, limits.run.tokens_per_run] if {
	input.stage in {"plan", "envelope"}
}

# A size, as [size, limit]. It is refused when it is over the limit.
sized["request-size"] := [input.request.bytes, limits.request.max_bytes] if {
	input.stage == "request"
}

sized["audio-length"] := [input.request.audio_seconds, limits.request.max_audio_seconds] if {
	input.stage == "request"
}

sized["envelope-area"] := [input.envelope.area_km2, envelope_limits.max_area_km2] if {
	input.stage == "envelope"
}

sized["envelope-duration"] := [input.envelope.duration_hours, envelope_limits.max_duration_hours] if {
	input.stage == "envelope"
}

envelope_limits := profiles[input.plan.profile].limits.envelope

# In Rego a word sorts above every number, so "over the limit" alone would
# be true of a count that is not a number. Both bounds are tested for what
# is kept, and only a number passes both.
over contains name if {
	some name, [value, limit] in used
	is_number(value)
	value >= limit
}

over contains name if {
	some name, [value, limit] in sized
	is_number(value)
	value > limit
}

# The stop an operator sets by hand, and the same stop for speech
# (ADR 0034). Speech being stopped refuses only a request that has a
# recording.
over contains "stopped" if {
	input.stage == "request"
	input.counts.cloud.stopped == true
}

over contains "speech-stopped" if {
	input.stage == "request"
	input.counts.cloud.speech_stopped == true
	is_number(input.request.audio_seconds)
	input.request.audio_seconds > 0
}

# A confirmed label that refuses is a reason under its own name (ADR 0028).
# The labels are read below.
over contains label if {
	some label in confirmed
	labels[label].outcome == "refuse"
}

within contains name if {
	some name, [value, limit] in used
	value >= 0
	value < limit
}

within contains name if {
	some name, [value, limit] in sized
	value >= 0
	value <= limit
}

within contains "stopped" if {
	input.stage == "request"
	input.counts.cloud.stopped == false
}

within contains "speech-stopped" if {
	input.stage == "request"
	input.counts.cloud.speech_stopped == false
}

within contains "speech-stopped" if {
	input.stage == "request"
	input.counts.cloud.speech_stopped == true
	input.request.audio_seconds == 0
}

# ---- The labels -------------------------------------------------------------------
#
# The classifier's answer for each label admission owns: a confidence from 0
# to 1. A label with no answer, or with one that is not such a number, is
# unclassified. A label policy does not know, and one another decision
# point owns, is ignored.

own contains label if {
	some label, row in labels
	row.owner == "admission"
}

classified[label] := confidence if {
	input.stage == "request"
	some label, confidence in input.signals.labels
	label in own
	confidence >= 0
	confidence <= 1
}

unclassified := own - object.keys(classified)

# Confirmed: the confidence is at or above the label's threshold.
confirmed contains label if {
	some label, confidence in classified
	confidence >= labels[label].threshold
}

cleared contains label if {
	some label, confidence in classified
	confidence < labels[label].threshold
}

# A confirmed label that is only counted. The request proceeds as data
# (ADR 0028).
counting contains label if {
	some label in confirmed
	labels[label].outcome == "count"
}

counted := [label |
	some label in vocabulary.labels
	label in counting
]

# An emergency in progress: a fixed phrase matched by code, or the
# classifier's label at its low bar (ADR 0031).
emergency_reasons contains "phrase-matched" if input.signals.phrase_matched == true

emergency_reasons contains "label-confirmed" if {
	some label in confirmed
	labels[label].outcome == "emergency"
}

# ---- What a refusal says ----------------------------------------------------------

# The reasons, in the vocabulary's order.
refusals := [entry(reason) |
	some reason in vocabulary.refusals
	reason in over
]

# A plain sentence, the limit where there is one, and the time to try again
# where there is one (ADR 0034).
entry(reason) := object.union(
	object.union(
		{"rule": sprintf("admission.refuse.%s", [reason]), "text": text.refusals[reason]},
		limit_part(reason),
	),
	retry_part(reason),
)

limit_of[name] := limit if {
	some name, [_, limit] in used
}

limit_of[name] := limit if {
	some name, [_, limit] in sized
}

limit_part(reason) := {"limit": limit_of[reason]} if {
	limit_of[reason] >= 0
} else := {}

# A count over an hour or a day is of the hour or day before now, so by an
# hour or a day from now it has emptied. The daily budget starts again at
# the next midnight, by UTC.
retry_ns["session-briefings-hour"] := now_ns + units.hour_ns

retry_ns["address-briefings-hour"] := now_ns + units.hour_ns

retry_ns["session-briefings-day"] := now_ns + units.day_ns

retry_ns["address-briefings-day"] := now_ns + units.day_ns

retry_ns["session-exports-day"] := now_ns + units.day_ns

retry_ns["daily-budget"] := (now_ns - (now_ns % units.day_ns)) + units.day_ns

retry_part(reason) := {"retry_at": time.format(retry_ns[reason])} if {
	retry_ns[reason] > 0
} else := {}

# ---- The fixed emergency guidance ---------------------------------------------------
#
# Refusal is never silence (ADR 0034). Every answer that is not "admit"
# carries the emergency numbers and the fixed sentences, word for word from
# the text table.

# The numbers for the place's country when it is known and listed.
numbers := listed if {
	listed := phone.of(input.place.country)
} else := phone.unknown

unknown_place contains "place-unknown" if numbers == phone.unknown

guidance(first) := {
	"instructions": [sentence |
		some sentence in text.emergency
		sentence.key in ({first} | unknown_place)
	],
	"numbers": numbers,
}

# What each later stage returns when it admits. A stage whose return cannot
# be built, such as a plan with a profile the tables do not have, is not
# judged.
returns["plan"] := for_the_plan

returns["envelope"] := {}

returns["export"] := for_the_export

# ---- What the plan stage returns ------------------------------------------------------
#
# The margins the envelope is built with, for the modes of the two legs
# (ADR 0017); the limits the run is held to; and what the profile's
# emergency plan must contain, so code knows how far to look for a hospital
# before the emergency plan is checked (ADR 0031).
for_the_plan := {
	"margins": {
		"destination_radius_km": margins.destination_radius_km,
		"slack_before_hours": margins.slack_before_hours,
		"slack_after_hours": margins.slack_after_hours,
		"ingress": leg(margins, input.plan.ingress.mode),
		"egress": leg(margins, input.plan.egress.mode),
	},
	"limits": {
		"envelope": profiles[input.plan.profile].limits.envelope,
		"run": {
			"tokens_per_run": limits.run.tokens_per_run,
			"deadline_seconds": limits.run.deadline_seconds,
		},
	},
	"emergency_plan": profiles[input.plan.profile].emergency,
}

margins := profiles[input.plan.profile].margins

leg(table, mode) := {
	"mode": mode,
	"corridor_width_km": table.modes[mode].corridor_width_km,
	"delay_hours": table.modes[mode].delay_hours,
	"speed_kmh": table.modes[mode].speed_kmh,
}

# ---- What the export stage returns ----------------------------------------------------
#
# How much map a download pack may hold (ADR 0037). Code cuts the highest
# zoom, up to max_zoom, whose extract keeps within max_tiles. A large plan
# gets a less detailed map; the pack is never refused for its size.
for_the_export := {"export": {
	"max_zoom": limits.export.max_zoom,
	"max_tiles": limits.export.max_tiles,
}}
