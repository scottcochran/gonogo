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

Three checks here go further than the schema can:

  - A key written twice in one file is refused. YAML keeps the last one
    without a sound, so a second "tier:" lower down would win unseen.
  - The day a licence was read must be a day on the calendar.
  - Every address a source is asked at must be on a host the entry lists.
    The hosts are the only places a request may go (ADR 0022), so an address
    on any other could never be asked.

Policy reads a copy of a few attributes (ADR 0027). The copy is generated
from these files, and a test compares it with what this module reads.

Names that the policy vocabulary lists, such as a domain or a kind of
facility, are plain text here. The schema checks them against the vocabulary;
a second list in code would be one more place to drift.

Where the files are is the caller's to say. How the image carries them is
decided when the image is (ADR 0009, 0021).
"""

import datetime
import json
from collections.abc import Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

type CoverageKind = Literal["global", "countries", "states", "world_except"]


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
class Access:
    """How a source is asked (ADR 0021, 0022).

    The adapter is the access pattern: "arcgis", "geojson", "json" or "xml".
    Each address is where a first request goes, with no query: one for most
    sources, one for each layer of a source published in layers. The hosts
    are every host a request may go to. The area is how the source is asked
    about one: "box", "point", "states", "countries" or "none". The key is
    the name the source's key is read under, from the environment, and never
    the key.

    The parameters of a request arrive with the adapter that sends it.
    """

    adapter: str
    addresses: tuple[str, ...]
    hosts: tuple[str, ...]
    area: str
    key: str | None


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
class Source:
    """One source, as its file describes it.

    A source that is asked and has no access cannot be asked yet: nobody has
    found where. Access and limits come together or not at all, and a
    link-only source has neither; the schema sees to both.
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
    # The schema allows exactly one of the three keys.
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


def _access(value: Any) -> Access | None:
    if value is None:
        return None
    return Access(
        adapter=value["adapter"],
        addresses=tuple(value["addresses"]),
        hosts=tuple(value["hosts"]),
        area=value["area"],
        key=value.get("key"),
    )


def _limits(value: Any) -> Limits | None:
    if value is None:
        return None
    if not value["stated"]:
        return Limits(rate=None)
    return Limits(rate=Rate(requests=value["requests"], seconds=value["seconds"], page=value["page"]))


def _off_the_hosts(access: Access) -> Iterator[str]:
    """Yield a problem for each address that is on none of the hosts."""
    for address in access.addresses:
        host = urlsplit(address).hostname
        if host not in access.hosts:
            yield f"/access/addresses: {address} is on {host}, which is not one of the hosts"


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
    )


def load_registry(directory: Path, schema: Path) -> Registry:
    """Read every `*.yaml` in `directory` as a source, checked against `schema`.

    Raises RegistryError, naming every problem, if any file is wrong, if an
    address is on a host its entry does not list, if two sources share a name
    or a link, or if there is no source at all.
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
        strays = list(_off_the_hosts(source.access)) if source.access else []
        if strays:
            problems.extend(f"{path.name}: {stray}" for stray in strays)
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
