"""registry.py: read the source registry, and refuse one that is wrong.

The registry is one YAML file per source (ADR 0021). Everything in the app
that names a source reads it through this module: the adapters, the ledger of
the briefing, the tests. So the app has one view of a source, typed, and never
a dictionary read by hand in ten places.

The files are checked here again, against the same schema that
scripts/build-registry.py uses. That script runs when the repository is
checked. This module runs when the app starts, on the files the image was
built with, and the app must not trust a file because a check passed
somewhere else. A registry with any problem is refused whole, with every
problem named: an app that started with half its sources would report the
other half as nothing.

Six checks here go further than the schema can:

  - A key written twice in one file is refused. YAML keeps the last one
    without a sound, so a second "tier:" lower down would win unseen.
  - The day a licence was read must be a day on the calendar.
  - Every address a source is asked at must be on a host the entry lists.
    The hosts are the only places a request may go (ADR 0022), so an address
    on any other could never be asked.
  - The bands of a level must rise, and only the last may have no bound. A
    band after an unbounded one, or below the one before it, would never be
    reached, and its level would be a row nobody could test.
  - A mapping's domain must be one the source serves. Policy reads the
    source's domains (ADR 0027); a finding in any other would be one policy
    never expected of it.
  - A listing names every address of its source once, and every kind of
    facility the source lists (ADR 0050). An address with no kind could not
    be read, and a kind no address lists would be promised and never found.

A source of the past has a history in place of a mapping (ADR 0051), and
serves the domain its findings are in.

Policy reads a copy of a few attributes (ADR 0027). The copy is generated
from these files, and a test compares it with what this module reads.

Names that the policy vocabulary lists, such as a domain or a kind of
facility, are plain text here. The schema checks them against the vocabulary;
a second list in code would be one more place to drift.

Where the files are is the caller's to say. How the image carries them is
decided when the image is (ADR 0009, 0021).
"""

import datetime
import itertools
import json
from collections.abc import Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

# The domain a source of the past serves (vocabulary.domains, ADR 0025).
PAST = "seasonal-and-historical"

type CoverageKind = Literal["global", "countries", "states", "world_except", "sites"]


@dataclass(frozen=True, slots=True)
class Owner:
    """Who runs a source. The type is what kind of body it is, not the tier."""

    name: str
    type: str


@dataclass(frozen=True, slots=True)
class Coverage:
    """Where a source speaks (ADR 0021).

    The codes name outlines: ISO 3166-1 for countries, ISO 3166-2 for states.
    "world_except" is every country but those named. "global" has no codes.
    "sites" has one, and it is a kind of site, such as "park": the source
    speaks inside the outlines of that kind and nowhere else (ADR 0049).
    The outlines themselves arrive with the code that reads them.
    """

    kind: CoverageKind
    codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Reading:
    """What a person found in a source's terms, and the day they read them.

    Storing and passing on are separate permissions (ADR 0021).
    """

    read: datetime.date
    store: bool
    redistribute: bool
    attribution: str
    conditions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Licence:
    """A source's terms page, and the reading of it.

    No reading means nobody has read the terms yet. Such a source is never
    asked; the schema sees to that.
    """

    terms: str
    reading: Reading | None


@dataclass(frozen=True, slots=True)
class BoxNames:
    """The names of the parameters that carry a box, in degrees."""

    west: str
    south: str
    east: str
    north: str


@dataclass(frozen=True, slots=True)
class ZoneNames:
    """How a source is asked by the Weather Service's zones (ADR 0043): the
    parameter that carries the areas the zones are in, and where a zone that
    is not kept is fetched."""

    parameter: str
    address: str


@dataclass(frozen=True, slots=True)
class SiteNames:
    """How a source is asked about the sites a plan touches (ADR 0049): the
    parameter that carries their codes, and the field of a record that says
    which site it is about."""

    parameter: str
    field: str


@dataclass(frozen=True, slots=True)
class PointNames:
    """The names of the parameters that carry a point, in degrees."""

    latitude: str
    longitude: str


@dataclass(frozen=True, slots=True)
class WindowNames:
    """The names of the parameters that carry the start and the end of the
    time asked about."""

    start: str
    end: str


