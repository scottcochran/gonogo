package langchain_cloud.numbers_test

import data.langchain_cloud.numbers

# Every emergency number, written out a second time (ADR 0040), as
# [service, number]. A change to the table breaks these tests and must be
# made here in the same commit. cells_test.rego checks that this table and
# the data name the same countries.
expected_countries := {
	"US": [["Emergency services", "911"]],
	"CA": [["Emergency services", "911"]],
	"MX": [["Emergency services", "911"]],
	"GB": [["Emergency services", "999"], ["Emergency services", "112"]],
	"NO": [["Fire", "110"], ["Police", "112"], ["Ambulance", "113"]],
}

expected_unknown := [["Emergency services", "112"], ["Emergency services", "911"]]

test_each_countrys_numbers_are_as_expected[country] if {
	some country, expected in expected_countries
	[[entry.service, entry.number] | some entry in numbers.countries[country]] == expected
}

test_the_numbers_for_an_unknown_place_are_as_expected if {
	[[entry.service, entry.number] | some entry in numbers.unknown] == expected_unknown
}
