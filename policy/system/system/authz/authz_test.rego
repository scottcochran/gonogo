package system.authz_test

import data.system.authz

allowed := [
	["POST", ["v1", "data", "gonogo", "verdict", "decision"]],
	["POST", ["v1", "data", "gonogo", "sources", "plan", "decision"]],
	["POST", ["v1", "data", "gonogo", "build", "digest"]],
	["GET", ["health"]],
]

refused := [
	# The data cannot be read whole.
	["POST", ["v1", "data", "gonogo"]],
	["POST", ["v1", "data"]],
	["GET", ["v1", "data", "gonogo", "build", "digest"]],
	# Nothing outside gonogo may be asked.
	["POST", ["v1", "data", "system", "log", "mask"]],
	["POST", ["v1", "data", "fixtures", "x", "y"]],
	# Policy and data cannot be changed.
	["PUT", ["v1", "policies", "x"]],
	["DELETE", ["v1", "policies", "x"]],
	["PUT", ["v1", "data", "gonogo", "limits", "run"]],
	["PATCH", ["v1", "data", "gonogo", "limits", "run"]],
	["DELETE", ["v1", "data", "gonogo", "limits", "run"]],
	# Every other interface is closed.
	["GET", ["v1", "policies"]],
	["POST", ["v1", "query"]],
	["POST", ["v1", "compile"]],
	["GET", ["metrics"]],
	["GET", ["v1", "config"]],
	["GET", ["v1", "status"]],
	["POST", []],
]

test_a_decision_and_health_may_be_asked if {
	every request in allowed {
		authz.allow with input as {"method": request[0], "path": request[1]}
	}
}

test_everything_else_is_refused if {
	every request in refused {
		not authz.allow with input as {"method": request[0], "path": request[1]}
	}
}
