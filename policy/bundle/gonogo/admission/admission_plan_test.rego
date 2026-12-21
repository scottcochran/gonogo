package gonogo.admission_test

import data.gonogo.admission
import data.gonogo.profiles_test

# The plan stage and the envelope stage (ADR 0017, 0026, 0034).

profile_names := ["travel", "camping", "event", "mission", "emergency-response"]

mode_names := ["drive", "cycle", "walk"]

# ---- The plan stage -----------------------------------------------------------------

# One answer typed out in full: a camping trip driven in and walked out.
test_a_camping_plan_driven_in_and_walked_out if {
	decision := admission.decision with input as at_plan("camping", "drive", "walk")
	decision == {
		"outcome": "admit",
		"rules": ["admission.admit.plan"],
		"refusals": [],
		"counted": [],
		"margins": {
			"destination_radius_km": 30,
			"slack_before_hours": 12,
			"slack_after_hours": 24,
			"ingress": {"mode": "drive", "corridor_width_km": 10, "delay_hours": 4, "speed_kmh": 40},
			"egress": {"mode": "walk", "corridor_width_km": 5, "delay_hours": 8, "speed_kmh": 3},
		},
		"limits": {
			"envelope": {"max_area_km2": 20000, "max_duration_hours": 336},
			"run": {"tokens_per_run": 60000, "deadline_seconds": 120},
		},
		"emergency_plan": {
			"egress": {"alternate": true, "shared_ends_km": 5},
			"facilities": {
				"hospital": {"required": true, "max_distance_km": 150, "min_tier": 2},
				"shelter": {"required": false, "max_distance_km": 100, "min_tier": 4},
				"station": {"required": false, "max_distance_km": 100, "min_tier": 4},
			},
			"check_in_max_gap_hours": 12,
		},
	}
}

# What the plan stage returns for the modes of the two legs, built from a
# profile's margins, envelope limits and emergency table as they are typed
# out in the profiles' tests.
for_the_plan(margins, envelope, emergency, ingress, egress) := {
	"outcome": "admit",
	"rules": ["admission.admit.plan"],
	"refusals": [],
	"counted": [],
	"margins": {
		"destination_radius_km": margins.destination_radius_km,
		"slack_before_hours": margins.slack_before_hours,
		"slack_after_hours": margins.slack_after_hours,
		"ingress": leg(margins, ingress),
		"egress": leg(margins, egress),
	},
	"limits": {
		"envelope": envelope,
		"run": {"tokens_per_run": 60000, "deadline_seconds": 120},
	},
	"emergency_plan": {
		"egress": {"alternate": emergency.alternate, "shared_ends_km": emergency.shared_ends_km},
		"facilities": {
			"hospital": facility(emergency.hospital),
			"shelter": facility(emergency.shelter),
			"station": facility(emergency.station),
		},
		"check_in_max_gap_hours": emergency.check_in_max_gap_hours,
	},
}

leg(margins, mode) := {
	"mode": mode,
	"corridor_width_km": margins[mode][0],
	"delay_hours": margins[mode][1],
	"speed_kmh": margins[mode][2],
}

facility(cells) := {"required": cells[0], "max_distance_km": cells[1], "min_tier": cells[2]}

# Every profile, with every mode in and every mode out.
test_the_plan_stage_returns_the_profiles_tables_for_the_modes_of_both_legs if {
	right := {[profile, ingress, egress] |
		some profile in profile_names
		some ingress in mode_names
		some egress in mode_names
		decision := admission.decision with input as at_plan(profile, ingress, egress)
		decision == for_the_plan(
			profiles_test.expected_margins[profile],
			profiles_test.expected_envelope_limits[profile],
			profiles_test.expected_emergency[profile],
			ingress,
			egress,
		)
	}
	count(right) == 45
}

# The two legs are read apart: the way in's margins are not the way out's.
test_the_two_legs_have_their_own_margins if {
	one_way := admission.decision with input as at_plan("travel", "drive", "walk")
	other_way := admission.decision with input as at_plan("travel", "walk", "drive")
	one_way.margins.ingress == other_way.margins.egress
	one_way.margins.egress == other_way.margins.ingress
	not one_way.margins.ingress == one_way.margins.egress
}

# ---- The run's tokens ----------------------------------------------------------------

