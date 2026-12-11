package langchain_cloud.text_test

import data.langchain_cloud.text

# Every fixed sentence, written out a second time (ADR 0040), in the order
# it is shown. A change to a word breaks this test and must be made here in
# the same commit, so no sentence changes without being read twice.
expected_emergency := [
	["act-now", "If anyone is in danger now, contact the emergency services now. This app cannot send help."],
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

# The plain reason for each refusal (ADR 0034), written out a second time.
expected_refusals := {
	"stopped": "This service is not taking new requests at the moment.",
	"daily-budget": "This service has reached its limit for today. Try again tomorrow.",
	"request-size": "The request is too long. Shorten it and try again.",
	"audio-length": "The recording is too long. Record a shorter one, or type the request.",
	"speech-stopped": "Voice input is not available at the moment. Type the request instead.",
	"session-briefings-hour": "You have reached the limit of briefings for one hour. Try again later.",
	"session-briefings-day": "You have reached the limit of briefings for one day. Try again later.",
	"session-runs": "A briefing is already being prepared. Wait for it to finish.",
	"address-briefings-hour": "Too many briefings were asked for from this network in the last hour. Try again later.",
	"address-briefings-day": "Too many briefings were asked for from this network in the last day. Try again later.",
	"out-of-scope": "This app assesses the risks of a plan to go somewhere. It cannot help with this request.",
	"abusive": "This request cannot be taken.",
	"not-classified": "The request could not be checked. Try again.",
	"run-tokens": "This request needed more work than one briefing allows.",
	"envelope-area": "The plan covers too large an area to assess. Shorten the route or choose a smaller destination.",
	"envelope-duration": "The plan covers too long a time to assess. Shorten the stay.",
}

test_each_refusal_sentence_is_as_expected[reason] if {
	some reason, expected in expected_refusals
	text.refusals[reason] == expected
}