@dataclass(frozen=True, slots=True)
class RecentNames:
    """The names of the parameters that carry the first and the last day, and
    how many days back from today are asked about, for a source that lists
    events by the days they happened on."""

    start: str
    end: str
    days: int


@dataclass(frozen=True, slots=True)
class Values:
    """Some values of one field, matched as text, exactly."""

    field: str
    values: frozenset[str]

    def holds(self, record: Mapping[str, Any]) -> bool:
        return record.get(self.field) in self.values


@dataclass(frozen=True, slots=True)
class OutlineNames:
    """Where a source draws each record's area, in an answer of its own (ADR
    0021): the one address, and the shapes there that are not the area."""

    address: str
    without: Values | None


@dataclass(frozen=True, slots=True)
class Query:
    """The parameters of a request (ADR 0022): names and fixed values, and no
    more. The adapter knows the protocol; this says what this source calls
    things."""

    fixed: Mapping[str, str]
    box: BoxNames | None
    window: WindowNames | None
    # How many records one request asks for, of a source that answers in pages.
    page_size: int | None
    # For a source asked by country: the code list that holds its names for them.
    countries: str | None
    # For a source asked by the Weather Service's zones.
    zones: ZoneNames | None
    # For a source that lists events by the days they happened on.
    recent: RecentNames | None = None
    # For a source that draws each record's area in an answer of its own.
    outlines: OutlineNames | None = None
    # For a source asked at points (ADR 0047): the property of a point's
    # answer that holds the address of the second request.
    follow: str | None = None
    # For a source asked at points whose answer for a point is the whole of it.
    point: PointNames | None = None
    # For a source that speaks only for sites (ADR 0049).
    sites: SiteNames | None = None


@dataclass(frozen=True, slots=True)
class KeyName:
    """A key a source needs: the name it is read under, from the environment,
    and the header or the parameter it is sent in. Never the key."""

    name: str
    header: str | None
    parameter: str | None


@dataclass(frozen=True, slots=True)
class Access:
    """How a source is asked (ADR 0021, 0022).

    The adapter is the access pattern: "arcgis", "geojson", "json" or "xml".
    Each address is where a first request goes, with no query: one for most
    sources, one for each layer of a source published in layers. The hosts
    are every host a request may go to. The area is how the source is asked
    about one: "box", "point", "states", "countries", "zones", "sites" or
    "none".

    The query holds the parameters of a request. A source has none until an
    adapter reads it.
    """

    adapter: str
    addresses: tuple[str, ...]
    hosts: tuple[str, ...]
    area: str
    key: KeyName | None
    query: Query | None


@dataclass(frozen=True, slots=True)
class Rate:
    """A rate limit as the owner states it: so many requests in so many
    seconds, and the page that says so."""

    requests: int
    seconds: int
    page: str


@dataclass(frozen=True, slots=True)
class Limits:
    """What a source's owner says of how often it may be asked.

    No rate means no number was found: the owner gives none, or keeps it to
    itself. It does not mean there is no limit.
    """

    rate: Rate | None


@dataclass(frozen=True, slots=True)
class Band:
    """One band of numbers: every number below the bound, and not in an
    earlier band, has this level. No bound means every number that is left."""

    below: float | None
    level: str


@dataclass(frozen=True, slots=True)
class Level:
    """How one level of a finding is filled (ADR 0022): exactly one of a
    fixed value, a field with a table, or a field with bands."""

    value: str | None
    field: str | None
    table: Mapping[str, str] | None
    bands: tuple[Band, ...] | None


@dataclass(frozen=True, slots=True)
class TimeField:
    """A time of a finding: the field it is read from, and the format."""

    field: str
    format: str


