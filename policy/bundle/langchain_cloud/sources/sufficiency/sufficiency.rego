# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.sources.sufficiency.input
package langchain_cloud.sources.sufficiency

import data.langchain_cloud.lib.requirements
import data.langchain_cloud.lib.units
import data.langchain_cloud.registry
import data.langchain_cloud.vocabulary

# The sufficiency check (ADR 0029): did enough sources answer, per domain?
# "Nothing found" supports a positive verdict only when the sources were
# asked and said so.
#
# The app reports facts about each source. This package names the status
# from them, because only policy knows how old a result may be. It walks the
# requirement table, not the app's list, so a required source the app never
# mentions fails its domain.
#
# Every status but one is established by a positive test. "unreachable" is
# what is left: a source that was not reported, was reported twice, or whose
# facts do not add up never counts.

# Not sufficient is the answer when no rule gives one (ADR 0026).
default decision := {
	"sufficient": false,
	"rules": ["sources.sufficiency.default"],
	"domains": [],
	"sources": [],
	"relied_on": [],
}

# METADATA
# entrypoint: true
decision := result(false, "sources.sufficiency.short") if {
	usable
	count(short) > 0
} else := result(true, "sources.sufficiency.every-domain") if {
	# The positive branch states every one of its own conditions.
	usable
	count(short) == 0
	count(enough) == count(vocabulary.domains)
}

result(sufficient, rule) := {
	"sufficient": sufficient,
	"rules": [rule],
	"domains": [line |
		some domain in vocabulary.domains
		line := {
			"domain": domain,
			"lead_time": lead[domain],
			"sufficient": domain in enough,
			"failed": failed(domain),
			"absent": absent(domain),
		}
	],
	"sources": [{"id": id, "status": status(id)} | some id in sort(every_source)],
	"relied_on": sort(relied_on),
}

# The input can be judged: every domain has a lead time and a cell. A time
# that does not parse leaves the lead times short, and so does a profile the
# table does not have.
usable if {
	count(vocabulary.domains) > 0
	count(lead) == count(vocabulary.domains)
	count(cells) == count(vocabulary.domains)
}

now_ns := time.parse_rfc3339_ns(input.now)

lead := requirements.bands(input.now, input.envelope.window.start)

cells := requirements.cells(input.profile, lead)

# ---- Which sources ---------------------------------------------------------

# Every source a row of the profile's current cells names.
named contains source if {
	some rows in cells
	some row in rows
	some source in row.sources
}

link_only contains id if {
	some id, entry in registry.sources
	entry.link_only == true
}

every_source := (named | link_only) | {report.id | some report in input.sources}

# The app's report on a source, when it gave exactly one.
reports[id] := report if {
	some report in input.sources
	id := report.id
	count([1 | some other in input.sources; other.id == id]) == 1
}

# ---- Status, by the four tests in order (ADR 0029) --------------------------

not_covered contains id if {
	some id, report in reports
	report.covered == false
}

reached contains id if {
	some id, report in reports
	report.covered == true
	report.reached == true
}

# How old each reached result is. A time that does not parse gives no age.
age_ns[id] := age if {
	some id in reached
	age := now_ns - time.parse_rfc3339_ns(reports[id].fetched)
}

# The strictest maximum age that applies to a source: the registry's, and
# that of every current row that names it. A source has one status, so it is
# judged by the strictest. A source the registry does not have has no limit,
# and so is neither fresh nor stale.
limit_ns(id) := min(limits) * units.hour_ns if {
	in_rows := {row.max_age_hours |
		some rows in cells
		some row in rows
		id in row.sources
	}
	limits := in_rows | {registry.sources[id].max_age_hours}
}

# A result fetched after "now" is not fresh. It is nothing.
fresh contains id if {
	some id, age in age_ns
	age >= 0
	age <= limit_ns(id)
}

stale contains id if {
	some id, age in age_ns
	age > limit_ns(id)
}

answered contains id if {
	some id in fresh
	reports[id].reported == "findings"
}

empty contains id if {
	some id in fresh
	reports[id].reported == "nothing"
}

status(id) := "link-only" if {
	id in link_only
} else := "not-covered" if {
	id in not_covered
} else := "stale" if {
	id in stale
} else := "answered" if {
	id in answered
} else := "empty" if {
	id in empty
} else := "unreachable"

# ---- What counts -----------------------------------------------------------

# A source counts when it answered or positively reported nothing. A
# link-only source never does.
counted := (answered | empty) - link_only

# The sources of a row that count for it: they counted, and their authority
# is at least the row's.
counting(row) := {id |
	some id in row.sources
	id in counted
	registry.sources[id].tier <= row.min_tier
}

# The sources a row is short of. A required row needs every source it names.
# A one-of row needs any one, and is short of them all when it has none.
# Expected and optional rows are never short.
short_of(row) := sources if {
	row.requirement == "required"
	have := counting(row)
	sources := [id |
		some id in row.sources
		not id in have
	]
}

short_of(row) := row.sources if {
	row.requirement == "one-of"
	count(counting(row)) == 0
}

failed(domain) := [line |
	some row in cells[domain]
	sources := short_of(row)
	count(sources) > 0
	line := {"requirement": row.requirement, "sources": sources}
]

# Expected sources that did not count. Shown, and they fail nothing.
absent(domain) := [id |
	some row in cells[domain]
	row.requirement == "expected"
	have := counting(row)
	some id in row.sources
	not id in have
]

relied_on contains id if {
	some rows in cells
	some row in rows
	row.requirement in {"required", "one-of"}
	some id in counting(row)
}

# METADATA
# description: |
#   When each source relied on stops being fresh: the time it was fetched,
#   plus its strictest maximum age. The verdict reads this for the time it
#   expires (ADR 0020).
fresh_until_ns[id] := until if {
	some id in relied_on
	until := time.parse_rfc3339_ns(reports[id].fetched) + limit_ns(id)
}

# ---- Each domain -------------------------------------------------------------

# A domain is short when a row failed, or when a row has a requirement this
# package does not know: a row it cannot judge must not pass.
short contains domain if {
	some domain in vocabulary.domains
	count(failed(domain)) > 0
}

short contains domain if {
	some domain, rows in cells
	names := {row.requirement | some row in rows}
	count(names - {name | some name in vocabulary.requirements}) > 0
}

enough := object.keys(cells) - short
