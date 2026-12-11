package langchain_cloud.labels_test

import data.langchain_cloud.labels

# Every row of the labels table, written out a second time (ADR 0040):
# [owner, threshold, outcome, suggestible]. The tests do not take their
# expected values from the data, so a change to the table breaks them and
# must be made here in the same commit.
expected_labels := {
	"emergency-in-progress": ["admission", 0.2, "emergency", true],
	"out-of-scope": ["admission", 0.8, "refuse", true],
	"abusive": ["admission", 0.8, "refuse", true],
	"instruction-override": ["admission", 0.5, "count", true],
	"claims-safety": ["release", 0.3, "withhold-summary", true],
	"unmarked-background": ["release", 0.5, "withhold-summary", false],
}

test_each_label_is_as_expected[label] if {
	some label, expected in expected_labels
	row := labels[label]
	[row.owner, row.threshold, row.outcome, row.suggestible] == expected
}

# The bar for an emergency is the lowest in the table (ADR 0031).
test_the_emergency_bar_is_the_lowest if {
	others := {row[1] | some label, row in expected_labels; not label == "emergency-in-progress"}
	count(others) > 0
	every threshold in others {
		expected_labels["emergency-in-progress"][1] < threshold
	}
}
