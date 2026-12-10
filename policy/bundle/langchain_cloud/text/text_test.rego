package langchain_cloud.text_test

import data.langchain_cloud.text

# Every fixed sentence, written out a second time (ADR 0040), in the order
# it is shown. A change to a word breaks this test and must be made here in
# the same commit, so no sentence changes without being read twice.
expected_emergency := [
	["call-first", "In an emergency, contact the emergency services first. Do not wait for this app."],
	[
		"place-unknown",
		# regal ignore:line-length
		"The country is not known, so its emergency number is not known. 112 reaches the emergency services from most mobile phones, and 911 does in North America.",
	],
	["coverage-gaps", "A source reports places on this plan with no phone coverage. They are shown on the map."],
	["coverage-unknown", "Phone coverage on this plan is not known. Do not count on a phone working."],
	[
		"tell-someone",
		"Tell someone who is not going where you will be and when you will check in. Agree what they will do if you do not.",
	],
]

test_the_emergency_sentences_are_as_expected if {
	[[entry.key, entry.text] | some entry in text.emergency] == expected_emergency
}

test_no_two_sentences_share_a_key if {
	keys := {entry.key | some entry in text.emergency}
	count(keys) == count(text.emergency)
}