# Checked at the two later stages: the first that know the number. The
# count is used up when it reaches the limit.
test_a_run_that_has_spent_its_tokens_is_refused[stage] if {
	some stage, given in {
		"plan": at_plan("travel", "drive", "drive"),
		"envelope": at_envelope("travel", 10, 10),
	}
	kept := admission.decision with input as object.union(given, {"counts": {"run": {"tokens": 59999}}})
	kept.outcome == "admit"
	spent := admission.decision with input as object.union(given, {"counts": {"run": {"tokens": 60000}}})
	spent == refused([because("run-tokens", {"limit": 60000})])
}

test_a_count_of_tokens_that_is_not_a_number_gets_the_default if {
	defaulted := {[stage, kind] |
		some stage, given in {
			"plan": at_plan("travel", "drive", "drive"),
			"envelope": at_envelope("travel", 10, 10),
		}
		some kind, value in not_numbers
		decision := admission.decision with input as object.union(given, {"counts": {"run": {"tokens": value}}})
		decision == not_judged
	}
	count(defaulted) == 10
}

# A run over its tokens is refused by name even when its plan cannot be
# read.
test_a_spent_run_is_named_whatever_the_plan if {
	given := object.union(at_plan("holiday", "fly", "sail"), {"counts": {"run": {"tokens": 60000}}})
	decision := admission.decision with input as given
	decision == refused([because("run-tokens", {"limit": 60000})])
}

# ---- The envelope stage -----------------------------------------------------------------

in_envelope := {"outcome": "admit", "rules": ["admission.admit.envelope"], "refusals": [], "counted": []}

test_an_envelope_at_both_its_limits_is_admitted[profile] if {
	some profile, limits in profiles_test.expected_envelope_limits
	given := at_envelope(profile, limits.max_area_km2, limits.max_duration_hours)
	decision := admission.decision with input as given
	decision == in_envelope
}

test_an_empty_envelope_is_admitted[profile] if {
	some profile in profile_names
	decision := admission.decision with input as at_envelope(profile, 0, 0)
	decision == in_envelope
}

# A size is refused when it is over its limit, by however little. A size
# need not be a whole number.
test_an_envelope_past_its_area_is_refused[profile] if {
	some profile, limits in profiles_test.expected_envelope_limits
	given := at_envelope(profile, limits.max_area_km2 + 0.5, limits.max_duration_hours)
	decision := admission.decision with input as given
	decision == refused([because("envelope-area", {"limit": limits.max_area_km2})])
}

test_an_envelope_past_its_duration_is_refused[profile] if {
	some profile, limits in profiles_test.expected_envelope_limits
	given := at_envelope(profile, limits.max_area_km2, limits.max_duration_hours + 0.5)
	decision := admission.decision with input as given
	decision == refused([because("envelope-duration", {"limit": limits.max_duration_hours})])
}

# The numbers above come from the table typed in the profiles' tests. One
# is typed here in full.
test_an_event_of_five_thousand_and_one_square_kilometres_is_refused if {
	decision := admission.decision with input as at_envelope("event", 5001, 96)
	decision.refusals == [{
		"rule": "admission.refuse.envelope-area",
		"text": "The plan covers too large an area to assess. Shorten the route or choose a smaller destination.",
		"limit": 5000,
	}]
}

# Every reason at once, in the vocabulary's order.
test_every_reason_at_the_envelope_is_given_in_one_order if {
	given := object.union(at_envelope("event", 5001, 97), {"counts": {"run": {"tokens": 60000}}})
	decision := admission.decision with input as given
	decision == refused([
		because("run-tokens", {"limit": 60000}),
		because("envelope-area", {"limit": 5000}),
		because("envelope-duration", {"limit": 96}),
	])
}

test_a_size_that_is_not_a_number_gets_the_default if {
	defaulted := {[part, kind] |
		some part in ["area_km2", "duration_hours"]
		some kind, value in not_numbers
		given := object.union(at_envelope("travel", 10, 10), {"envelope": {part: value}})
		decision := admission.decision with input as given
		decision == not_judged
	}
	count(defaulted) == 10
}

# The same envelope is within one profile's limit and past another's.
test_the_limit_is_the_profiles_own if {
	travel := admission.decision with input as at_envelope("travel", 30000, 100)
	travel == in_envelope
	camping := admission.decision with input as at_envelope("camping", 30000, 100)
	camping == refused([because("envelope-area", {"limit": 20000})])
}
