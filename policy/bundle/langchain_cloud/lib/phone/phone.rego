package langchain_cloud.lib.phone

import data.langchain_cloud.numbers

# Emergency telephone numbers (ADR 0031). They come from the numbers table
# and from nowhere else. The emergency plan uses them now; admission will,
# for a request that signals an emergency in progress.

# of: the numbers for a country, each marked with it. Not defined for a
# country the table does not list, so a caller must say what it does then.
of(country) := [entry |
	some listed in numbers.countries[country]
	entry := {"service": listed.service, "number": listed.number, "country": country}
] if {
	count(numbers.countries[country]) > 0
}

# What is given when the country is not known or not listed. These carry no
# country.
unknown := numbers.unknown