@dataclass(frozen=True, slots=True)
class FieldMap:
    """How one record of a source becomes a finding (ADR 0019, 0022).

    "nothing" says what an answer with nothing in it looks like, and "area"
    how a record gets its area. The domain and category are the same for
    every record. The kind and the response are too, or come from a table.
    The three levels come from a value, a table or bands. The headline, the link and the area's name are fields of the
    record, as they stand; the times are fields in a named format. A source
    whose records have no page of their own has no link field, and each of
    its findings links to the source's own link.

    "records" names the property of an answer that holds its records, for the
    json pattern. "mapper" names the function that prepares each record
    first, for a source whose records need more than fields (mappers.py).
    """

    nothing: str
    area: str
    name: str | None
    kind: Level
    domain: str
    category: str
    severity: Level
    urgency: Level
    certainty: Level
    response: Level
    headline: str
    link: str | None
    issued: TimeField | None
    effective: TimeField | None
    expires: TimeField | None
    records: str | None
    mapper: str | None
    # For a record placed by a country: the field that holds its code, and
    # the code list the code is from.
    code: str | None
    code_list: str | None
    # For a record placed by zones: the field that holds the zones it names.
    zones: str | None
    # For the xml pattern: the name of the answer's outermost element.
    root: str | None
    # For a record placed by an outline of its own: the field that holds the
    # outline's address.
    outline: str | None = None
    # For an answer that is one document: the function that takes its records
    # out (layouts.py), and the records that are not findings (ADR 0047).
    layout: str | None = None
    quiet: Values | None = None
    # The records that can say nothing about a risk: left out, and counted
    # (ADR 0048).
    leave_out: Values | None = None
    # The property of an answer that says how many records there are. An answer
    # that holds fewer was cut off.
    total: str | None = None


@dataclass(frozen=True, slots=True)
class Listing:
    """How a record of a facility source becomes a facility (ADR 0050): the
    field that holds its name, the kind each address lists, and, for a source
    that says whether a place is open, the values that mean it is."""

    name: str
    # Each address and the kind of facility it lists, in the entry's order.
    layers: tuple[tuple[str, str], ...]
    open: Values | None = None

    def kind(self, address: str) -> str:
        """The kind of facility an address lists."""
        return dict(self.layers)[address]


@dataclass(frozen=True, slots=True)
class EventSize:
    """How large an event was: the number of policy's table it is held
    against, the field that holds it, and the parameter that asks for none
    smaller, where the source has one."""

    number: str
    field: str
    parameter: str | None


@dataclass(frozen=True, slots=True)
class CountyFields:
    """The fields that place a record by its county, and the values that mean
    the whole state."""

    state: str
    county: str
    statewide: Values


@dataclass(frozen=True, slots=True)
class History:
    """How the records of past years are counted (ADR 0025, 0051)."""

    category: Level
    # Values of the category's field that are known, and not counted.
    not_counted: frozenset[str]
    began: TimeField
    ended: str | None
    # The last year the record is whole for, where it stops short of now.
    whole_to: int | None
    size: EventSize | None
    since: str | None
    without: Values | None
    records: str | None
    county: CountyFields | None


@dataclass(frozen=True, slots=True)
class Source:
    """One source, as its file describes it.

    A source that is asked and has no access cannot be asked yet: nobody has
    found where. Access and limits come together or not at all, and a
    link-only source has neither; the schema sees to both. A source has a
    mapping, and the parameters of its requests, once an adapter reads it. A
    facility source has a listing in its place (ADR 0050), and a source of
    the past a history (ADR 0051).
    """

    id: str
    name: str
    link: str
    owner: Owner
    tier: int
    domains: tuple[str, ...]
    facilities: tuple[str, ...]
    max_age_hours: int
    link_only: bool
    link_only_because: str | None
    coverage: Coverage | None
    licence: Licence | None
    access: Access | None
    limits: Limits | None
    mapping: FieldMap | None
    listing: Listing | None = None
    history: History | None = None


