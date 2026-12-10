# METADATA
# title: Levels
# description: |
#   The one place CAP levels are compared (ADR 0019). Levels are ordinal:
#   a level's rank is its position in data.langchain_cloud.scales, lowest
#   first.
#
#   "Unknown", a misspelt level and a missing level all have no rank. Every
#   comparison with them is undefined, so such a record is in neither meets
#   nor below. It is in unranked, and a verdict with an unranked finding
#   cannot be positive (ADR 0030).
#
#   The functions return sets of indices into the records they are given.
#   Callers combine them with set operators and never negate a comparison:
#   in Rego, "not" over a comparison of a missing field is undefined, not
#   true. canary_test.rego shows that behaviour.
package langchain_cloud.lib.levels

import data.langchain_cloud.scales

# METADATA
# description: The position of a level in its scale, lowest first. Undefined for a level outside the order.
rank(scale, level) := position if {
	some position, name in scales[scale].order
	name == level
}

# METADATA
# description: The records whose level is in the scale's order.
ranked(records, scale) := {i |
	some i, record in records
	rank(scale, record[scale]) >= 0
}

# METADATA
# description: The records whose level is at or above the threshold.
meets(records, scale, threshold) := {i |
	some i, record in records
	rank(scale, record[scale]) >= rank(scale, threshold)
}

# METADATA
# description: The records whose level is below the threshold.
below(records, scale, threshold) := {i |
	some i, record in records
	rank(scale, record[scale]) < rank(scale, threshold)
}

# METADATA
# description: The records that could not be placed. Every record is in ranked or in unranked.
unranked(records, scale) := indices(records) - ranked(records, scale)

# records is an array, and object.keys takes an object.
# regal ignore:use-object-keys
indices(records) := {i | some i, _ in records}
