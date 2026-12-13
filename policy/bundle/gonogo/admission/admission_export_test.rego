package gonogo.admission_test

import data.gonogo.admission

# The export stage (ADR 0037): a download pack the user asks for. It is
# counted by session, apart from the briefings, and the answer says how
# much map the pack may hold. The numbers are typed out here, not read from
# the limits table.

at_export(exports) := {
	"now": now,
	"stage": "export",
	"counts": {"session": {"exports_day": exports}},
}

for_the_export := {
	"outcome": "admit",
	"rules": ["admission.admit.export"],
	"refusals": [],
	"counted": [],
	"export": {"max_zoom": 15, "max_tiles": 2000},
}

test_a_first_pack_is_admitted_with_how_much_map_it_may_hold if {
	decision := admission.decision with input as at_export(0)
	decision == for_the_export
}

test_at_the_limit_the_pack_is_admitted if {
	decision := admission.decision with input as at_export(3)
	decision == for_the_export
}

test_past_the_limit_the_pack_is_refused_until_a_day_has_passed if {
	decision := admission.decision with input as at_export(4)
	decision == refused([because("session-exports-day", {"limit": 4, "retry_at": "2026-07-02T12:00:00Z"})])
}

# A pack costs no model call, so the briefing counts, the daily token budget
# and the operator's stop do not refuse it. Only its own count does.
test_a_pack_is_not_refused_for_the_briefing_limits if {
	given := object.union(at_export(0), {"counts": {
		"session": {"briefings_hour": 2, "briefings_day": 4, "runs_in_progress": 1},
		"address": {"briefings_hour": 10, "briefings_day": 30},
		"cloud": {"tokens_today": 200000, "stopped": true, "speech_stopped": true},
	}})
	decision := admission.decision with input as given
	decision == for_the_export
}

# The export stage reads nothing about the request, the plan or the
# envelope, so none of their limits apply to it.
test_a_pack_is_not_refused_for_the_size_of_the_envelope if {
	given := object.union(at_export(0), {
		"plan": {"profile": "event"},
		"envelope": {"area_km2": 999999, "duration_hours": 9999},
		"counts": {"run": {"tokens": 999999}},
	})
	decision := admission.decision with input as given
	decision == for_the_export
}

# With no count, or one that is not a number, the answer is the default.
test_a_pack_with_no_count_is_not_judged[note] if {
	some note, given in {
		"no count": {"now": now, "stage": "export", "counts": {}},
		"no session": {"now": now, "stage": "export", "counts": {"run": {"tokens": 0}}},
		"a word": at_export("none"),
		"below nought": at_export(-1),
	}
	decision := admission.decision with input as given
	decision == not_judged
}

# Only the export stage returns how much map a pack may hold.
test_no_other_stage_says_how_much_map_a_pack_may_hold[stage] if {
	some stage, given in {
		"request": request({}),
		"plan": at_plan("camping", "drive", "walk"),
		"envelope": at_envelope("event", 10, 10),
	}
	decision := admission.decision with input as given
	decision.outcome == "admit"
	not decision.export
}