class RegistryError(Exception):
    """The registry was refused. Every problem found is in `problems`."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems: tuple[str, ...] = tuple(problems)
        super().__init__(f"{len(self.problems)} problem(s) in the source registry:\n" + "\n".join(self.problems))


class Registry(Mapping[str, Source]):
    """Every source, by id, in the order of the ids. It cannot be changed."""

    def __init__(self, sources: Iterable[Source]) -> None:
        self._sources = {source.id: source for source in sorted(sources, key=lambda source: source.id)}

    def __getitem__(self, identifier: str) -> Source:
        return self._sources[identifier]

    def __iter__(self) -> Iterator[str]:
        return iter(self._sources)

    def __len__(self) -> int:
        return len(self._sources)

    def asked(self) -> tuple[Source, ...]:
        """The sources the app asks."""
        return tuple(source for source in self._sources.values() if not source.link_only)

    def link_only(self) -> tuple[Source, ...]:
        """The sources listed for the user to check by hand, and never asked."""
        return tuple(source for source in self._sources.values() if source.link_only)

    def without_access(self) -> tuple[Source, ...]:
        """The sources that are asked and cannot be yet: no entry says where."""
        return tuple(source for source in self.asked() if source.access is None)

    def read(self) -> tuple[Source, ...]:
        """The sources an adapter can read: each has a mapping."""
        return tuple(source for source in self._sources.values() if source.mapping is not None)

    def listed(self) -> tuple[Source, ...]:
        """The facility sources that are read: each has a listing."""
        return tuple(source for source in self._sources.values() if source.listing is not None)

    def counted(self) -> tuple[Source, ...]:
        """The sources of the past that are counted: each has a history."""
        return tuple(source for source in self._sources.values() if source.history is not None)


class _NoRepeatedKeys(yaml.SafeLoader):
    """The safe loader, except that a key written twice in one mapping is an
    error. PyYAML keeps the last one and says nothing."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen: set[Hashable] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if not isinstance(key, Hashable):
                continue  # PyYAML refuses such a key itself, below.
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"the key {key!r} is written twice", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _coverage(value: Any) -> Coverage | None:
    if value is None:
        return None
    if value == "global":
        return Coverage(kind="global", codes=())
    # The schema allows exactly one of the four keys.
    if "sites" in value:
        return Coverage(kind="sites", codes=(value["sites"],))
    kind: CoverageKind
    for kind in ("countries", "states", "world_except"):
        if kind in value:
            return Coverage(kind=kind, codes=tuple(value[kind]))
    raise AssertionError(f"coverage the schema should have refused: {value!r}")


def _licence(value: Any) -> Licence | None:
    if value is None:
        return None
    if "read" not in value:
        return Licence(terms=value["terms"], reading=None)
    return Licence(
        terms=value["terms"],
        reading=Reading(
            read=datetime.date.fromisoformat(value["read"]),
            store=value["store"],
            redistribute=value["redistribute"],
            attribution=value["attribution"],
            conditions=tuple(value.get("conditions", ())),
        ),
    )


def _values(value: Any) -> Values | None:
    if value is None:
        return None
    return Values(field=value["field"], values=frozenset(value["values"]))


def _query(value: Any) -> Query | None:
    if value is None:
        return None
    box, window, page = value.get("box"), value.get("window"), value.get("page")
    recent, outlines = value.get("recent"), value.get("outlines")
    point, sites = value.get("point", {}), value.get("sites")
    return Query(
        fixed=MappingProxyType(dict(value.get("fixed", {}))),
        box=BoxNames(west=box["west"], south=box["south"], east=box["east"], north=box["north"]) if box else None,
        window=WindowNames(start=window["start"], end=window["end"]) if window else None,
        page_size=page["size"] if page else None,
        countries=value["countries"]["list"] if "countries" in value else None,
        zones=ZoneNames(parameter=value["zones"]["parameter"], address=value["zones"]["address"])
        if "zones" in value
        else None,
        recent=RecentNames(start=recent["start"], end=recent["end"], days=recent["days"]) if recent else None,
        outlines=OutlineNames(address=outlines["address"], without=_values(outlines.get("without")))
        if outlines
        else None,
        follow=point.get("follow"),
        point=PointNames(latitude=point["latitude"], longitude=point["longitude"]) if "latitude" in point else None,
        sites=SiteNames(parameter=sites["parameter"], field=sites["field"]) if sites else None,
    )


def _key(value: Any) -> KeyName | None:
    if value is None:
        return None
    return KeyName(name=value["name"], header=value.get("header"), parameter=value.get("parameter"))


def _access(value: Any) -> Access | None:
    if value is None:
        return None
    return Access(
        adapter=value["adapter"],
        addresses=tuple(value["addresses"]),
        hosts=tuple(value["hosts"]),
        area=value["area"],
        key=_key(value.get("key")),
        query=_query(value.get("query")),
    )


