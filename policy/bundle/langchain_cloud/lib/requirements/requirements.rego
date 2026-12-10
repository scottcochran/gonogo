package langchain_cloud.lib.requirements

import data.langchain_cloud.lead_time
import data.langchain_cloud.profiles
import data.langchain_cloud.vocabulary

# What the two source decision points share (ADR 0029): how far ahead a plan
# is, per domain, and which rows of the requirement table then apply.
#
# The functions take their times as arguments and do not read input, so each
# decision point's own schema says what it reads.

# One hour, in the nanoseconds that time.parse_rfc3339_ns returns.
hour_ns := 3600000000000

# bands: each domain's lead time, "near" or "far". Lead time runs from the
# decision (now) to the start of the envelope's window (start). A time that
# does not parse gives no bands at all, and a domain with no horizon is left
# out; callers count the result and fail closed.
bands(now, start) := {domain: band |
	lead_ns := time.parse_rfc3339_ns(start) - time.parse_rfc3339_ns(now)
	some domain in vocabulary.domains
	band := band_of(lead_time.horizon_hours[domain], lead_ns)
}

# At the horizon exactly, the plan is near.
band_of(horizon_hours, lead_ns) := "near" if lead_ns <= horizon_hours * hour_ns

band_of(horizon_hours, lead_ns) := "far" if lead_ns > horizon_hours * hour_ns

# cells: for a profile, the requirement rows of each domain at its lead time.
# A profile the table does not have gives no cells.
cells(profile, lead) := {domain: rows |
	some domain, band in lead
	rows := profiles[profile].requirements[domain][band]
}
