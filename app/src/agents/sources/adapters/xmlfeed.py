"""xmlfeed.py: read a source that answers in XML.

The access pattern "xml" (ADR 0022): one request, answered with one XML
document. The entry's mapping names the outermost element, and the element
that is one record. The records are children of the outermost element.

A record's fields are plain, like any other pattern's:

  - each of the element's attributes, by its name
  - the text of each child element that holds text and no element

A child that holds elements of its own, such as a list of locations, is not
a field. A source that needs one names a mapper.

What this module knows:

  - Fetched text is untrusted (ADR 0023). The document is parsed by
    defusedxml, which refuses entity expansion, a document type that
    declares entities, and anything that reaches outside the document. A
    document it refuses is not an answer.
  - An answer is understood only if it parses, its outermost element has
    the name the entry gives, and every child of that element is a record.
    A page of HTML that happens to parse has another outermost element. A
    child that is not a record is something this module was not told of,
    and it does not guess that it is harmless.
  - No record there is the source saying there is nothing. No other
    response is.

It asks like the json adapter, with one request to one address. Names with
a namespace, and records deeper than the outermost element, arrive with the
first source that has them.

Element and ParseError are imported from the standard library for their
types alone. Nothing here parses with it.

The module is not named xml.py: that is the standard library's name.
"""

from collections.abc import Mapping
from typing import Any
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source

ADAPTER = "xml"


def request(source: Source, envelope: Mapping[str, Any], window: Window) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request. Raises ValueError
    if the entry is not one this adapter can ask."""
    return common.named(source, ADAPTER, envelope, window)


def _fields(record: Element) -> dict[str, Any]:
    """One record element as plain fields."""
    fields: dict[str, Any] = dict(record.attrib)
    for child in record:
        if len(child) == 0:
            text = (child.text or "").strip()
            fields[child.tag] = text or None
    return fields


def read(
    source: Source, fetched: Fetched, envelope: Mapping[str, Any] | None = None, outlines: Outlines | None = None
) -> Answer:
    """Read one response as the source's answer. Raises NotReached, or one of
    its kinds, if it is not one."""
    mapping = common.mapping_of(source)
    if mapping.records is None or mapping.root is None or mapping.nothing != "no-records":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter needs the names of the outermost element and of a record")
    try:
        root: Element = fromstring(fetched.response.body)
    except (ParseError, DefusedXmlException, ValueError) as error:
        raise NotUnderstood(f"the body is not XML this client reads: {type(error).__name__}: {error}") from error
    if root.tag != mapping.root:
        raise NotUnderstood(f"the outermost element is {root.tag}, not {mapping.root}")
    for number, child in enumerate(root, 1):
        if child.tag != mapping.records:
            raise NotUnderstood(f"element {number} is a {child.tag}, not a {mapping.records}")
    one = common.page(source, ((_fields(record), None) for record in root), fetched, outlines=outlines)
    return common.answer(source, [one], envelope)


class XMLFeed:
    """Asks sources of the "xml" pattern, through a fetcher."""

    def __init__(self, fetcher: Fetcher, outlines: Outlines | None = None) -> None:
        self._fetcher = fetcher
        self._outlines = outlines

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask a source about an envelope and a span of time. A source that
        fails is an answer that says it was not reached, and why."""
        address, parameters = request(source, envelope, window)
        try:
            return await self._fetcher.fetch(
                source, address, parameters, "xml", lambda fetched: read(source, fetched, envelope, self._outlines)
            )
        except NotReached as error:
            return not_reached(source.id, common.problem(error))
