# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.emergency.input
package langchain_cloud.emergency

import data.langchain_cloud.lib.phone
import data.langchain_cloud.lib.units
import data.langchain_cloud.profiles
import data.langchain_cloud.registry
import data.langchain_cloud.text
import data.langchain_cloud.vocabulary

# The emergency plan check (ADR 0031): does the plan for when it goes wrong
# hold what the profile requires, and is every way out lost?
#
# It checks the parts that do not depend on the verdict: the ways out, the
# facilities, the numbers and the check-in times. The verdict reads this
# answer (ADR 0030). Turn-back triggers are written after the verdict, and
# release checks them.
#
# The app reports facts: each way out as open or lost, each facility found
# with its distance and source, the check-in times. This package judges
# them, because only policy knows how far a hospital may be.
#
# A part is missing unless a rule establishes it. A part named in the
# vocabulary that no rule here knows is therefore always missing.

# Not complete is the answer when no rule gives one (ADR 0026).
default decision := {
	"complete": false,
	"rules": ["emergency.default"],
	"egress_lost": false,
	"missing": [],
	"absent": [],
	"numbers": [],
	"instructions": [],
}

# METADATA
# entrypoint: true
decision := result(false, "emergency.incomplete") if {
	usable
	count(missing) > 0
} else := result(true, "emergency.complete") if {
	# The positive branch states every one of its own conditions.
	usable
	count(vocabulary.emergency_elements) > 0
	count(missing) == 0
	count(satisfied & {element | some element in vocabulary.emergency_elements}) == count(vocabulary.emergency_elements)
	egress_lost == false
	count(instructions) == count(keys)
}

result(complete, rule) := {
	"complete": complete,
	"rules": [rule],
	"egress_lost": egress_lost,
	"missing": missing,
	"absent": absent,
	"numbers": numbers,
	"instructions": instructions,
}

# The input can be judged: the profile has an emergency table, and the time
# parses. Everything else that is wrong with the facts leaves a part
# missing, which says more than the default does.
usable if {
	count(table) > 0
	now_ns > 0
}

table := profiles[input.profile].emergency

now_ns := time.parse_rfc3339_ns(input.now)

# ---- The ways out ------------------------------------------------------------
#
# Code reports each way out as open or lost: a route is lost when a closure
# lies on it with no way round. A route that is not said to be either is
# neither.

open contains i if {
	some i, route in input.routes.egress
	route.lost == false
}

lost contains i if {
	some i, route in input.routes.egress
	route.lost == true
}

open_primary contains i if {
	some i in open
	input.routes.egress[i].role == "primary"
}

# An alternate counts when it is open and code marked it as not depending on
# the stretch of the primary most likely to close.
open_alternate contains i if {
	some i in open
	input.routes.egress[i].role == "alternate"
	input.routes.egress[i].independent == true
}

# Every way out is lost. With no way out reported, none is known to be lost:
# the primary is missing instead.
default egress_lost := false

egress_lost if {
	ways_out := count(input.routes.egress)
	ways_out > 0
	count(lost) == ways_out
}

# ---- Facilities ----------------------------------------------------------------

# The facilities that count for the profile's row of their kind: near
# enough, from a source that lists that kind with enough authority, and
# retrieved within that source's maximum age (ADR 0029). The distance must
# be a number: both bounds are tested, and only a number passes both.
counting contains i if {
	some i, facility in input.facilities
	facility.distance_m >= 0
	row := table.facilities[facility.kind]
	facility.distance_m <= row.max_distance_km * units.km_m
	source := registry.sources[facility.source]
	source.link_only == false
	facility.kind in source.facilities
	source.tier <= row.min_tier
	age_ns := now_ns - time.parse_rfc3339_ns(facility.fetched)
	age_ns >= 0
	age_ns <= source.max_age_hours * units.hour_ns
}

found contains kind if {
	some i in counting
	kind := input.facilities[i].kind
}

# Kinds that are not required and were not found. Shown, and they fail
# nothing.
absent := [kind |
	some kind in vocabulary.facilities
	table.facilities[kind].required == false
	not kind in found
]

# ---- Numbers and fixed text ------------------------------------------------------

# The numbers for the place's country. With no country, or one the table
# does not list, the numbers for an unknown place.
numbers := listed if {
	listed := phone.of(input.place.country)
} else := phone.unknown

gaps contains "reported" if input.communications.gaps_reported == true

# The fixed sentences that apply. The words are in the text table.
keys contains "call-first"

keys contains "tell-someone"

keys contains "place-unknown" if numbers == phone.unknown

keys contains "coverage-gaps" if count(gaps) > 0

# Coverage is unknown unless a source reported on it. No report is never
# read as good coverage.
keys contains "coverage-unknown" if count(gaps) == 0

instructions := [entry |
	some entry in text.emergency
	entry.key in keys
]

# ---- Check-in times -----------------------------------------------------------------

# The plan never goes longer than the profile's gap without a check-in:
# from the window's start to the first, and between each, up to a last one
# at or after the window's end. Check-ins after that are not judged beyond
# the gap between them. A time that does not parse is dropped by the
# comprehension, and the count then differs.
check_ins_kept if {
	start_ns := time.parse_rfc3339_ns(input.envelope.window.start)
	end_ns := time.parse_rfc3339_ns(input.envelope.window.end)
	end_ns >= start_ns
	times := sort([time.parse_rfc3339_ns(stamp) | some stamp in input.check_ins])
	count(times) > 0
	count(times) == count(input.check_ins)
	first := times[0]
	first >= start_ns
	gap_ns := table.check_in_max_gap_hours * units.hour_ns
	first - start_ns <= gap_ns
	last := times[count(times) - 1]
	last >= end_ns
	too_long := {i |
		some i, moment in times
		i > 0
		moment - times[i - 1] > gap_ns
	}
	count(too_long) == 0
}

# ---- Each part ------------------------------------------------------------------------

satisfied contains "egress-primary" if count(open_primary) > 0

satisfied contains "egress-alternate" if count(open_alternate) > 0

satisfied contains "egress-alternate" if table.egress.alternate == false

satisfied contains kind if {
	some kind in found
}

satisfied contains kind if {
	some kind, row in table.facilities
	row.required == false
}

satisfied contains "numbers" if count(numbers) > 0

satisfied contains "check-ins" if check_ins_kept

missing := [element |
	some element in vocabulary.emergency_elements
	not element in satisfied
]
