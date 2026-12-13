# log: what OPA's decision log may hold (ADR 0026, 0039).
#
# Every decision is logged, to the container's output. The input holds the
# plan: where a person will be, and when. It is erased from each entry
# before the entry is written. What remains is the decision id, the path of
# the decision, its result and the bundle's revision, which is the policy
# digest. A briefing names its decisions by those ids (ADR 0020).
package system.log

mask contains "/input"
