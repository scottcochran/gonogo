"""agents.policy: how the app asks policy (ADR 0026).

Policy decides; the app asks. The client here asks OPA for one whole
decision at a time, at the seven points the policy names, and checks the
question and the answer against the decision schemas in policy/schemas.
local.py runs the pinned OPA on this machine, as the sidecar does in a pod.
"""
