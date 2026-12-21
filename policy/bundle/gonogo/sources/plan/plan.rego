# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.sources.plan.input
package gonogo.sources.plan

import data.gonogo.baselines
import data.gonogo.lib.requirements
import data.gonogo.registry
import data.gonogo.vocabulary

# The source plan (ADR 0029): which sources to ask for a profile, and how
# each is required, given how far ahead the plan starts. The app asks before
# the fan-out (ADR 0018). The plan also carries the numbers the record of past
# years is counted with (ADR 0025), since the app reads no table itself.
#
# No plan is the answer when no rule gives one. The run then fails
# (ADR 0026).
default decision := {
	"ok": false,
	"rules": ["sources.plan.default"],
	"lead_times": [],
	"ask": [],
	"link_only": [],
	"baselines": {},
}

# METADATA
# entrypoint: true
decision := {
	"ok": true,
	"rules": ["sources.plan.table"],
	"lead_times": [{"domain": domain, "lead_time": lead[domain]} | some domain in vocabulary.domains],
	"ask": ask,
	"link_only": link_only,
	"baselines": baselines,
} if {
	# Every domain has a lead time and a cell. A profile the table does not
	# have, or a time that does not parse, leaves these short.
	count(vocabulary.domains) > 0
	count(lead) == count(vocabulary.domains)
	count(cells) == count(vocabulary.domains)
}

lead := requirements.bands(input.now, input.envelope.window.start)

cells := requirements.cells(input.profile, lead)

# One line for each source in each row, in the table's order. max_age_hours
# is the row's, so the app knows when a cached result is too old to use.
ask := [line |
	some domain in vocabulary.domains
	some row in cells[domain]
	some source in row.sources
	line := {
		"source": source,
		"domain": domain,
		"requirement": row.requirement,
		"max_age_hours": row.max_age_hours,
	}
]

# Sources that are listed for the user to check by hand and never asked.
link_only := sort([id | some id, entry in registry.sources; entry.link_only == true])
