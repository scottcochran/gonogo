"""reached.py: the ways a source fails to give an answer (ADR 0022).

"Reached means the whole answer arrived and was understood. The body decides,
not the status code." The ADR lists what is not an answer, and each has a
name here. All are NotReached, because all have one consequence: the source
did not answer, and policy is told so. They are told apart for the reader of
a log, and for tests.

  NotReached      Nothing whole arrived: an error, a timeout, a refused
                  connection, a redirect to a host that is not listed, a
                  response cut off at the size limit.
  Blocked         The source refused the request, with 401, 403 or 451. A
                  source may refuse the address a cloud asks from (probe.py)
  NotUnderstood   A body arrived and is not what the entry says it is: it
                  does not parse, or a record lacks a part a finding needs.
  Unresolved      A record's area could not be resolved (ADR 0021). A warning
                  that cannot be placed would be lost, so the record is not
                  dropped: the answer fails.

A failed call is never the source reporting nothing. Only a response that
says so is (ADR 0022).
"""


class NotReached(Exception):  # noqa: N818 - a state of a source, named as the ADR names it
    """A source did not give a whole answer that was understood."""


class Blocked(NotReached):
    """The source refused the request."""


class NotUnderstood(NotReached):
    """An answer arrived and could not be read as what the entry says it is."""


class Unresolved(NotReached):
    """A record's area could not be resolved."""