def _level(value: Any) -> Level:
    table, bands = value.get("table"), value.get("bands")
    return Level(
        value=value.get("value"),
        field=value.get("field"),
        table=MappingProxyType(dict(table)) if table is not None else None,
        bands=tuple(Band(below=band.get("below"), level=band["is"]) for band in bands) if bands is not None else None,
    )


def _time(value: Any) -> TimeField | None:
    if value is None:
        return None
    return TimeField(field=value["field"], format=value["time"])


def _mapping(value: Any) -> FieldMap | None:
    if value is None:
        return None
    name, link = value.get("name"), value.get("link")
    return FieldMap(
        nothing=value["nothing"],
        area=value["area"],
        name=name["field"] if name else None,
        kind=_level(value["kind"]),
        domain=value["domain"]["value"],
        category=value["category"]["value"],
        severity=_level(value["severity"]),
        urgency=_level(value["urgency"]),
        certainty=_level(value["certainty"]),
        response=_level(value["response"]),
        headline=value["headline"]["field"],
        link=link["field"] if link else None,
        issued=_time(value.get("issued")),
        effective=_time(value.get("effective")),
        expires=_time(value.get("expires")),
        records=value.get("records"),
        mapper=value.get("mapper"),
        code=value["code"]["field"] if "code" in value else None,
        code_list=value["code"]["list"] if "code" in value else None,
        zones=value["zones"]["field"] if "zones" in value else None,
        root=value.get("root"),
        outline=value["outline"]["field"] if "outline" in value else None,
        layout=value.get("layout"),
        quiet=_values(value.get("quiet")),
        leave_out=_values(value.get("leave_out")),
        total=value.get("total"),
    )


def _limits(value: Any) -> Limits | None:
    if value is None:
        return None
    if not value["stated"]:
        return Limits(rate=None)
    return Limits(rate=Rate(requests=value["requests"], seconds=value["seconds"], page=value["page"]))


def _listing(value: Any) -> Listing | None:
    if value is None:
        return None
    return Listing(
        name=value["name"]["field"],
        layers=tuple((layer["address"], layer["kind"]) for layer in value["layers"]),
        open=_values(value.get("open")),
    )


def _history(value: Any) -> History | None:
    if value is None:
        return None
    category, size, by = value["category"], value.get("size"), value.get("county")
    return History(
        category=_level(category),
        not_counted=frozenset(category.get("not_counted", ())),
        began=TimeField(field=value["began"]["field"], format=value["began"]["time"]),
        ended=value["ended"]["field"] if "ended" in value else None,
        whole_to=value.get("whole_to"),
        size=EventSize(number=size["number"], field=size["field"], parameter=size.get("parameter")) if size else None,
        since=value["since"]["parameter"] if "since" in value else None,
        without=_values(value.get("without")),
        records=value.get("records"),
        county=CountyFields(
            state=by["state"],
            county=by["county"],
            statewide=Values(field=by["statewide"]["field"], values=frozenset(by["statewide"]["values"])),
        )
        if by
        else None,
    )


def _off_the_listing(source: Source, listing: Listing) -> Iterator[str]:
    """Yield a problem for each address the listing and the access do not
    share, and each kind the listing and the source do not."""
    addresses = [address for address, _ in listing.layers]
    asked = source.access.addresses if source.access is not None else ()
    for address in asked:
        if addresses.count(address) != 1:
            yield f"/listing/layers: {address} is named {addresses.count(address)} times, and must be once"
    for address in addresses:
        if address not in asked:
            yield f"/listing/layers: {address} is not an address the source is asked at"
    kinds = {kind for _, kind in listing.layers}
    for kind in sorted(kinds ^ set(source.facilities)):
        where = "the listing" if kind in kinds else "facilities"
        yield f"/listing/layers: {kind} is only in {where}"


def _off_the_hosts(access: Access) -> Iterator[str]:
    """Yield a problem for each address that is on none of the hosts."""
    for address in access.addresses:
        host = urlsplit(address).hostname
        if host not in access.hosts:
            yield f"/access/addresses: {address} is on {host}, which is not one of the hosts"


