# authz: what OPA's own interface allows (ADR 0026).
#
# OPA listens on the loopback address only, and the app is its only caller.
# Even so, the interface is read-only: a caller may ask for a decision under
# gonogo, and OPA may be asked whether it is healthy. Nothing may load,
# change or delete a policy or data, and nothing may read the data whole.
# OPA asks this rule before every request when it runs with
# --authorization=basic.
package system.authz

default allow := false

# A decision: POST /v1/data/gonogo/<the decision's path>.
allow if {
	input.method == "POST"
	count(input.path) > 3
	input.path[0] == "v1"
	input.path[1] == "data"
	input.path[2] == "gonogo"
}

# Health: GET /health, with or without its query.
allow if {
	input.method == "GET"
	input.path == ["health"]
}
