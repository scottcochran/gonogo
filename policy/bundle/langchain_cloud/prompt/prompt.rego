# METADATA
# scope: package
# schemas:
#   - input: schema.decisions.prompt.input
package langchain_cloud.prompt

import data.langchain_cloud.prompts
import data.langchain_cloud.vocabulary

# The prompt (ADR 0028): what a model role is told. The worker asks before
# each model step, for a role and, once the plan has one, a profile. It gets
# the text and the names of the parts it was joined from.
#
# This package selects and joins. It writes nothing: every word is in the
# prompts table.
#
# No prompt is the answer when no rule gives one. The step then fails
# (ADR 0026): a model is never called with a prompt that is short of a
# part.
default decision := {"ok": false, "rules": ["prompt.default"], "parts": []}

# METADATA
# entrypoint: true
decision := {
	"ok": true,
	"rules": ["prompt.assembled"],
	"parts": [piece.part | some piece in pieces],
	"prompt": concat("\n\n", [piece.text | some piece in pieces]),
} if {
	input.role in {role | some role in vocabulary.roles}

	# The shared part and the role's own are both there.
	count({slot | some slot in ["system", "role"]; found[slot]}) == 2

	# A profile is not needed: intake and the first classification run before
	# the plan has one. One that is given is one the vocabulary has.
	count(known) == count(given)
}

# The profile as given. Empty when the input has none.
given contains input.profile

known contains profile if {
	some profile in given
	profile in vocabulary.profiles
}

# The parts, in the order they are joined. The addition is there only where
# the table has one for this profile and this role.
pieces := [found[slot] | some slot in ["system", "role", "addition"]; found[slot]]

found["system"] := {"part": "system", "text": prompts.system}

found["role"] := {"part": sprintf("roles.%s", [input.role]), "text": prompts.roles[input.role]}

found["addition"] := {
	"part": sprintf("additions.%s.%s", [input.profile, input.role]),
	"text": prompts.additions[input.profile][input.role],
}
