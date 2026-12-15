// stages.ts: the stages of a run (ADR 0018), grouped as a person would follow
// them. The events name each stage as the graph does; this says which group
// it belongs to and where the run has got to.

export interface Group {
  key: string;
  label: string;
  steps: readonly string[];
}

export const GROUPS: readonly Group[] = [
  { key: "request", label: "Checking the request", steps: ["admit-request", "intake"] },
  { key: "plan", label: "Confirming the plan with you", steps: ["complete-plan", "admit-plan"] },
  { key: "area", label: "Working out the area to check", steps: ["envelope"] },
  { key: "sources", label: "Asking the sources", steps: ["source-plan", "specialist", "sufficiency"] },
  { key: "emergency", label: "Checking the emergency plan", steps: ["emergency"] },
  { key: "verdict", label: "Reaching a verdict", steps: ["verdict"] },
  { key: "briefing", label: "Writing the briefing", steps: ["narrate", "release"] },
];

// A run that takes the emergency path, or cannot be assessed, ends early.
export const ENDING_EARLY: readonly string[] = ["emergency-briefing", "not-assessed"];

export type Progress = "done" | "now" | "to come";

function group(step: string): number {
  return GROUPS.findIndex((each) => each.steps.includes(step));
}

// Each group's progress, from the steps that have finished. A group is done
// once its last step has finished or a later group has begun; the first
// group not done is the one in hand while the run goes on.
export function progress(finished: readonly string[], going: boolean): Progress[] {
  const reached = Math.max(-1, ...finished.map(group));
  const states: Progress[] = GROUPS.map((each, index) => {
    if (index < reached) return "done";
    const last = each.steps[each.steps.length - 1];
    if (index === reached && last !== undefined && finished.includes(last)) return "done";
    return "to come";
  });
  const next = states.indexOf("to come");
  if (going && next >= 0) states[next] = "now";
  return states;
}
