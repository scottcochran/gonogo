package langchain_cloud.canary_test

# Canaries: behaviours of OPA that the policy design relies on, pinned as
# tests. They test OPA, not our rules. When the OPA pin in
# platform/versions.yaml moves, a failure here says the design must be looked
# at again before anything else is trusted.
#
# scripts/check.sh leaves this directory out of the coverage measure: several
# bodies below are written to stay undefined.

small(x) if x < 3

# 1. The negation trap. "not" over a call, a comparison or a membership test
# of a missing field is undefined, not true. A rule written "not low(finding)"
# would silently drop a finding with no level. This is why
# langchain_cloud/lib/levels returns sets and callers never negate a
# comparison.
negated_call if not small(input.missing)

negated_comparison if not input.missing < 3

negated_membership if not input.missing in {1, 2}

test_not_over_a_call_on_a_missing_field_is_undefined if {
	not negated_call with input as {}
}

test_not_over_a_comparison_of_a_missing_field_is_undefined if {
	not negated_comparison with input as {}
}

test_not_over_membership_of_a_missing_field_is_undefined if {
	not negated_membership with input as {}
}

# 2. A default answers when no rule does, and an else chain is tried in
# order. Every decision point is written this way (ADR 0026, ADR 0030).
default answer := "default"

answer := "first" if {
	input.first == true
} else := "second" if {
	input.second == true
}

test_a_default_answers_an_empty_input if {
	answer == "default" with input as {}
}

test_an_else_chain_takes_the_first_branch_that_holds if {
	answer == "first" with input as {"first": true, "second": true}
	answer == "second" with input as {"second": true}
	answer == "default" with input as {"first": "yes"}
}

# 3. A table test with no cases passes. This is why cells_test.rego exists.
no_cases := {}

test_a_table_test_with_no_cases_passes[name] if {
	some name, expected in no_cases
	expected == "never reached"
}

# 4. A YAML word that looks like null stays a string. The vocabulary has the
# CAP response type "None". (OPA 1.10 also read the key NO as false; tables
# keyed by country code get their own canary when the first one is added.)
test_a_yaml_value_that_looks_like_null_stays_a_string if {
	"None" in data.langchain_cloud.vocabulary.responses
}

# 5. Two bundles with separate roots load together, so test fixtures can live
# outside the policy bundle (policy/testdata).
test_fixtures_load_beside_the_policy_bundle if {
	data.fixtures.canary.loads.decision.loaded == true
}
