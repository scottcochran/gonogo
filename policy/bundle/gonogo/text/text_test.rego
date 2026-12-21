package gonogo.text_test

import data.gonogo.text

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
	"session-exports-day": "You have reached the limit of downloads for one day. Try again later.",
}

test_each_refusal_sentence_is_as_expected[reason] if {
	some reason, expected in expected_refusals
	text.refusals[reason] == expected
}

# The sentence for each class of verdict (ADR 0020), written out a second
# time. The verdict's tests read these, and not the table.
expected_verdicts := {
	# regal ignore:line-length
	"proceed": "No registered source reported a reason not to go, as of the time this briefing was made. That is not a statement that the plan is safe.",
	# regal ignore:line-length
	"insufficient-information": "There is not enough information to assess this plan. What is missing is listed below. This is not a statement that the plan is safe or unsafe.",
	"do-not-proceed": "Not recommended. The reasons are listed below, each with its source.",
}

test_each_verdict_sentence_is_as_expected[class] if {
	some class, expected in expected_verdicts
	text.verdicts[class] == expected
}

# The standing notices, in the order they are shown.
expected_notices := [
	[
		"planning-aid",
		"This briefing is a planning aid. It reports what registered sources said. It does not predict what will happen.",
	],
	[
		"official-orders",
		# regal ignore:line-length
		"An official order comes first. If an authority closes a place or orders people to leave, follow the order, whatever this briefing says.",
	],
	[
		"sources-listed",
		"Only the sources listed in this briefing were checked. A warning that is not listed here may still exist.",
	],
	["check-again", "Check again before you go. This briefing stops being reliable at the time shown."],
]

test_the_standing_notices_are_as_expected if {
	[[entry.key, entry.text] | some entry in text.notices] == expected_notices
}

# What a verdict on a plan far ahead carries first (ADR 0055).
expected_far_ahead := [[
	"far-ahead",
	# regal ignore:line-length
	"This plan is more than two weeks away. Forecasts and most warnings for its dates do not exist yet, and this briefing cannot speak for them. Ask for a new briefing within two weeks of leaving, and again just before you go.",
]]

test_the_far_ahead_sentence_is_as_expected if {
	[[entry.key, entry.text] | some entry in text.far_ahead] == expected_far_ahead
}

# What release adds to a briefing.
expected_release := [[
	"summary-withheld",
	# regal ignore:line-length
	"No summary is shown, because the one written did not pass its checks. The verdict, the findings and the emergency plan are complete without it.",
]]

test_the_release_sentences_are_as_expected if {
	[[entry.key, entry.text] | some entry in text.release] == expected_release
}

test_no_two_notices_share_a_key if {
	keys := {entry.key | some part in [text.far_ahead, text.notices, text.release]; some entry in part}
	count(keys) == (count(text.far_ahead) + count(text.notices)) + count(text.release)
}
