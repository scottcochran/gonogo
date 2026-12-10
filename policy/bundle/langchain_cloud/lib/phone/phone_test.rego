package langchain_cloud.lib.phone_test

import data.langchain_cloud.lib.phone
import data.langchain_cloud.numbers_test

# The expected numbers come from the table typed out in numbers_test.rego,
# not from the data.
test_a_listed_countrys_numbers_carry_the_country[country] if {
	some country, expected in numbers_test.expected_countries
	phone.of(country) == [entry |
		some [service, number] in expected
		entry := {"service": service, "number": number, "country": country}
	]
}

test_norway_has_three_numbers if {
	phone.of("NO") == [
		{"service": "Fire", "number": "110", "country": "NO"},
		{"service": "Police", "number": "112", "country": "NO"},
		{"service": "Ambulance", "number": "113", "country": "NO"},
	]
}

test_a_country_that_is_not_listed_has_no_numbers_of_its_own[note] if {
	some note, country in {
		"not listed": "FR",
		"lower case": "us",
		"a name": "United States",
		"empty": "",
		"a number": 1,
		"null": null,
		"a key of the table that is not a country": "unknown",
	}
	not phone.of(country)
}

test_the_numbers_for_an_unknown_place_carry_no_country if {
	phone.unknown == [
		{"service": "Emergency services", "number": "112"},
		{"service": "Emergency services", "number": "911"},
	]
}

test_a_country_with_an_empty_list_has_no_numbers_of_its_own if {
	not phone.of("US") with data.langchain_cloud.numbers.countries as {"US": []}
}