def _beyond_the_schema(source: Source) -> Iterator[str]:
    """Yield each problem in how a source is asked and read that the schema
    cannot see."""
    if source.access is not None:
        yield from _off_the_hosts(source.access)
    if source.listing is not None:
        yield from _off_the_listing(source, source.listing)
    if source.history is not None and PAST not in source.domains:
        yield f"/history: the source does not serve {PAST}"
    mapping = source.mapping
    if mapping is None:
        return
    if mapping.domain not in source.domains:
        yield f"/mapping/domain: {mapping.domain} is not a domain the source serves"
    for name in ("severity", "urgency", "certainty"):
        level: Level = getattr(mapping, name)
        bounds = [band.below for band in level.bands or ()]
        if any(bound is None for bound in bounds[:-1]):
            yield f"/mapping/{name}/bands: only the last band may have no bound"
        numbers = [bound for bound in bounds if bound is not None]
        if any(later <= earlier for earlier, later in itertools.pairwise(numbers)):
            yield f"/mapping/{name}/bands: the bounds must rise"


def _source(entry: Any) -> Source:
    """Build a source from an entry that has passed the schema."""
    return Source(
        id=entry["id"],
        name=entry["name"],
        link=entry["link"],
        owner=Owner(name=entry["owner"]["name"], type=entry["owner"]["type"]),
        tier=entry["tier"],
        domains=tuple(entry["domains"]),
        facilities=tuple(entry["facilities"]),
        max_age_hours=entry["max_age_hours"],
        link_only=entry["link_only"],
        link_only_because=entry.get("link_only_because"),
        coverage=_coverage(entry.get("coverage")),
        licence=_licence(entry.get("licence")),
        access=_access(entry.get("access")),
        limits=_limits(entry.get("limits")),
        mapping=_mapping(entry.get("mapping")),
        listing=_listing(entry.get("listing")),
        history=_history(entry.get("history")),
    )


def load_registry(directory: Path, schema: Path) -> Registry:
    """Read every `*.yaml` in `directory` as a source, checked against `schema`.

    Raises RegistryError, naming every problem, if any file is wrong, if an
    entry has a fault the schema cannot see (the module's opening lists
    them), if two sources share a name or a link, or if there is no source at
    all.
    """
    try:
        rules = json.loads(schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(rules)
    except (OSError, ValueError, SchemaError) as error:
        raise RegistryError([f"{schema.name}: not a usable schema: {error}"]) from error
    validator = Draft202012Validator(rules)

    problems: list[str] = []
    sources: list[Source] = []
    for path in sorted(directory.glob("*.yaml")):
        try:
            # The loader is the safe one with one more refusal, which the
            # linter cannot see.
            entry = yaml.load(path.read_text(encoding="utf-8"), Loader=_NoRepeatedKeys)  # noqa: S506
        except (OSError, ValueError, yaml.YAMLError) as error:
            problems.append(f"{path.name}: not readable as YAML: {' '.join(str(error).split())}")
            continue
        errors = sorted(validator.iter_errors(entry), key=lambda error: [str(part) for part in error.absolute_path])
        if errors:
            problems.extend(
                f"{path.name}: /{'/'.join(str(part) for part in error.absolute_path)}: {error.message}"
                for error in errors
            )
            continue
        if path.name != f"{entry['id']}.yaml":
            problems.append(f"{path.name}: the file of source {entry['id']} is named {entry['id']}.yaml")
            continue
        try:
            source = _source(entry)
        except ValueError as error:
            problems.append(f"{path.name}: /licence/read: {error}")
            continue
        faults = list(_beyond_the_schema(source))
        if faults:
            problems.extend(f"{path.name}: {fault}" for fault in faults)
            continue
        sources.append(source)

    for what in ("name", "link"):
        first: dict[str, str] = {}
        for source in sources:
            value: str = getattr(source, what)
            if value in first:
                problems.append(f"{source.id}.yaml: the same {what} as {first[value]}: {value}")
            first.setdefault(value, source.id)
    if not sources and not problems:
        problems.append(f"{directory.name}: no source")
    if problems:
        raise RegistryError(problems)
    return Registry(sources)
